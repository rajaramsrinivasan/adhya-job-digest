"""Build the per-role-group HTML emails (mobile-first) and send them by Gmail."""
import html
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

TAGS = {
    "recognised": ("✅ Women-friendly employer", "#0f5132", "#d1e7dd"),
    "vetted": ("🟡 Reputable company", "#664d03", "#fff3cd"),
    "unverified": ("⚪ Unverified", "#41464b", "#e2e3e5"),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def _esc(s) -> str:
    return html.escape(str(s or ""))


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def group_of(job: dict, groups: list[dict]) -> dict:
    cat = job["ai"].get("role_category", "Other business")
    for g in groups:
        if cat in g["categories"]:
            return g
    return groups[-1]


def _chip(text, fg="#374151", bg="#f1f3f5") -> str:
    return (f'<span style="display:inline-block;font-size:12px;line-height:18px;padding:3px 9px;'
            f'margin:0 6px 6px 0;border-radius:999px;color:{fg};background:{bg};'
            f'white-space:nowrap">{text}</span>')


def _card(j: dict, color: str) -> str:
    ai = j["ai"]
    label, fg, bg = TAGS[j["tag"]]
    if j.get("listed_as"):
        label += f" · {_esc(j['listed_as'])}"
    chips = _chip("⭐ Priority company", "#7c2d12", "#fde68a") if j.get("priority") else ""
    chips += _chip(f"📍 {_esc(j['city'])}") + _chip(f"🎓 {_esc(ai.get('experience_text'))}")
    chips += _chip(f"★ Fit {_esc(ai.get('fit_score'))}/10", "#1d4ed8", "#e7efff")
    chips += _chip(label, fg, bg)
    if j.get("stretch"):
        chips += _chip("↗ Stretch · asks 1–2 yrs", "#9a3412", "#ffedd5")
    skills = [str(x) for x in (ai.get("key_skills") or [])][:6]
    skills_html = (f'<div style="font-size:13px;line-height:1.5;color:#374151;margin:-4px 0 10px">'
                   f'🧩 <b style="color:#111827">Key skills:</b> {_esc(" · ".join(skills))}</div>') if skills else ""
    flags = ai.get("red_flags") or []
    flag_html = ""
    if flags:
        flag_html = (f'<div style="margin-top:12px;padding:10px 12px;border-radius:8px;background:#fff8f1;'
                     f'color:#9a3412;font-size:13px;line-height:1.45">⚠️ <b>Check before applying:</b> '
                     f'{_esc("; ".join(flags))}</div>')
    return f"""
<div style="background:#ffffff;border:1px solid #e5e7eb;border-left:5px solid {color};border-radius:12px;
  padding:16px 16px 18px;margin:0 0 14px">
  <div style="font-size:17px;line-height:1.3;font-weight:700;color:#111827">{_esc(j['title'])}</div>
  <div style="font-size:14px;color:#4b5563;margin:4px 0 10px;font-weight:600">{_esc(j['company'])}</div>
  {skills_html}
  <div>{chips}</div>
  <div style="font-size:14px;line-height:1.55;color:#1f2937;margin-top:6px">{_esc(ai.get('summary'))}</div>
  {flag_html}
  <a href="{_esc(j['apply_link'])}" style="display:block;margin-top:14px;background:{color};color:#ffffff;
    text-decoration:none;text-align:center;font-weight:700;font-size:15px;padding:12px 16px;
    border-radius:10px">Apply now →</a>
  <div style="text-align:center;font-size:12px;color:#9ca3af;margin-top:6px">via {_esc(j['publisher'])}</div>
</div>"""


def build_group_html(group: dict, jobs: list[dict], date_str: str, stats: dict, pages_url: str) -> str:
    color = group["color"]
    jobs = sorted(jobs, key=lambda x: (not x.get("priority"), x["tag"] != "recognised", bool(x.get("stretch")),
                                       -int(x["ai"].get("fit_score", 0) or 0)))
    n_che = sum(1 for j in jobs if j["city"] == "Chennai")
    n_blr = len(jobs) - n_che
    n_rec = sum(1 for j in jobs if j["tag"] == "recognised")
    n_pri = sum(1 for j in jobs if j.get("priority"))
    body = "".join(_card(j, color) for j in jobs) or (
        '<div style="background:#fff;border-radius:12px;padding:20px;color:#4b5563;font-size:15px">'
        'No new matching jobs today. The search ran normally — check back tomorrow.</div>')
    page_btn = (f'<a href="{_esc(pages_url)}#{slug(group["name"])}" style="display:inline-block;margin-top:14px;'
                f'background:rgba(255,255,255,.18);color:#fff;text-decoration:none;font-weight:600;'
                f'font-size:13px;padding:8px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.45)">'
                f'See all open jobs on the web →</a>') if pages_url else ""
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light only"><meta name="supported-color-schemes" content="light">
<style>@media (max-width:480px){{.wrap{{padding:10px !important}} .hero{{padding:20px 16px !important}}}}</style>
</head>
<body style="margin:0;padding:0;background:#eef0f5">
<div class="wrap" style="max-width:600px;margin:0 auto;padding:18px;font-family:{FONT}">
  <div class="hero" style="background:{color};border-radius:16px;padding:24px 22px;color:#ffffff;margin-bottom:16px">
    <div style="font-size:12px;letter-spacing:.08em;text-transform:uppercase;opacity:.85">
      Fresher jobs · Chennai &amp; Bengaluru</div>
    <div style="font-size:24px;font-weight:800;line-height:1.2;margin-top:6px">{_esc(group['name'])}</div>
    <div style="font-size:14px;margin-top:8px;opacity:.95">{_esc(date_str)} · <b>{len(jobs)} new</b>
      · Chennai {n_che} · Bengaluru {n_blr} · ⭐ {n_pri} · ✅ {n_rec}</div>
    {page_btn}
  </div>
  {body}
  <div style="font-size:11px;line-height:1.5;color:#6b7280;text-align:center;padding:12px 8px 24px">
    Scanned {stats.get('fetched', 0)} postings, AI-reviewed {stats.get('reviewed', 0)} today.<br>
    ⭐ = one of your priority companies (or a similar reputed firm), listed first.
    ✅ = on the Avtar &amp; Seramount BCWI 2026 or GPTW Best Workplaces for Women 2026 list.
    🟡 = reputable company checked by AI. Always check reviews (Glassdoor/AmbitionBox) before
    applying, and never pay a fee to apply.
  </div>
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
