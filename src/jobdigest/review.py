"""AI review of each job with Claude: role fit, experience, location, safety, summary."""
import json
import os
import re

SYSTEM = """You screen job posts for a fresh graduate (0-1 year experience) who is a woman,
looking for NON-TECHNICAL early-career roles in Chennai or Bengaluru only.

Target roles: Marketing (brand, digital, content, performance, product marketing),
Management Trainee / Graduate programmes, Management / Strategy Consulting (analyst/associate),
Product Management (APM, product analyst, product ops), and emerging business roles
(growth, business operations, strategy, BizOps, chief-of-staff office, partnerships,
customer success, market research, business analyst on the business side).

NOT wanted: software/engineering/IT/coding roles, pure field sales, telecalling, BPO voice,
insurance agency, commission-only, roles needing more than 2 years, unpaid internships.

Reply with ONLY a JSON object, no other text:
{
 "role_fit": true/false,
 "role_category": "Marketing" | "Management Trainee" | "Consulting" | "Product" | "Strategy & Ops" | "Other business" | "Not a fit",
 "experience_ok": true/false,          // fresher or up to 1 year acceptable
 "experience_band": "fresher" | "stretch" | "senior",
   // fresher = 0-1 yr / entry level / not stated; stretch = asks 1-2 yrs (e.g. "1-2 years", "1.5+ years");
   // senior = more than 2 years
 "experience_text": "e.g. 0-1 years / Freshers / not stated",
 "location_ok": true/false,            // based in Chennai or Bengaluru ONLY, no transfer to other cities
 "work_mode": "office" | "hybrid" | "remote" | "unclear",
 "company_standing": "well_known" | "established" | "unknown" | "risky",
   // well_known = large reputable brand/MNC/listed company/top startup;
   // established = genuine mid-size firm with clear identity;
   // unknown = can't tell / tiny / vague;
   // risky = staffing middleman hiding the employer, MLM, fees, vague "client of ours"
 "red_flags": ["short phrases, e.g. 'asks for registration fee', 'night shift', 'field travel 80%'"],
 "fit_score": 1-10,                    // how good the ROLE is for the candidate; for "stretch" roles
                                       // judge the role itself, don't lower the score for the 1-2 yr ask
 "summary": "2 short sentences: what the job is and why it's interesting",
 "key_skills": ["3-6 key skills the job asks for, 1-3 words each, most important first,
                e.g. 'Excel', 'SQL', 'Market research', 'Stakeholder communication'"]
}"""


def _prompt(job: dict, listed: bool) -> str:
    return (
        f"Title: {job['title']}\nCompany: {job['company']}\n"
        f"Company website: {job['company_site'] or 'n/a'}\n"
        f"Location: {job['location']}\nPosted via: {job['publisher']}\n"
        f"On recognised women-friendly employer list: {'YES' if listed else 'no'}\n\n"
        f"Description:\n{job['description'][:6000]}"
    )


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {}


class ClaudeReviewer:
    def __init__(self, model: str):
        import anthropic
        self.client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=8, timeout=120)
        self.model = model

    def review(self, job: dict, listed: bool) -> dict:
        msg = self.client.messages.create(
            model=self.model,
            max_tokens=2000,
            system=SYSTEM,
            messages=[{"role": "user", "content": _prompt(job, listed)}],
        )
        # Newer models may return a thinking block first: read only the text blocks
        text = "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text")
        return _parse(text)


class MockReviewer:
    """Offline stand-in used by tests and --mock-ai (no tokens spent)."""

    def review(self, job: dict, listed: bool) -> dict:
        t = (job["title"] + " " + job["description"]).lower()
        cat = ("Marketing" if "marketing" in t else "Management Trainee" if "trainee" in t
               else "Product" if "product" in t else "Consulting" if "consult" in t
               else "Strategy & Ops")
        risky = "registration fee" in t or "our client" in t
        return {
            "role_fit": True, "role_category": cat,
            "experience_ok": "1-2 years" not in t,
            "experience_band": "stretch" if "1-2 years" in t else "fresher",
            "experience_text": "Freshers", "location_ok": True,
            "work_mode": "hybrid" if "hybrid" in t else "office",
            "company_standing": "risky" if risky else ("well_known" if listed else "unknown"),
            "red_flags": ["asks for registration fee"] if risky else [],
            "fit_score": 8 if listed else 6,
            "summary": f"{job['title']} at {job['company']}. (mock summary)",
            "key_skills": ["Communication", "Excel", "Market research"],
        }


def decide(job: dict, ai: dict, config: dict) -> tuple[bool, str]:
    """Apply the user's rules to the AI verdict. Returns (keep, reason/tag)."""
    if not ai:
        return False, "AI reply unreadable"
    if not ai.get("role_fit"):
        return False, "role not a fit"
    stretch = False
    if not ai.get("experience_ok"):
        if config["ai"].get("allow_stretch") and ai.get("experience_band") == "stretch":
            stretch = True
        else:
            return False, "needs more experience"
    job["stretch"] = stretch
    if not ai.get("location_ok"):
        return False, "location"
    mode = ai.get("work_mode", "unclear")
    if config.get("work_mode") == "office_only" and mode in ("hybrid", "remote"):
        return False, f"work mode {mode}"
    min_fit = config["ai"].get("min_fit_score", 6)
    if job.get("priority"):
        min_fit = config.get("priority", {}).get("min_fit_score", min_fit)
    if ai.get("fit_score", 0) < min_fit:
        return False, "low fit score"

    standing = ai.get("company_standing", "unknown")
    flags = ai.get("red_flags") or []
    safety = config.get("safety_mode", "listed_plus_vetted")
    if job.get("listed_as"):
        tag = "recognised"
    elif standing in ("well_known", "established") or (job.get("priority") and standing != "risky"):
        tag = "vetted"   # minor notes (e.g. thin description) are shown on the card, not a reason to drop
    else:
        tag = "unverified"

    if safety == "listed_only" and tag != "recognised":
        return False, "not on recognised list"
    if safety == "listed_plus_vetted" and tag == "unverified":
        return False, f"company {standing}" + (f" / {flags[0]}" if flags else "")
    if standing == "risky" and safety != "tag_only":
        return False, "risky company"
    if stretch and tag == "unverified":
        return False, "stretch role at unverified company"
    return True, tag
