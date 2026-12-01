# InboxIQ

A multi-user AI email assistant for students and researchers. Each user signs in with Google, sets up their name, signature and a short "About me", then picks a time range. InboxIQ fetches those emails, categorizes and summarizes them, and drafts replies **inside the dashboard**. Every reply is reviewed, edited and sent by the user. Nothing is sent or written into Gmail without a click.

## Features

- **Sign in with Google**: each user's Gmail address is their ID; data is kept per user.
- **Profile**: name, multi-line email signature, and "About me" facts the AI may use in replies.
- **Time range**: last 24 hours / 7 days / 30 days, or custom dates; fetched 50 at a time with **Load more**.
- **Summaries + categories** with an **Open in Gmail** button for each email.
- **Draft replies** (one email or all actionable ones), written by an AI writer and checked by an AI proofreader.
- **Human approval**: edit the draft, then **Send reply** (sent in the original Gmail thread), save, or dismiss.
- Search, filters by category, "Awaiting approval" and "Replied" views.

## How it works

![Workflow](docs/workflow.png)

Each email runs through a LangGraph workflow: `analyze_email` (category + summary) → `write_draft` → `proofread_draft` (rewrites up to 3 times) → `add_signature`. The result is stored for approval; sending happens only from the dashboard.

| Category | "Draft replies" button |
|---|---|
| Thesis & Research, Engineering School, Events, Jobs & Opportunities | Drafted automatically |
| Spam & Promotions, Other | Skipped (use "Draft reply" on the email if you want one) |

## Project structure

```
├── app.py                   Streamlit dashboard (sign-in, profile, inbox)
├── main.py                  Terminal mode: fetch + summarize (+ draft) for one user
├── requirements.txt
├── .env.example             Template for local settings
├── .streamlit/              Theme + secrets template
├── docs/                    Workflow diagram
├── scripts/
│   ├── preflight.py         Check your setup
│   ├── export_secrets.py    Generate secrets for Streamlit Cloud
│   ├── generate_workflow.py Regenerate docs/workflow.png
│   └── deploy_api.py        Optional local REST API
└── src/
    ├── config.py            Settings and paths
    ├── db.py                Users + emails (Postgres or SQLite)
    ├── security.py          Encryption of stored Gmail tokens
    ├── google_oauth.py      Sign in with Google, per-user Gmail credentials
    ├── inbox.py             Fetch / summarize / draft / send actions
    ├── graph.py, nodes.py, state.py   LangGraph workflow
    ├── agents.py, prompts.py, structure_outputs.py   LLM chains (Groq)
    └── tools/gmailtools.py  Gmail API client
```

## 1. Google Cloud setup (once)

1. In [Google Cloud Console](https://console.cloud.google.com/), select your project and enable the **Gmail API**.
2. **OAuth consent screen**: user type *External*, publishing status *Testing*. Under **Test users**, add the Gmail address of every person who will use the app (up to 100).
3. **Credentials → Create credentials → OAuth client ID**:
   - For local use you can keep your existing **Desktop** client as `credentials.json` in the project root.
   - For Streamlit Cloud, create a **Web application** client with these *Authorized redirect URIs*:
     `http://localhost:8501` and `https://<your-app-name>.streamlit.app`. Copy its client ID and secret.

> In *Testing* mode Google expires each user's access after 7 days; users simply sign in again.

## 2. Run locally (Windows)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env        # then add your GROQ_API_KEY
.\.venv\Scripts\python.exe scripts\preflight.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open http://localhost:8501 and click **Sign in with Google**. Locally, data is stored in `data/inboxiq.sqlite3`.

Terminal mode (after signing in to the dashboard once):

```powershell
.\.venv\Scripts\python.exe main.py --user you@gmail.com --days 7 --draft
```

## 3. Deploy to Streamlit Community Cloud

1. Create a free Postgres database on [Neon](https://neon.tech) or [Supabase](https://supabase.com) and copy its connection URL.
2. In `.env` set `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `REDIRECT_URI=https://<your-app-name>.streamlit.app`, and optionally `ALLOWED_EMAILS`.
3. Run `.\.venv\Scripts\python.exe scripts\export_secrets.py`. It writes `.streamlit/secrets.toml` (git-ignored).
4. Push the repo to GitHub, then on https://share.streamlit.io click **Create app**, pick the repo, branch `main`, file `app.py`.
   Choose the app URL you used in `REDIRECT_URI`.
5. In **Advanced settings**, pick Python **3.12** and paste the contents of `.streamlit/secrets.toml` into **Secrets**. Deploy.

## Never commit

`.env`, `credentials.json`, `token.json`, `.streamlit/secrets.toml`, `data/secret.key`, `data/*.sqlite3`, `data/*.db`. These are already in `.gitignore`.
