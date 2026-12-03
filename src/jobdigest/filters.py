"""Cheap rule-based filters that run before any AI tokens are spent."""
import re

OTHER_CITIES = [
    "mumbai", "delhi", "new delhi", "gurgaon", "gurugram", "noida", "pune", "hyderabad",
    "kolkata", "ahmedabad", "jaipur", "kochi", "cochin", "coimbatore", "chandigarh",
    "indore", "lucknow", "thiruvananthapuram", "trivandrum", "mysore", "mysuru",
    "madurai", "vizag", "visakhapatnam", "nagpur", "bhubaneswar", "pan india",
    "multiple locations", "anywhere in india", "others", "other locations",
]

# "3+ years", "2-5 years", "minimum 2 years", "at least 3 yrs"
EXP_TOO_HIGH = re.compile(
    r"(\b([2-9]|1\d)\s*\+\s*(years?|yrs?))"
    r"|(\b([2-9]|1\d)\s*(-|to|–)\s*\d+\s*(years?|yrs?))"
    r"|((minimum|min\.?|at least|atleast)\s*(of\s*)?([2-9]|1\d)\s*(years?|yrs?))",
    re.I,
)


def city_of(job: dict, cities: dict) -> str | None:
    """Return the city name if the job is in exactly one allowed city and nowhere else."""
    loc = job["location"].lower()
    hits = [c for c, words in cities.items() if any(w in loc for w in words)]
    if len(hits) != 1:
        return None
    if any(o in loc for o in OTHER_CITIES):
        return None
    return hits[0]


def rule_filter(jobs: list[dict], config: dict) -> tuple[list[dict], dict]:
    kept, dropped = [], {"location": 0, "remote": 0, "title": 0, "experience": 0}
    bad_words = [w.lower() for w in config.get("exclude_title_words", [])]
    for job in jobs:
        city = city_of(job, config["cities"])
        if not city:
            dropped["location"] += 1
            continue
        if job["is_remote"] and config.get("work_mode") == "office_only":
            dropped["remote"] += 1
            continue
        title = f" {job['title'].lower()} "
        if any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", title) for w in bad_words):
            dropped["title"] += 1
            continue
        if EXP_TOO_HIGH.search(job["title"]) or EXP_TOO_HIGH.search(job["description"][:3000]):
            dropped["experience"] += 1
            continue
        job["city"] = city
        kept.append(job)
    return kept, dropped
