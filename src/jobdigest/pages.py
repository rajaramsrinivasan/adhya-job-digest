"""Keep a running list of matched jobs and publish it as a filterable web page (GitHub Pages)."""
import json
from datetime import datetime, timedelta
from pathlib import Path

from .digest import group_of, slug


def update_store(store_path: Path, new_jobs: list[dict], groups: list[dict], today: str, keep_days: int) -> list[dict]:
    store = json.loads(store_path.read_text()) if store_path.exists() else []
    known = {j["id"] for j in store}
    for j in new_jobs:
        if j["id"] in known:
            continue
        ai = j["ai"]
        store.append({
            "id": j["id"], "title": j["title"], "company": j["company"], "city": j["city"],
            "group": group_of(j, groups)["name"], "tag": j["tag"], "listed_as": j.get("listed_as") or "", "priority": j.get("priority") or "",
            "stretch": bool(j.get("stretch")), "fit": ai.get("fit_score"),
            "experience": ai.get("experience_text") or "", "summary": ai.get("summary") or "",
            "skills": [str(x) for x in (ai.get("key_skills") or [])][:6],
            "flags": ai.get("red_flags") or [], "apply": j["apply_link"], "via": j["publisher"],
            "first_seen": today,
        })
    cutoff = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=keep_days)).strftime("%Y-%m-%d")
    store = [j for j in store if j["first_seen"] >= cutoff]
    store.sort(key=lambda j: j["first_seen"], reverse=True)
    store_path.write_text(json.dumps(store, indent=1, ensure_ascii=False))
    return store


def build_page(store: list[dict], groups: list[dict], updated: str, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / ".nojekyll").write_text("")
    meta = [{"name": g["name"], "color": g["color"], "slug": slug(g["name"])} for g in groups]
    data = json.dumps(store, ensure_ascii=False).replace("</", "<\\/")
    html = PAGE.replace("__DATA__", data).replace("__GROUPS__", json.dumps(meta)) \
               .replace("__UPDATED__", updated)
    (out_dir / "index.html").write_text(html)


