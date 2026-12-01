"""Database models and queries. Works with Postgres (cloud) or SQLite (local default)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import (DateTime, ForeignKey, String, Text, create_engine, delete, or_,
                        select)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from . import config

# Email status values
NEW, SUMMARIZED, DRAFTED, SENT, DISMISSED = "new", "summarized", "drafted", "sent", "dismissed"


def utcnow():
    """Naive UTC timestamp (stored the same way in SQLite and Postgres)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    signature: Mapped[str] = mapped_column(Text, default="")
    about_me: Mapped[str] = mapped_column(Text, default="")
    gmail_token: Mapped[str | None] = mapped_column(Text, nullable=True)  # encrypted JSON
    onboarded: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class EmailRecord(Base):
    __tablename__ = "emails"

    user_email: Mapped[str] = mapped_column(
        String(320), ForeignKey("users.email", ondelete="CASCADE"), primary_key=True
    )
    gmail_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(64), default="")
    rfc_message_id: Mapped[str] = mapped_column(Text, default="")
    references: Mapped[str] = mapped_column(Text, default="")
    sender: Mapped[str] = mapped_column(Text, default="")
    subject: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime] = mapped_column(DateTime, index=True)

    category: Mapped[str] = mapped_column(String(40), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    draft: Mapped[str] = mapped_column(Text, default="")
    draft_note: Mapped[str] = mapped_column(Text, default="")  # proofreader concerns, errors
    status: Mapped[str] = mapped_column(String(20), default=NEW)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OAuthState(Base):
    __tablename__ = "oauth_states"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


_engine = create_engine(config.database_url(), pool_pre_ping=True)
Session = sessionmaker(_engine, expire_on_commit=False)
Base.metadata.create_all(_engine)


# ---------- users ----------

def get_user(email):
    with Session() as s:
        return s.get(User, email.lower())


def save_login(email, name, encrypted_token):
    """Create the user on first sign-in, or update their stored Gmail token."""
    email = email.lower()
    with Session.begin() as s:
        user = s.get(User, email)
        if user is None:
            user = User(email=email, name=name or "", signature=name or "")
            s.add(user)
        if encrypted_token:
            user.gmail_token = encrypted_token
        return user


def save_token(email, encrypted_token):
    with Session.begin() as s:
        user = s.get(User, email.lower())
        if user:
            user.gmail_token = encrypted_token


def update_profile(email, name, signature, about_me):
    with Session.begin() as s:
        user = s.get(User, email.lower())
        user.name, user.signature, user.about_me = name, signature, about_me
        user.onboarded = True


def delete_user(email):
    with Session.begin() as s:
        s.execute(delete(EmailRecord).where(EmailRecord.user_email == email.lower()))
        s.execute(delete(User).where(User.email == email.lower()))


# ---------- OAuth state (CSRF protection across the Google redirect) ----------

def save_oauth_state(state):
    with Session.begin() as s:
        s.execute(delete(OAuthState).where(OAuthState.created_at < utcnow() - timedelta(hours=1)))
        s.add(OAuthState(state=state))


def consume_oauth_state(state):
    """True if the state was issued by us in the last 15 minutes (each state works once)."""
    with Session.begin() as s:
        row = s.get(OAuthState, state)
        if row is None:
            return False
        s.delete(row)
        return row.created_at > utcnow() - timedelta(minutes=15)


# ---------- emails ----------

def known_gmail_ids(user_email, gmail_ids):
    if not gmail_ids:
        return set()
    with Session() as s:
        rows = s.execute(
            select(EmailRecord.gmail_id).where(
                EmailRecord.user_email == user_email, EmailRecord.gmail_id.in_(gmail_ids)
            )
        )
        return {r[0] for r in rows}


def add_emails(user_email, emails):
    """Insert newly fetched emails (dicts from GmailClient.get_email). Existing ones are left alone."""
    existing = known_gmail_ids(user_email, [e["id"] for e in emails])
    with Session.begin() as s:
        for e in emails:
            if e["id"] in existing:
                continue
            s.add(EmailRecord(
                user_email=user_email,
                gmail_id=e["id"],
                thread_id=e["threadId"] or "",
                rfc_message_id=e["messageId"] or "",
                references=e["references"] or "",
                sender=e["sender"],
                subject=e["subject"],
                body=e["body"],
                received_at=e["received_at"],
            ))


def list_emails(user_email, start, end, search=""):
    """Emails received in [start, end) (naive UTC), newest first, optionally filtered by text."""
    with Session() as s:
        q = select(EmailRecord).where(
            EmailRecord.user_email == user_email,
            EmailRecord.received_at >= start,
            EmailRecord.received_at < end,
        )
        if search.strip():
            pattern = f"%{search.strip()}%"
            q = q.where(or_(
                EmailRecord.subject.ilike(pattern),
                EmailRecord.sender.ilike(pattern),
                EmailRecord.summary.ilike(pattern),
                EmailRecord.body.ilike(pattern),
            ))
        return list(s.scalars(q.order_by(EmailRecord.received_at.desc())))


def get_email(user_email, gmail_id):
    with Session() as s:
        return s.get(EmailRecord, (user_email, gmail_id))


def update_email(user_email, gmail_id, **fields):
    with Session.begin() as s:
        record = s.get(EmailRecord, (user_email, gmail_id))
        for key, value in fields.items():
            setattr(record, key, value)
