"""Run: python -m jobdigest [--dry-run] [--sample FILE] [--mock-ai]"""
import argparse
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .companies import CompanyList, PriorityList
from .digest import build_group_html, group_of, send_email, slug
from .pages import build_page, update_store
from .filters import rule_filter
from .review import ClaudeReviewer, MockReviewer, decide

ROOT = Path(__file__).resolve().parents[2]
SEEN = ROOT / "data" / "seen_jobs.json"
IST = timezone(timedelta(hours=5, minutes=30))


def load_seen() -> dict:
    return json.loads(SEEN.read_text()) if SEEN.exists() else {}


def save_seen(seen: dict, today: str):
    cutoff = (datetime.now(IST) - timedelta(days=60)).strftime("%Y-%m-%d")
    seen = {k: v for k, v in seen.items() if v >= cutoff}
    SEEN.write_text(json.dumps(seen, indent=0, sort_keys=True))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="don't email or update seen list")
    ap.add_argument("--sample", help="read jobs from a JSON file instead of the API")
    ap.add_argument("--mode", choices=["auto", "daily", "deep"], default="auto",
                    help="deep = all open postings; auto = deep on the configured weekday")
    ap.add_argument("--mock-ai", action="store_true", help="skip Claude (offline testing)")
    args = ap.parse_args()

    config = yaml.safe_load((ROOT / "config.yaml").read_text())
    companies = CompanyList(ROOT / "data" / "women_friendly_companies.yaml")
    priority = PriorityList(ROOT / config.get("priority", {}).get("file", "data/priority_companies.yaml"))
    now = datetime.now(IST)
    today = now.strftime("%Y-%m-%d")

    print("1) Fetching jobs")
    if args.sample:
        from .sources import normalise_job
        jobs = [normalise_job(j, "sample") for j in json.loads(Path(args.sample).read_text())]
    else:
        from .sources import fetch_jobs
        mode = args.mode
        if mode == "auto":
            mode = "deep" if now.weekday() == config["jsearch"].get("deep_scan_weekday", 6) else "daily"
        jobs = fetch_jobs(config, mode, priority.searches())
    stats = {"fetched": len(jobs)}

    seen = load_seen()
    new = [j for j in jobs if j["id"] not in seen]
    print(f"   {len(jobs)} fetched, {len(new)} not seen before")

    print("2) Rule filters (city, office, title, experience)")
    kept, dropped = rule_filter(new, config)
    print(f"   {len(kept)} passed; dropped {dropped}")
    for j in kept:
        p = priority.match(j["company"])
        j["priority"] = {"your_list": "Your list", "similar": "Similar"}.get(p[1], "Priority") if p else None
    kept.sort(key=lambda j: j["priority"] is None)  # priority companies reviewed first
    print(f"   {sum(1 for j in kept if j['priority'])} from priority companies")

    print("3) AI review")
    reviewer = MockReviewer() if args.mock_ai else ClaudeReviewer(config["ai"]["model"])
    cap = config["ai"].get("max_jobs_per_run", 120)
    final, reasons, log_rows, ai_errors = [], {}, [], 0
    import time as _time
    from concurrent.futures import ThreadPoolExecutor
    deadline = _time.monotonic() + 60 * config["ai"].get("time_budget_minutes", 40)
    skipped = set()  # not reviewed in time -> stay unseen, reviewed next run

    def review_one(job):
        if _time.monotonic() > deadline:
            skipped.add(job["id"])
            return job, None, None
        m = companies.match(job["company"])
        job["listed_as"] = {"avtar_bcwi_2026": "Avtar BCWI 2026",
                            "gptw_women_2026": "GPTW Women 2026",
                            "my_additions": "your trusted"}.get(m[1]) if m else None
        try:
            return job, reviewer.review(job, bool(m)), None
        except Exception as e:
            return job, None, e

    with ThreadPoolExecutor(max_workers=config["ai"].get("parallel", 6)) as pool:
        results = list(pool.map(review_one, kept[:cap]))
    for job, ai, err in results:
        if job["id"] in skipped:
            continue
        if err is not None:
            ai_errors += 1
            print(f"::warning::AI error on {job['title']}: {str(err)[:300]}")
            log_rows.append([job["title"], job["company"], job["location"], "", "AI ERROR", str(err)[:200], "", "", ""])
            continue
        job["ai"] = ai
        ok, tag = decide(job, ai, config)
        a = ai
        log_rows.append([job["title"], job["company"], job["location"],
                         " / ".join(x for x in (job.get("listed_as"), job.get("priority") and "⭐ " + job["priority"]) if x),
                         "KEPT" if ok else "DROPPED", tag, a.get("role_category"), a.get("experience_text"),
                         f"fit {a.get('fit_score')} / {a.get('work_mode')} / {a.get('company_standing')} / "
                         f"{'; '.join(a.get('red_flags') or [])}"])
        if ok:
            job["tag"] = tag
            final.append(job)
        else:
            reasons[tag] = reasons.get(tag, 0) + 1
    if skipped:
        print(f"::notice::Time budget reached: {len(skipped)} jobs left for the next run")
    stats["reviewed"] = min(len(kept), cap) - len(skipped)
    print(f"   {len(final)} made the digest; AI dropped {reasons}; AI errors {ai_errors}")
    print(f"::notice title=Review summary::{len(final)} kept of {stats['reviewed']} reviewed. "
          f"Drop reasons: {reasons}. AI errors: {ai_errors}. Rule filters dropped: {dropped}")
    if kept and ai_errors > max(1, stats["reviewed"] // 2):
        raise SystemExit(f"{ai_errors} of {min(len(kept), cap)} AI reviews failed. See the warnings above.")
    report = ROOT / "digests" / f"{today}-review.csv"
    report.parent.mkdir(exist_ok=True)
    with report.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["title", "company", "location", "on_list", "decision", "reason_or_tag",
                    "category", "experience", "details"])
        w.writerows(log_rows)

    print("4) Digests (one per role group) + jobs page")
    groups = config["groups"]
    dcfg = config["digest"]
    pages_url = dcfg.get("pages_url", "")
    by_group = {g["name"]: [] for g in groups}
    for j in final:
        by_group[group_of(j, groups)["name"]].append(j)
    date_str = now.strftime("%a %d %b %Y")
    emails = []
    for g in groups:
        jobs_g = by_group[g["name"]]
        if not jobs_g:
            continue
        html = build_group_html(g, jobs_g, date_str, stats, pages_url)
        (ROOT / "digests").mkdir(exist_ok=True)
        (ROOT / "digests" / f"{today}-{slug(g['name'])}.html").write_text(html)
        subject = f"{dcfg['subject_prefix']} · {g['name']} · {len(jobs_g)} new · {now.strftime('%d %b')}"
        emails.append((subject, html))
    if not emails:  # still send one note so you know it ran
        g = {"name": "No new matches today", "color": "#6b7280", "categories": []}
        emails.append((f"{dcfg['subject_prefix']} · 0 new · {now.strftime('%d %b')}",
                       build_group_html(g, [], date_str, stats, pages_url)))
    print("   " + "; ".join(f"{g}: {len(v)}" for g, v in by_group.items()))

    store_path = ROOT / "data" / "jobs.json"
    if args.dry_run:
        import tempfile
        store_path = Path(tempfile.mkdtemp()) / "jobs.json"
        if (ROOT / "data" / "jobs.json").exists():
            store_path.write_text((ROOT / "data" / "jobs.json").read_text())
    store = update_store(store_path, final, groups, today, dcfg.get("keep_on_page_days", 45))
    build_page(store, groups, today, ROOT / "docs")
    print(f"   jobs page: {len(store)} jobs -> docs/index.html")

    if args.dry_run:
        print(f"   dry run: {len(emails)} email(s) built, not sent; seen list unchanged")
        return
    for subject, html in emails:
        send_email(subject, html)
        print(f"   sent: {subject}")
    # Mark everything we looked at as seen, so tomorrow only has fresh posts
    # (jobs over the daily AI cap stay unseen and get reviewed tomorrow)
    leftover = {j["id"] for j in kept[cap:]} | skipped
    for j in new:
        if j["id"] not in leftover:
            seen[j["id"]] = today
    save_seen(seen, today)


if __name__ == "__main__":
    try:
        main()
    except BaseException as e:  # show the reason on the GitHub run summary page
        if not (isinstance(e, SystemExit) and e.code in (0, None)):
            msg = str(e).replace("\n", " ")[:900] or type(e).__name__
            print(f"::error title=Job digest failed::{type(e).__name__}: {msg}")
        raise