PAGE = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fresher Jobs · Chennai & Bengaluru</title>
<meta name="robots" content="noindex">
<style>
:root{--bg:#eef0f5;--card:#fff;--ink:#111827;--mute:#6b7280;--line:#e5e7eb;--accent:#6f42c1}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
header{background:linear-gradient(135deg,#6f42c1,#d63384);color:#fff;padding:28px 18px 70px}
header .in{max-width:880px;margin:0 auto}
header small{letter-spacing:.08em;text-transform:uppercase;opacity:.85;font-size:12px}
header h1{margin:6px 0 4px;font-size:clamp(24px,5vw,34px);line-height:1.15}
header p{margin:0;opacity:.92}
main{max-width:880px;margin:-52px auto 40px;padding:0 12px}
.panel{background:var(--card);border-radius:16px;padding:14px;box-shadow:0 6px 24px rgba(17,24,39,.08);position:sticky;top:8px;z-index:5}
.tabs{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tab{flex:none;border:1.5px solid var(--line);background:#fff;border-radius:999px;padding:7px 14px;font-weight:600;font-size:14px;cursor:pointer;color:var(--ink)}
.tab .n{opacity:.6;font-weight:500;margin-left:4px}
.tab.on{color:#fff;border-color:transparent}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.row input[type=search]{flex:1 1 200px;border:1.5px solid var(--line);border-radius:10px;padding:9px 12px;font:inherit}
.row select{border:1.5px solid var(--line);border-radius:10px;padding:9px 10px;font:inherit;background:#fff}
.tog{display:flex;align-items:center;gap:6px;font-size:14px;color:#374151;padding:6px 4px}
.count{color:var(--mute);font-size:13px;margin:14px 4px 8px}
.card{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--c);border-radius:14px;padding:16px;margin-bottom:12px}
.card h3{margin:0;font-size:17px;line-height:1.3}
.co{color:#4b5563;font-weight:600;margin:3px 0 10px;font-size:14px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
.chip{font-size:12px;padding:3px 9px;border-radius:999px;background:#f1f3f5;color:#374151;white-space:nowrap}
.chip.fit{background:#e7efff;color:#1d4ed8}.chip.rec{background:#d1e7dd;color:#0f5132}
.chip.vet{background:#fff3cd;color:#664d03}.chip.str{background:#ffedd5;color:#9a3412}
.chip.new{background:#111827;color:#fff}.chip.pri{background:#fde68a;color:#7c2d12;font-weight:600}
.sum{margin:4px 0 0;color:#1f2937;font-size:14px}
.skills{margin:-4px 0 10px;font-size:13px;color:#374151;line-height:1.5}.skills b{color:#111827}
.flags{margin-top:10px;padding:9px 12px;border-radius:8px;background:#fff8f1;color:#9a3412;font-size:13px}
.foot{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:12px;flex-wrap:wrap}
.apply{background:var(--c);color:#fff;text-decoration:none;font-weight:700;padding:10px 18px;border-radius:10px}
.via{color:#9ca3af;font-size:12px}
.empty{background:#fff;border-radius:14px;padding:28px;text-align:center;color:var(--mute)}
footer{max-width:880px;margin:0 auto 40px;padding:0 16px;color:var(--mute);font-size:12px;text-align:center}
@media (max-width:520px){.foot .apply{flex:1;text-align:center}.panel{position:static}}
</style></head>
<body>
<header><div class="in">
  <small>Updated __UPDATED__</small>
  <h1>Fresher jobs in Chennai &amp; Bengaluru</h1>
  <p>Non-tech roles at women-friendly and reputable companies, screened by AI.</p>
</div></header>
<main>
  <div class="panel">
    <div class="tabs" id="tabs"></div>
    <div class="row">
      <input type="search" id="q" placeholder="Search title, company…">
      <select id="city"><option value="">Both cities</option><option>Chennai</option><option>Bengaluru</option></select>
      <select id="sort"><option value="new">Newest first</option><option value="fit">Best fit first</option></select>
    </div>
    <div class="row">
      <label class="tog"><input type="checkbox" id="pri"> ⭐ Priority companies only</label>
      <label class="tog"><input type="checkbox" id="rec"> ✅ Women-friendly list only</label>
      <label class="tog"><input type="checkbox" id="str" checked> Include stretch (1–2 yrs)</label>
    </div>
  </div>
  <div class="count" id="count"></div>
  <div id="list"></div>
</main>
<footer>✅ = on Avtar &amp; Seramount BCWI 2026 or GPTW Best Workplaces for Women 2026 · 🟡 = reputable company, AI-checked.
Jobs stay listed for 45 days — some may have closed. Check company reviews before applying and never pay a fee to apply.</footer>
<script>
const JOBS = __DATA__;
const GROUPS = __GROUPS__;
const UPDATED = "__UPDATED__";
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const color = g => (GROUPS.find(x => x.name === g) || {color:"#6f42c1"}).color;
let active = "";
const fromHash = decodeURIComponent(location.hash.slice(1));
const hit = GROUPS.find(g => g.slug === fromHash); if (hit) active = hit.name;

function tabs() {
  const all = [{name:"", label:"All", color:"#111827"}].concat(GROUPS.map(g => ({...g, label:g.name})));
  $("#tabs").innerHTML = all.map(g => {
    const n = g.name ? JOBS.filter(j => j.group === g.name).length : JOBS.length;
    const on = g.name === active;
    return `<button class="tab ${on?"on":""}" style="${on?`background:${g.color}`:""}" data-g="${esc(g.name)}">${esc(g.label)}<span class="n">${n}</span></button>`;
  }).join("");
  document.querySelectorAll(".tab").forEach(b => b.onclick = () => {
    active = b.dataset.g;
    const g = GROUPS.find(x => x.name === active);
    history.replaceState(null, "", g ? "#" + g.slug : location.pathname);
    tabs(); render();
  });
}
function render() {
  const q = $("#q").value.toLowerCase().trim(), city = $("#city").value;
  let rows = JOBS.filter(j => (!active || j.group === active) && (!city || j.city === city)
    && (!$("#rec").checked || j.tag === "recognised") && (!$("#pri").checked || j.priority) && ($("#str").checked || !j.stretch)
    && (!q || (j.title + " " + j.company + " " + j.summary + " " + (j.skills||[]).join(" ")).toLowerCase().includes(q)));
  if ($("#sort").value === "fit") rows.sort((a,b) => (b.fit||0) - (a.fit||0));
  rows.sort((a,b) => (b.priority?1:0) - (a.priority?1:0));  // priority companies first (stable)
  $("#count").textContent = `${rows.length} job${rows.length===1?"":"s"}`;
  $("#list").innerHTML = rows.map(j => {
    const tag = j.tag === "recognised" ? `<span class="chip rec">✅ Women-friendly${j.listed_as ? " · " + esc(j.listed_as) : ""}</span>`
              : `<span class="chip vet">🟡 Reputable</span>`;
    const pri = j.priority ? '<span class="chip pri">⭐ Priority company</span>' : "";
    return `<article class="card" style="--c:${color(j.group)}">
      <h3>${esc(j.title)}</h3><div class="co">${esc(j.company)}</div>
      ${(j.skills||[]).length ? `<div class="skills">🧩 <b>Key skills:</b> ${esc(j.skills.join(" · "))}</div>` : ""}
      <div class="chips">${j.first_seen === UPDATED ? '<span class="chip new">NEW</span>' : ""}${pri}
        <span class="chip">📍 ${esc(j.city)}</span><span class="chip">🎓 ${esc(j.experience)}</span>
        <span class="chip fit">★ Fit ${esc(j.fit)}/10</span>${tag}
        ${j.stretch ? '<span class="chip str">↗ Stretch · 1–2 yrs</span>' : ""}
        <span class="chip">🗓 Added ${esc(j.first_seen)}</span></div>
      <p class="sum">${esc(j.summary)}</p>
      ${j.flags.length ? `<div class="flags">⚠️ <b>Check:</b> ${esc(j.flags.join("; "))}</div>` : ""}
      <div class="foot"><a class="apply" href="${esc(j.apply)}" target="_blank" rel="noopener">Apply now →</a>
        <span class="via">via ${esc(j.via)} · ${esc(j.group)}</span></div></article>`;
  }).join("") || '<div class="empty">No jobs match these filters.</div>';
}
["#q","#city","#sort","#rec","#str","#pri"].forEach(s => $(s).addEventListener("input", render));
tabs(); render();
</script>
</body></html>"""
