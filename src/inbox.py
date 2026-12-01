"""High-level actions shared by the Streamlit app and the terminal command."""
from . import db
from .google_oauth import credentials_for
from .tools.gmailtools import GmailClient


def gmail_client(user_email):
    return GmailClient(credentials_for(user_email), user_email)


def fetch_emails(user_email, start, end, page_token=None, page_size=50):
    """Fetch one page of inbox emails in [start, end) (aware datetimes) and store new ones.

    Returns (number_of_new_emails, next_page_token).
    """
    client = gmail_client(user_email)
    ids, next_token = client.list_message_ids(start, end, page_token=page_token, max_results=page_size)
    new_ids = [i for i in ids if i not in db.known_gmail_ids(user_email, ids)]
    emails = [client.get_email(i) for i in new_ids]
    emails = [e for e in emails if not client.is_from_me(e)]
    db.add_emails(user_email, emails)
    return len(emails), next_token


def profile_of(user):
    return {"name": user.name, "signature": user.signature, "about_me": user.about_me}


def email_input(record):
    return {"sender": record.sender, "subject": record.subject, "body": record.body}


def summarize(workflow, user, record):
    result = workflow.summarize(email_input(record), profile_of(user))
    db.update_email(user.email, record.gmail_id,
                    category=result["category"], summary=result["summary"], status=db.SUMMARIZED)


def draft(workflow, user, record):
    result = workflow.draft(email_input(record), profile_of(user), record.category, record.summary)
    note = "" if result.get("approved") else f"Proofreader still had concerns: {result.get('feedback', '')}"
    db.update_email(user.email, record.gmail_id,
                    category=result["category"], summary=result.get("summary") or record.summary,
                    draft=result["draft"], draft_note=note, status=db.DRAFTED)


def send(user_email, record, text):
    gmail_client(user_email).send_reply(record, text)
    db.update_email(user_email, record.gmail_id, draft=text, status=db.SENT, sent_at=db.utcnow())
