"""Check that everything InboxIQ needs is configured."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config

client = config.google_client_config() or {}
client_type = next(iter(client), None)

print("InboxIQ preflight")
required = {
    "GROQ_API_KEY": bool(config.groq_key()),
    "Google OAuth client": bool(client),
}
failed = False
for name, ready in required.items():
    print(f"- {name}: {'READY' if ready else 'MISSING'}")
    failed |= not ready

print(f"- OAuth client type: {client_type or '-'}"
      + ("  (fine locally; Streamlit Cloud needs a 'web' client)" if client_type == "installed" else ""))
print(f"- REDIRECT_URI: {config.redirect_uri()}")
db_url = config.database_url()
print(f"- Database: {'Postgres' if db_url.startswith('postgresql') else 'local SQLite (data/inboxiq.sqlite3)'}")
print(f"- ENCRYPTION_KEY: {'set' if config.get_setting('ENCRYPTION_KEY') else 'not set (local key file is used)'}")
print(f"- ALLOWED_EMAILS: {', '.join(sorted(config.allowed_emails())) or 'not set (any Google test user)'}")

if failed:
    print("\nComplete the missing items before running InboxIQ.")
    raise SystemExit(1)

try:
    from src import db  # noqa: F401  (connects and creates tables)
    print("\nDatabase connection OK. Ready to run.")
except Exception as error:
    print(f"\nDatabase connection FAILED: {error}")
    raise SystemExit(1)
