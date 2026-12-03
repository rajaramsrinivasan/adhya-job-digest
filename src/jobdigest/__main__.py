"""Run: python -m jobdigest [--dry-run] [--sample FILE] [--mock-ai]"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .companies import CompanyList
from .digest import build_html, send_email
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
    ap.add_argument("--mock-ai", action="store_true", help="skip Claude (offline testing)")
    args = ap.parse_args()

    config = yaml.safe_load((ROOT / "config.yaml").read_text())
    companies = CompanyList(ROOT / "data" / "women_friendly_companies.yaml")
    now = datetime.now(IST)
    today = now.strftime("%Y-%m-%d")

    print("1) Fetching jobs")
    if args.sample:
        from .sources import normalise_job
        jobs = [normalise_job(j, "sample") for j in json.loads(Path(args.sample).read_text())]
    else:
        from .sources import fetch_jobs
        jobs = fetch_jobs(config)
    stats = {"fetched": len(jobs)}

    seen = load_seen()
    new = [j for j in jobs if j["id"] not in seen]
    print(f"   {len(jobs)} fetched, {len(new)} not seen before")

    print("2) Rule filters (city, office, title, experience)")
    kept, dropped = rule_filter(new, config)
    print(f"   {len(kept)} passed; dropped {dropped}")

    print("3) AI review")
    reviewer = MockReviewer() if args.mock_ai else ClaudeReviewer(config["ai"]["model"])
    cap = config["ai"].get("max_jobs_per_run", 120)
    final, reasons = [], {}
    for job in kept[:cap]:
        m = companies.match(job["company"])
        job["listed_as"] = {"avtar_bcwi_2026": "Avtar BCWI 2026",
                            "gptw_women_2026": "GPTW Women 2026",
                            "my_additions": "your trusted"}.get(m[1]) if m else None
        try:
            job["ai"] = reviewer.review(job, bool(m))
        except Exception as e:
            print(f"   ! AI error on {job['title']}: {e}")
            continue
        ok, tag = decide(job, job["ai"], config)
        if ok:
            job["tag"] = tag
            final.append(job)
        else:
            reasons[tag] = reasons.get(tag, 0) + 1
    stats["reviewed"] = min(len(kept), cap)
    print(f"   {len(final)} made the digest; AI dropped {reasons}")

    print("4) Digest")
    html = build_html(final, now.strftime("%a %d %b %Y"), stats)
    out = ROOT / "digests" / f"{today}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html)
    print(f"   saved {out.relative_to(ROOT)}")

    if args.dry_run:
        print("   dry run: no email sent, seen list unchanged")
        return
    subject = f"{config['digest']['subject_prefix']} · {len(final)} new · {now.strftime('%d %b')}"
    send_email(subject, html)
    print("   email sent")
    # Mark everything we looked at as seen, so tomorrow only has fresh posts
    # (jobs over the daily AI cap stay unseen and get reviewed tomorrow)
    leftover = {j["id"] for j in kept[cap:]}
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
