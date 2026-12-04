"""Fetch jobs from JSearch (Google for Jobs aggregator)."""
import os
import time

import requests

PROVIDERS = {
    "rapidapi": {
        "urls": ["https://jsearch.p.rapidapi.com/search-v2", "https://jsearch.p.rapidapi.com/search"],
        "headers": lambda key: {
            "X-RapidAPI-Key": key,
            "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
        },
    },
    "openwebninja": {
        "urls": ["https://api.openwebninja.com/jsearch/search-v2", "https://api.openwebninja.com/jsearch/search"],
        "headers": lambda key: {"x-api-key": key},
    },
}


def _location(job: dict) -> str:
    parts = [job.get("job_city"), job.get("job_state")]
    loc = ", ".join(p for p in parts if p)
    return loc or job.get("job_location") or ""


def normalise_job(job: dict, query: str) -> dict:
    apply_link = job.get("job_apply_link") or ""
    for opt in job.get("apply_options") or []:
        if opt.get("is_direct") and opt.get("apply_link"):
            apply_link = opt["apply_link"]  # prefer the company's own page
            break
    return {
        "id": job.get("job_id") or apply_link or f"{job.get('employer_name')}|{job.get('job_title')}",
        "title": (job.get("job_title") or "").strip(),
        "company": (job.get("employer_name") or "").strip(),
        "company_site": job.get("employer_website") or "",
        "location": _location(job),
        "is_remote": bool(job.get("job_is_remote")),
        "description": job.get("job_description") or "",
        "apply_link": apply_link,
        "publisher": job.get("job_publisher") or "",
        "posted": job.get("job_posted_at_datetime_utc") or job.get("job_posted_at") or "",
        "query": query,
    }


def _expired(job: dict) -> bool:
    """True if the posting's closing date has passed (when the API provides one)."""
    from datetime import datetime, timezone
    raw = job.get("job_offer_expiration_datetime_utc") or job.get("job_expiration_datetime_utc")
    if not raw:
        return False
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")) < datetime.now(timezone.utc)
    except ValueError:
        return False


def fetch_jobs(config: dict, mode: str = "daily", priority_pairs=()) -> list[dict]:
    js = {**config["jsearch"], **config["jsearch"].get(mode, {})}
    print(f"  mode: {mode} (date_posted={js.get('date_posted')}, pages={js.get('pages_per_query')})")
    provider = PROVIDERS[js.get("provider", "rapidapi")]
    key = os.environ["JSEARCH_API_KEY"]
    urls = list(provider["urls"])  # newest endpoint first; drop any that 404
    jobs, seen, failures = [], set(), []
    queries = [f"{role} jobs in {city}" for city in config["cities"] for role in config["roles"]]
    company_queries = set()
    if mode == "deep":
        company_queries = {f"{co} fresher jobs in {city}" for city in config["cities"]
                           for co in config.get("company_searches", [])}
        terms = config.get("priority", {}).get("search_terms", ["fresher"])
        priority_queries = [f"{co} {t} jobs in {city}" for co, city in priority_pairs for t in terms]
        company_queries |= set(priority_queries)
        # priority companies first, so they're covered even if the quota runs low
        queries = priority_queries + queries + sorted(company_queries - set(priority_queries))
    import threading
    from concurrent.futures import ThreadPoolExecutor
    lock = threading.Lock()
    quota_out = threading.Event()  # monthly quota used up: retrying won't help

    def run(query):
        if quota_out.is_set():
            with lock:
                failures.append("skipped: API quota used up")
            return
        params = {
            "query": query,
            "page": 1,
            "num_pages": 1 if query in company_queries else js.get("pages_per_query", 1),
            "country": "in",
            "date_posted": js.get("date_posted", "3days"),
        }
        try:
            for attempt in range(5):  # retry rate limits / temporary errors
                url = urls[0]
                r = requests.get(url, headers=provider["headers"](key), params=params, timeout=90)
                if r.status_code == 404 and "does not exist" in r.text and len(urls) > 1:
                    with lock:
                        if urls[0] == url and len(urls) > 1:
                            print(f"  endpoint {url} not found, switching to {urls[1]}")
                            urls.pop(0)
                    continue
                if r.status_code == 429 and "quota" in r.text.lower():
                    if not quota_out.is_set():
                        quota_out.set()
                        print("::warning title=JSearch quota used up::Your RapidAPI JSearch plan has no "
                              "requests left this month. Upgrade the plan or wait for the monthly reset.")
                    break
                if r.status_code not in (429, 500, 502, 503, 504):
                    break
                wait = int(r.headers.get("Retry-After", 0) or 0) or 5 * (attempt + 1)
                print(f"  … HTTP {r.status_code}, retrying in {wait}s")
                time.sleep(wait)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            data = _extract_jobs(r.json())
        except Exception as e:  # one bad query shouldn't kill the run
            print(f"::warning::query failed: {query} -> {e}")
            with lock:
                failures.append(str(e))
            return
        print(f"  {len(data):>3} results  {query}")
        with lock:
            for raw in data:
                if _expired(raw):
                    continue
                job = normalise_job(raw, query)
                if job["id"] not in seen:
                    seen.add(job["id"])
                    jobs.append(job)

    # A few searches at a time: much faster, still gentle on the API's rate limit
    with ThreadPoolExecutor(max_workers=js.get("parallel", 4)) as pool:
        list(pool.map(run, queries))
    total = len(queries)
    if quota_out.is_set() and not jobs:
        raise SystemExit("JSearch monthly quota used up (RapidAPI plan). Upgrade the plan at "
                         "rapidapi.com or wait for the monthly reset, then re-run.")
    if quota_out.is_set():
        print(f"::warning::API quota ran out mid-run; continuing with the {len(jobs)} jobs already fetched")
    if failures and len(failures) == total:
        # Every search failed: stop with a red run instead of a misleading "0 jobs" email
        raise SystemExit(f"All {total} job searches failed. First error: {failures[0]}")
    return jobs


def _extract_jobs(payload) -> list[dict]:
    """JSearch versions differ: data can be a list, or an object holding a 'jobs' list."""
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    if isinstance(data, dict):
        data = data.get("jobs") or data.get("results") or data.get("data") or []
    if not isinstance(data, list):
        raise RuntimeError(f"Unexpected response shape: {str(payload)[:300]}")
    return data
