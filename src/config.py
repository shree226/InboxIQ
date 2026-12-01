"""Central configuration: project paths and settings.

Settings are read from (first match wins):
  1. real environment variables
  2. the `.env` file in the project root (local runs)
  3. Streamlit secrets (`.streamlit/secrets.toml` locally, or the Secrets box on Streamlit Cloud)
"""
import json
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CREDENTIALS_FILE = PROJECT_ROOT / "credentials.json"
LOCAL_DB_FILE = DATA_DIR / "inboxiq.sqlite3"
LOCAL_KEY_FILE = DATA_DIR / "secret.key"

load_dotenv(PROJECT_ROOT / ".env")

# Google may return previously granted scopes too; don't treat that as an error.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


def _load_streamlit_secrets():
    """Copy top-level Streamlit secrets into os.environ (without overriding existing values)."""
    try:
        import streamlit as st

        for key, value in st.secrets.items():
            if isinstance(value, (str, int, float, bool)) and key not in os.environ:
                os.environ[key] = str(value)
    except Exception:
        # Not running under Streamlit, or no secrets file: nothing to load.
        pass


_load_streamlit_secrets()


def get_setting(*names, default=""):
    """Return the first non-empty, non-placeholder value among the given setting names."""
    for name in names:
        value = (os.getenv(name) or "").strip()
        if value and not value.lower().startswith("your_"):
            return value
    return default


def groq_key():
    return get_setting("GROQ_API_KEY", "GROQ_KEY")


def groq_model():
    return get_setting("GROQ_MODEL", default="openai/gpt-oss-20b")


def database_url():
    """Postgres URL from DATABASE_URL, or a local SQLite file when it is not set."""
    url = get_setting("DATABASE_URL")
    if not url:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{LOCAL_DB_FILE.as_posix()}"
    # Use the psycopg (v3) driver for Postgres URLs such as the ones Neon/Supabase give you
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def redirect_uri():
    """Where Google sends users back after sign-in: your app's URL."""
    return get_setting("REDIRECT_URI", default="http://localhost:8501")


def google_client_config():
    """OAuth client config from GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET, or from credentials.json."""
    client_id = get_setting("GOOGLE_CLIENT_ID")
    client_secret = get_setting("GOOGLE_CLIENT_SECRET")
    if client_id and client_secret:
        return {
            "web": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [redirect_uri()],
            }
        }
    if CREDENTIALS_FILE.exists():
        return json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
    return None


def allowed_emails():
    """Optional allow-list of Gmail addresses (comma separated). Empty means anyone who can sign in."""
    raw = get_setting("ALLOWED_EMAILS")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def missing_settings():
    """List of required settings that are not configured yet."""
    missing = []
    if not groq_key():
        missing.append("GROQ_API_KEY")
    if not google_client_config():
        missing.append("Google OAuth client (GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET, or credentials.json)")
    return missing
