"""Write .streamlit/secrets.toml from your .env, ready to paste into Streamlit Cloud.

The generated file is git-ignored. Never commit it.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, security

KEYS = ["GROQ_API_KEY", "GROQ_MODEL", "DATABASE_URL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
        "REDIRECT_URI", "ALLOWED_EMAILS"]


def toml_string(value):
    return json.dumps(value)  # JSON string escaping is valid TOML basic-string escaping


if __name__ == "__main__":
    lines = ["# Paste this whole file into Streamlit Cloud > App settings > Secrets", ""]
    for key in KEYS:
        value = config.get_setting(key)
        if value:
            lines.append(f"{key} = {toml_string(value)}")
        else:
            lines.append(f"# {key} = \"...\"   <- not set in .env")
    # Same key as local so tokens stored in a shared Postgres DB stay readable
    lines.append(f"ENCRYPTION_KEY = {toml_string(security.local_key_text())}")

    problems = []
    if not config.get_setting("DATABASE_URL"):
        problems.append("DATABASE_URL is not set: cloud data would be lost on every restart.")
    if not (config.get_setting("GOOGLE_CLIENT_ID") and config.get_setting("GOOGLE_CLIENT_SECRET")):
        problems.append("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are not set (create a Web OAuth client).")
    if "localhost" in config.redirect_uri():
        problems.append("REDIRECT_URI still points to localhost: set it to your https://<app>.streamlit.app URL.")

    out = config.PROJECT_ROOT / ".streamlit" / "secrets.toml"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out.relative_to(config.PROJECT_ROOT)}")
    for p in problems:
        print("WARNING:", p)
