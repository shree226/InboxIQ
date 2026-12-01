"""'Sign in with Google' for every user, plus loading each user's Gmail credentials."""
import json
import secrets

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from . import config, db, security

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.modify",  # read inbox and send replies
]


class GmailNotConnected(Exception):
    """The user has no usable Gmail token and must sign in (again)."""


def _flow():
    client = config.google_client_config()
    if not client:
        raise RuntimeError("Google OAuth client is not configured. See README > Google Cloud setup.")
    return Flow.from_client_config(
        client, scopes=SCOPES, redirect_uri=config.redirect_uri(), autogenerate_code_verifier=False
    )


def authorization_url(force_consent=False):
    """URL for the 'Sign in with Google' button. force_consent asks Google for a fresh refresh token."""
    state = secrets.token_urlsafe(32)
    db.save_oauth_state(state)
    url, _ = _flow().authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent" if force_consent else "select_account",
        state=state,
    )
    return url


def complete_sign_in(code, state):
    """Exchange Google's redirect code for tokens. Returns (email, name, has_refresh_token)."""
    if not db.consume_oauth_state(state):
        raise RuntimeError("Sign-in link expired or was already used. Please sign in again.")

    flow = _flow()
    flow.fetch_token(code=code)
    creds = flow.credentials

    info = build("oauth2", "v2", credentials=creds, cache_discovery=False).userinfo().get().execute()
    email = info["email"].lower()
    name = info.get("name", "")

    allowed = config.allowed_emails()
    if allowed and email not in allowed:
        raise PermissionError(f"{email} is not allowed to use this app.")

    token = json.loads(creds.to_json())
    if not token.get("refresh_token"):
        # Google only sends a refresh token on first consent: keep the one we stored before
        previous = _stored_token(db.get_user(email))
        if previous and previous.get("refresh_token"):
            token["refresh_token"] = previous["refresh_token"]

    db.save_login(email, name, security.encrypt(json.dumps(token)))
    return email, name, bool(token.get("refresh_token"))


def _stored_token(user):
    if not user or not user.gmail_token:
        return None
    raw = security.decrypt(user.gmail_token)
    return json.loads(raw) if raw else None


def credentials_for(email):
    """Valid Gmail credentials for a signed-in user, refreshing them if needed."""
    token = _stored_token(db.get_user(email))
    if not token or not token.get("refresh_token"):
        raise GmailNotConnected("Gmail access is missing. Please reconnect Gmail.")

    creds = Credentials.from_authorized_user_info(token, SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except RefreshError as error:
            db.save_token(email, None)
            raise GmailNotConnected(f"Gmail access expired ({error}). Please reconnect Gmail.") from error
        db.save_token(email, security.encrypt(creds.to_json()))
    return creds


def disconnect(email):
    db.save_token(email, None)
