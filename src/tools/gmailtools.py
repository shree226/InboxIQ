"""Gmail API helpers for one user: list inbox emails in a date range, read them, send replies."""
import base64
import re
import uuid
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parseaddr
from html import escape
from urllib.parse import quote

from bs4 import BeautifulSoup
from googleapiclient.discovery import build


def gmail_link(user_email, thread_id):
    """Link that opens the email's thread in Gmail, in the right Google account."""
    return f"https://mail.google.com/mail/?authuser={quote(user_email)}#all/{thread_id}"


class GmailClient:
    def __init__(self, credentials, user_email):
        self.service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
        self.user_email = user_email.lower()

    # ---------- reading ----------

    def list_message_ids(self, start, end, page_token=None, max_results=50):
        """IDs of inbox messages received between two aware/UTC datetimes. Returns (ids, next_page_token)."""
        query = f"in:inbox after:{int(start.timestamp())} before:{int(end.timestamp())}"
        result = self.service.users().messages().list(
            userId="me", q=query, maxResults=max_results, pageToken=page_token
        ).execute()
        ids = [m["id"] for m in result.get("messages", [])]
        return ids, result.get("nextPageToken")

    def get_email(self, msg_id):
        message = self.service.users().messages().get(userId="me", id=msg_id, format="full").execute()
        payload = message.get("payload", {})
        headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
        received = datetime.fromtimestamp(int(message.get("internalDate", "0")) / 1000, tz=timezone.utc)
        return {
            "id": msg_id,
            "threadId": message.get("threadId"),
            "messageId": headers.get("message-id", ""),
            "references": headers.get("references", ""),
            "sender": headers.get("from", "Unknown"),
            "subject": headers.get("subject", "(no subject)"),
            "body": self._get_email_body(payload),
            "received_at": received.replace(tzinfo=None),  # naive UTC for the database
        }

    def is_from_me(self, email):
        return parseaddr(email["sender"])[1].lower() == self.user_email

    # ---------- sending ----------

    def send_reply(self, record, reply_text):
        """Send reply_text as a reply in the same Gmail thread as the EmailRecord."""
        message = MIMEMultipart("alternative")
        message["to"] = record.sender
        subject = record.subject or ""
        message["subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
        if record.rfc_message_id:
            message["In-Reply-To"] = record.rfc_message_id
            message["References"] = f"{record.references} {record.rfc_message_id}".strip()
        message["Message-ID"] = f"<{uuid.uuid4()}@mail.gmail.com>"

        plain = reply_text.replace("\r\n", "\n")
        html = "<html><body>" + escape(plain).replace("\n", "<br>") + "</body></html>"
        message.attach(MIMEText(plain, "plain", "utf-8"))
        message.attach(MIMEText(html, "html", "utf-8"))

        body = {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode(), "threadId": record.thread_id}
        return self.service.users().messages().send(userId="me", body=body).execute()

    # ---------- body parsing ----------

    def _get_email_body(self, payload):
        """Extract the body, preferring text/plain over text/html, and strip HTML if needed."""
        def decode(data):
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace").strip() if data else ""

        def extract(parts):
            for part in parts:
                mime = part.get("mimeType", "")
                data = part.get("body", {}).get("data", "")
                if mime == "text/plain" and data:
                    return decode(data)
                if mime == "text/html" and data:
                    return self._html_to_text(decode(data))
                if "parts" in part:
                    found = extract(part["parts"])
                    if found:
                        return found
            return ""

        if "parts" in payload:
            body = extract(payload["parts"])
        else:
            body = decode(payload.get("body", {}).get("data", ""))
            if payload.get("mimeType") == "text/html":
                body = self._html_to_text(body)
        return self._clean(body)

    @staticmethod
    def _html_to_text(html):
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "head", "meta", "title"]):
            tag.decompose()
        return soup.get_text(separator="\n", strip=True)

    @staticmethod
    def _clean(text):
        text = text.replace("\r", "")
        text = re.sub(r"[ \t]+", " ", text)
        return re.sub(r"\n{3,}", "\n\n", text).strip()
