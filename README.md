# Job Digest — fresher jobs in Chennai & Bengaluru

A daily email at **7:30 AM IST** with new non-technical fresher jobs (0–1 year). It covers
Marketing, Management Trainee, Consulting, Product, Strategy & Ops, and growth roles,
**only in Chennai or Bengaluru**, from companies that are safe for women to work at.

## How it works

1. **Collect.** It runs 28 searches (14 roles × 2 cities) on the JSearch API (Google for Jobs). That covers LinkedIn, Indeed,
   Glassdoor, Naukri and company career pages.
2. **Rule filters (free).** These drop:
   - jobs outside Chennai/Bengaluru, including multi-city posts
   - remote jobs
   - tech titles
   - jobs asking for 2+ years of experience
3. **Claude review.** Claude checks each job for role fit, experience, location, office vs hybrid,
   the company's standing and red flags. It also writes a 2-line summary.
4. **Safety rule (`listed_plus_vetted`).** A job is kept if the company is on the recognised list
   (✅ Avtar BCWI 2026 or GPTW Best Workplaces for Women 2026), or if Claude rates it a
   well-known/established company (🟡). Any concerns are shown on the job card.
5. **Dedup.** `data/seen_jobs.json` remembers the jobs already processed, so each email only has new ones.
   Each day's digest is also saved in `digests/`.

All settings are in **`config.yaml`**: roles, cities, AI model, how strict to be and the cost cap.
The company list is **`data/women_friendly_companies.yaml`**. Add trusted companies under `my_additions`.

**Priority companies** are in **`data/priority_companies.yaml`** (your GCC/product list plus similar
reputed firms). Each deep scan searches every one of them in its cities ("<company> graduate / analyst /
marketing / associate jobs in <city>"). Their jobs are reviewed first, use a slightly lower fit bar (5),
and appear at the top of every email and the jobs page with a ⭐ badge. Add a line like
`- Company | other names @ Chennai, Bengaluru` to include more.

---

## Setup (one time, about 20 minutes)

### 1. Get the 3 keys

| Key | Where | Notes |
|---|---|---|
| **JSearch API key** | rapidapi.com → search "JSearch" → Subscribe (free Basic to test) → copy `X-RapidAPI-Key` | Daily use needs a paid plan (~$25/month at 20 searches a day). |
| **Anthropic API key** | console.anthropic.com → API Keys → Create | Add about $5 of credit. Haiku review should be a few dollars a month. |
| **Gmail app password** | myaccount.google.com → Security → turn on 2-Step Verification → search "App passwords" → create one called `job-digest` | A 16-character code. This is NOT your normal Gmail password. |

> If you buy JSearch directly from openwebninja.com instead of RapidAPI, set
> `provider: openwebninja` in `config.yaml`.

### 2. Create the GitHub repo
github.com → **New repository** → name it `job-digest` → choose **Private** → Create. Don't add a README.

### 3. Push the code (Mac Terminal)
```bash
git clone https://github.com/rajaramsrinivasan/adhya-job-digest.git && cd adhya-job-digest
git init && git add . && git commit -m "Job digest"
git branch -M main
git remote add origin https://github.com/<your-username>/job-digest.git
git push -u origin main
```
(If git asks you to sign in, use your GitHub username and a Personal Access Token as the password.)

### 4. Add the secrets
In the repo, go to **Settings → Secrets and variables → Actions → New repository secret** and add these 5:

| Name | Value |
|---|---|
| `JSEARCH_API_KEY` | your RapidAPI key |
| `ANTHROPIC_API_KEY` | your Claude key |
| `GMAIL_USER` | the Gmail address that sends the digest |
| `GMAIL_APP_PASSWORD` | the 16-character app password |
| `DIGEST_TO` | who receives it (comma-separate several addresses) |

### 5. Test it now
Go to the repo's **Actions** tab → **Daily job digest** → **Run workflow**. The email should arrive in about 2–4 minutes.
After that it runs every morning by itself.

---

## Try it on your Mac first (optional)
```bash
cd job-digest
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# offline test: sample jobs, no API keys, no tokens
PYTHONPATH=src python -m jobdigest --sample tests/sample_jobs.json --mock-ai --dry-run
open digests/*.html
# real run without emailing
export JSEARCH_API_KEY=... ANTHROPIC_API_KEY=...
PYTHONPATH=src python -m jobdigest --dry-run
```

## Tuning
- **Too few jobs?** Add roles in `config.yaml`, change `date_posted` to `week`, or lower `min_fit_score` to 5.
- **Too many weak jobs?** Raise `min_fit_score` to 7, or set `safety_mode: listed_only`.
- **Sharper judgement?** Set `model: claude-sonnet-5-5`. It is better but costs about 3–5× more.
- **Change the time.** Edit the `cron` line in `.github/workflows/daily-digest.yml` (it is in UTC; IST = UTC + 5:30).

## Daily vs deep scan
- **Daily (Mon–Sat, 7:30 AM):** only posts from the last 3 days. Cheap, and catches new openings.
- **Deep (Sundays, and every manual "Run workflow"):** every open posting that is still accepting applications,
  3 pages per search. Expired postings are skipped. Jobs you've already been sent never repeat.
