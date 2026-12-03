"""Build the HTML digest and send it by Gmail."""
import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

TAGS = {
    "recognised": ("✅ Recognised women-friendly employer", "#1b7f3b", "#e8f5ec"),
    "vetted": ("🟡 Reputable company (AI-vetted)", "#8a6100", "#fff6dc"),
    "unverified": ("⚪ Unverified company", "#555", "#eee"),
}
ORDER = ["Management Trainee", "Marketing", "Product", "Consulting",
         "Strategy & Ops", "Other business"]


def _esc(s) -> str:
    return html.escape(str(s or ""))


def _card(j: dict) -> str:
    label, fg, bg = TAGS[j["tag"]]
    ai = j["ai"]
    listed = f" · on {j['listed_as']} list" if j.get("listed_as") else ""
    flags = ai.get("red_flags") or []
    flag_html = (f'<div style="color:#a33;font-size:12px;margin-top:4px">⚠ {_esc(", ".join(flags))}</div>'
                 if flags else "")
    return f"""
<div style="border:1px solid #e3e3e3;border-radius:10px;padding:14px 16px;margin:0 0 12px">
  <div style="font-size:16px;font-weight:600;color:#111">{_esc(j['title'])}</div>
  <div style="font-size:14px;color:#333;margin:2px 0 6px">{_esc(j['company'])} · {_esc(j['city'])}
    · {_esc(ai.get('experience_text'))} · fit {_esc(ai.get('fit_score'))}/10</div>
  <span style="display:inline-block;font-size:12px;padding:2px 8px;border-radius:10px;
    color:{fg};background:{bg}">{label}{_esc(listed)}</span>
  <div style="font-size:14px;color:#222;margin-top:8px;line-height:1.45">{_esc(ai.get('summary'))}</div>
  {flag_html}
  <div style="margin-top:10px"><a href="{_esc(j['apply_link'])}"
    style="background:#1a56db;color:#fff;text-decoration:none;padding:7px 14px;border-radius:6px;
    font-size:13px">Apply →</a>
    <span style="font-size:12px;color:#888;margin-left:8px">via {_esc(j['publisher'])}</span></div>
</div>"""


def build_html(jobs: list[dict], date_str: str, stats: dict) -> str:
    groups = {}
    for j in sorted(jobs, key=lambda x: (x["tag"] != "recognised", -int(x["ai"].get("fit_score", 0)))):
        groups.setdefault(j["ai"].get("role_category", "Other business"), []).append(j)
    body = ""
    for cat in ORDER + [c for c in groups if c not in ORDER]:
        if cat in groups:
            body += f'<h3 style="font-size:15px;color:#555;margin:22px 0 10px">{_esc(cat)} ({len(groups[cat])})</h3>'
            body += "".join(_card(j) for j in groups[cat])
    if not jobs:
        body = '<p style="color:#555">No new matching jobs today. The search ran normally — check back tomorrow.</p>'
    return f"""<!doctype html><html><body style="margin:0;background:#f6f7f9">
<div style="max-width:640px;margin:0 auto;padding:20px;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif">
  <h2 style="margin:0 0 4px;font-size:20px">Fresher jobs · Chennai &amp; Bengaluru</h2>
  <div style="color:#666;font-size:13px;margin-bottom:8px">{_esc(date_str)} · {len(jobs)} new jobs ·
    scanned {stats.get('fetched', 0)}, AI-reviewed {stats.get('reviewed', 0)}</div>
  {body}
  <p style="color:#999;font-size:11px;margin-top:24px">Women-friendly tags use the Avtar &amp; Seramount BCWI 2026
  and Great Place to Work Best Workplaces for Women 2026 lists, plus an AI check. Always verify the employer
  (Glassdoor/AmbitionBox reviews) before applying, and never pay a fee to apply.</p>
</div></body></html>"""


def send_email(subject: str, html_body: str):
    user = os.environ["GMAIL_USER"]
    to = [a.strip() for a in os.environ.get("DIGEST_TO", user).split(",") if a.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, user, ", ".join(to)
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, os.environ["GMAIL_APP_PASSWORD"])
        s.sendmail(user, to, msg.as_string())
