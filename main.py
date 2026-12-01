"""Terminal mode: fetch, summarize and (optionally) draft replies for one user.

Drafts are stored for approval in the dashboard; nothing is sent.
The user must have signed in to the dashboard once so their Gmail access is stored.

Usage:
    python main.py --user you@gmail.com --days 7 [--draft]
"""
import argparse
from datetime import datetime, timedelta, timezone

from colorama import Fore, Style

from src import config, db, inbox
from src.graph import Workflow
from src.structure_outputs import ACTIONABLE_CATEGORIES


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--user", required=True, help="Gmail address of a user who signed in to the dashboard")
    parser.add_argument("--days", type=int, default=1, help="How many days back to fetch (default 1)")
    parser.add_argument("--draft", action="store_true", help="Also draft replies for actionable emails")
    args = parser.parse_args()

    missing = config.missing_settings()
    if missing:
        raise SystemExit("Missing configuration: " + ", ".join(missing))
    user = db.get_user(args.user)
    if user is None:
        raise SystemExit(f"{args.user} has not signed in to the dashboard yet.")

    end = datetime.now(timezone.utc)
    start = end - timedelta(days=args.days)
    print(Fore.YELLOW + f"Fetching emails from the last {args.days} day(s)..." + Style.RESET_ALL)
    token, total = None, 0
    while True:
        count, token = inbox.fetch_emails(user.email, start, end, token)
        total += count
        if not token:
            break
    print(Fore.GREEN + f"{total} new email(s) stored." + Style.RESET_ALL)

    workflow = Workflow()
    window = (start.replace(tzinfo=None), end.replace(tzinfo=None) + timedelta(minutes=1))
    for record in db.list_emails(user.email, *window):
        if record.status == db.NEW:
            inbox.summarize(workflow, user, record)
            record = db.get_email(user.email, record.gmail_id)
            print(Fore.CYAN + f"[{record.category}] {record.subject}" + Style.RESET_ALL)
            print(f"   {record.summary}")
        if args.draft and record.status == db.SUMMARIZED and record.category in ACTIONABLE_CATEGORIES:
            inbox.draft(workflow, user, record)
            print(Fore.MAGENTA + f"   Draft ready for approval: {record.subject}" + Style.RESET_ALL)

    print(Fore.GREEN + "Done. Review and send drafts in the dashboard." + Style.RESET_ALL)


if __name__ == "__main__":
    main()
