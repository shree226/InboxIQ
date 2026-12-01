"""InboxIQ Streamlit dashboard. Run with: streamlit run app.py"""
from datetime import datetime, time, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

import streamlit as st

st.set_page_config(page_title="InboxIQ", page_icon="📬", layout="wide", initial_sidebar_state="expanded")

from src import config, db, inbox  # noqa: E402  (after set_page_config)
from src.google_oauth import (GmailNotConnected, authorization_url,  # noqa: E402
                              complete_sign_in, disconnect)
from src.graph import Workflow  # noqa: E402
from src.structure_outputs import ACTIONABLE_CATEGORIES  # noqa: E402
from src.tools.gmailtools import gmail_link  # noqa: E402

CATEGORY_LABELS = {
    "thesis_research": "Thesis & Research",
    "engineering_school": "Engineering School",
    "events": "Events",
    "job_opportunities": "Jobs & Opportunities",
    "spam_promotions": "Spam & Promotions",
    "other": "Other",
}
RANGES = {"Last 24 hours": 1, "Last 7 days": 7, "Last 30 days": 30, "Custom dates": None}

st.markdown("""
<style>
.block-container { max-width: 1200px; padding-top: 2rem; }
.pill { display:inline-block; border-radius:999px; padding:0.1rem 0.55rem; font-size:0.75rem;
        background:#dfeeee; color:#17464c; margin-right:0.35rem; }
.pill.status { background:#eef0f2; color:#4a5560; }
.pill.sent { background:#e3f4e6; color:#1e6b33; }
.pill.drafted { background:#fff3d6; color:#7a5300; }
.meta { color:#667780; font-size:0.85rem; }
.signin-btn { display:inline-block; padding:0.6rem 1.2rem; border-radius:8px; background:#1f6f78;
              color:white !important; text-decoration:none !important; font-weight:600; }
</style>
""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Loading AI models...")
def get_workflow():
    return Workflow()


def user_tz():
    try:
        return ZoneInfo(st.context.timezone) if st.context.timezone else timezone.utc
    except Exception:
        return timezone.utc


def to_utc_naive(dt):
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def local_time(naive_utc, tz):
    return naive_utc.replace(tzinfo=timezone.utc).astimezone(tz).strftime("%d %b %Y, %H:%M")


# ====================== Sign-in ======================

def handle_oauth_callback():
    """Google redirects back to the app with ?code=...&state=... after sign-in."""
    params = st.query_params
    if "code" in params and "state" in params:
        code, state = params["code"], params["state"]
        st.query_params.clear()
        try:
            email, _, has_refresh = complete_sign_in(code, state)
            st.session_state.user_email = email
            st.session_state.needs_consent = not has_refresh
        except Exception as error:
            st.session_state.auth_error = str(error)
        st.session_state.pop("signin_url", None)
        st.rerun()
    elif "error" in params:
        st.session_state.auth_error = f"Google sign-in was cancelled ({params['error']})."
        st.query_params.clear()
        st.rerun()


def signin_link(label, force_consent=False):
    key = "consent_url" if force_consent else "signin_url"
    if key not in st.session_state:
        st.session_state[key] = authorization_url(force_consent=force_consent)
    # target=_self keeps the sign-in in this tab so Google returns to the same window
    st.markdown(f'<a class="signin-btn" href="{st.session_state[key]}" target="_self">{label}</a>',
                unsafe_allow_html=True)


def sign_in_page():
    st.title("📬 InboxIQ")
    st.subheader("Your AI assistant for a student inbox")
    st.write("Summarizes your Gmail, sorts it into categories, and drafts replies **you approve** before anything is sent.")

    if error := st.session_state.pop("auth_error", None):
        st.error(error)
    missing = config.missing_settings()
    if missing:
        st.error("The app is not configured yet. Missing: " + ", ".join(missing))
        st.stop()

    signin_link("Sign in with Google")
    st.caption("InboxIQ asks for permission to read your inbox and send the replies you approve.")


def reconnect_gmail_notice():
    st.warning("Gmail access needs to be (re)connected before InboxIQ can read or send your email.")
    signin_link("Reconnect Gmail", force_consent=True)


# ====================== Profile ======================

def profile_form(user, first_time):
    if first_time:
        st.title(f"Welcome{', ' + user.name.split()[0] if user.name else ''}! 👋")
        st.write("Tell InboxIQ who you are. This is used to write and sign your replies. You can change it later.")
    else:
        st.title("Profile")

    with st.form("profile"):
        name = st.text_input("Your name", user.name)
        signature = st.text_area(
            "Email signature",
            user.signature or user.name,
            height=120,
            help="Added below 'Best regards,' at the end of every reply.",
            placeholder="Vansh Patel\nMSc Computer Science, XYZ University\nlinkedin.com/in/yourname",
        )
        about = st.text_area(
            "About me",
            user.about_me,
            height=240,
            help="Facts the AI may use in replies. It will never invent facts beyond these.",
            placeholder=("Thesis: Graph neural networks for traffic prediction, supervised by Prof. Shah (AI Lab).\n"
                         "Degree: MSc Computer Science, 2nd year.\n"
                         "Availability: weekdays after 2 pm; travelling 10–15 Dec.\n"
                         "Career: looking for ML engineering internships from June."),
        )
        if st.form_submit_button("Save profile", type="primary"):
            if not name.strip():
                st.error("Please enter your name.")
            else:
                db.update_profile(user.email, name.strip(), signature.strip(), about.strip())
                st.success("Profile saved.")
                st.rerun()

    if not first_time:
        st.divider()
        st.subheader("Account")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Disconnect Gmail", help="Removes InboxIQ's stored access to your Gmail."):
                disconnect(user.email)
                st.session_state.clear()
                st.rerun()
        with col2:
            with st.popover("Delete my data"):
                st.write("Deletes your profile, summaries, and drafts from InboxIQ. Your Gmail is not touched.")
                if st.button("Yes, delete everything", type="primary"):
                    db.delete_user(user.email)
                    st.session_state.clear()
                    st.rerun()


# ====================== Inbox ======================

@st.dialog("Send this reply?")
def confirm_send(user_email, gmail_id, text):
    record = db.get_email(user_email, gmail_id)
    st.markdown(f"**To:** {escape(record.sender)}  \n**Subject:** Re: {escape(record.subject)}")
    st.text(text)
    if st.button("Send now", type="primary"):
        try:
            inbox.send(user_email, record, text)
            st.session_state.flash = "Reply sent."
            st.rerun()
        except GmailNotConnected as error:
            st.error(str(error))
        except Exception as error:
            st.error(f"Gmail could not send the reply: {error}")


def run_batch(label, records, action):
    """Run an AI action over several emails with a progress bar; returns the list of errors."""
    errors = []
    bar = st.progress(0.0, text=label)
    for i, record in enumerate(records, start=1):
        bar.progress(i / len(records), text=f"{label} ({i}/{len(records)}): {record.subject[:60]}")
        try:
            action(record)
        except Exception as error:
            errors.append(f"{record.subject[:60]}: {error}")
    bar.empty()
    return errors


def email_card(user, record, tz):
    with st.container(border=True):
        category = CATEGORY_LABELS.get(record.category, "")
        pills = f'<span class="pill">{category}</span>' if category else ""
        if record.status == db.DRAFTED:
            pills += '<span class="pill drafted">Awaiting approval</span>'
        elif record.status == db.SENT:
            pills += '<span class="pill sent">Replied</span>'
        elif record.status == db.DISMISSED:
            pills += '<span class="pill status">Dismissed</span>'

        st.markdown(
            f"{pills}<br><b>{escape(record.subject)}</b><br>"
            f'<span class="meta">{escape(record.sender)} · {local_time(record.received_at, tz)}</span>',
            unsafe_allow_html=True,
        )
        st.write(record.summary or "_Not summarized yet._")

        b1, b2, _ = st.columns([1.2, 1.4, 4])
        b1.link_button("Open in Gmail ↗", gmail_link(user.email, record.thread_id or record.gmail_id))
        if record.status != db.SENT:
            label = "Regenerate reply" if record.draft else "Draft reply"
            if b2.button(label, key=f"draftbtn_{record.gmail_id}"):
                with st.spinner("Writing a reply..."):
                    try:
                        inbox.draft(get_workflow(), user, record)
                        st.session_state.pop(f"draft_{record.gmail_id}", None)
                    except Exception as error:
                        st.session_state.flash_error = f"Could not draft a reply: {error}"
                st.rerun()

        with st.expander("Original email"):
            st.text(record.body[:10000] or "(empty)")

        if record.status == db.DRAFTED and record.draft:
            if record.draft_note:
                st.warning(record.draft_note)
            key = f"draft_{record.gmail_id}"
            text = st.text_area("Your reply: edit it, then send", record.draft, key=key, height=280)
            c1, c2, c3, _ = st.columns([1, 1, 1, 3])
            if c1.button("Send reply", key=f"send_{record.gmail_id}", type="primary"):
                confirm_send(user.email, record.gmail_id, text)
            if c2.button("Save edits", key=f"save_{record.gmail_id}"):
                db.update_email(user.email, record.gmail_id, draft=text)
                st.toast("Draft saved")
            if c3.button("Dismiss", key=f"dismiss_{record.gmail_id}"):
                db.update_email(user.email, record.gmail_id, status=db.DISMISSED)
                st.rerun()
        elif record.status == db.SENT:
            with st.expander(f"Sent reply ({local_time(record.sent_at, tz) if record.sent_at else ''})"):
                st.text(record.draft)


def inbox_page(user):
    tz = user_tz()
    st.title("Inbox")

    if flash := st.session_state.pop("flash", None):
        st.success(flash)
    if flash_error := st.session_state.pop("flash_error", None):
        st.error(flash_error)
    if not user.about_me:
        st.info("Tip: add facts about yourself under **Profile → About me** so replies can be more specific.")

    # ----- time range -----
    c1, c2, c3 = st.columns([2, 3, 2], vertical_alignment="bottom")
    preset = c1.selectbox("Time range", list(RANGES), index=1)
    now = datetime.now(tz)
    if RANGES[preset] is None:
        today = now.date()
        dates = c2.date_input("From – to", (today - timedelta(days=7), today), max_value=today)
        if not isinstance(dates, tuple) or len(dates) != 2:
            st.info("Pick both a start and an end date.")
            st.stop()
        start = datetime.combine(dates[0], time.min, tzinfo=tz)
        end = min(datetime.combine(dates[1] + timedelta(days=1), time.min, tzinfo=tz), now)
        range_key = f"custom:{dates[0]}:{dates[1]}"
    else:
        start, end = now - timedelta(days=RANGES[preset]), now
        range_key = preset

    tokens = st.session_state.setdefault("next_page", {})

    def fetch(page_token=None):
        try:
            with st.spinner("Fetching emails from Gmail..."):
                count, tokens[range_key] = inbox.fetch_emails(user.email, start, end, page_token)
            st.session_state.flash = f"Fetched {count} new email(s)."
        except GmailNotConnected:
            st.session_state.gmail_disconnected = True
        except Exception as error:
            st.session_state.flash_error = f"Could not fetch emails: {error}"
        st.rerun()

    if c3.button("Fetch emails", type="primary", use_container_width=True):
        fetch()
    if st.session_state.get("gmail_disconnected"):
        reconnect_gmail_notice()
        st.stop()

    # ----- list -----
    search = st.text_input("Search", placeholder="Search subject, sender, summary or body", label_visibility="collapsed")
    records = db.list_emails(user.email, to_utc_naive(start), to_utc_naive(end) + timedelta(minutes=1), search)

    if tokens.get(range_key):
        if st.button("Load more emails from this period"):
            fetch(tokens[range_key])

    if not records:
        st.info("No emails stored for this period yet. Click **Fetch emails**.")
        return

    to_summarize = [r for r in records if r.status == db.NEW]
    to_draft = [r for r in records if r.status == db.SUMMARIZED and r.category in ACTIONABLE_CATEGORIES]

    a1, a2, _ = st.columns([2, 2, 3])
    if a1.button(f"Summarize {len(to_summarize)} new email(s)", disabled=not to_summarize, use_container_width=True):
        errors = run_batch("Summarizing", to_summarize, lambda r: inbox.summarize(get_workflow(), user, r))
        if errors:
            st.session_state.flash_error = f"{len(errors)} email(s) failed: " + errors[0]
        st.rerun()
    if a2.button(f"Draft replies for {len(to_draft)} email(s)", disabled=not to_draft, use_container_width=True,
                 help="Drafts replies for summarized emails in Thesis, School, Events and Jobs."):
        errors = run_batch("Drafting replies", to_draft, lambda r: inbox.draft(get_workflow(), user, r))
        if errors:
            st.session_state.flash_error = f"{len(errors)} draft(s) failed: " + errors[0]
        st.rerun()

    # ----- filter -----
    counts = {"All": len(records), "Awaiting approval": sum(r.status == db.DRAFTED for r in records)}
    for key, label in CATEGORY_LABELS.items():
        n = sum(r.category == key for r in records)
        if n:
            counts[label] = n
    counts["Replied"] = sum(r.status == db.SENT for r in records)
    choice = st.segmented_control("Show", [f"{k} ({v})" for k, v in counts.items()],
                                  default=f"All ({len(records)})", label_visibility="collapsed")
    chosen = (choice or "All").rsplit(" (", 1)[0]

    label_to_key = {v: k for k, v in CATEGORY_LABELS.items()}
    if chosen == "Awaiting approval":
        records = [r for r in records if r.status == db.DRAFTED]
    elif chosen == "Replied":
        records = [r for r in records if r.status == db.SENT]
    elif chosen in label_to_key:
        records = [r for r in records if r.category == label_to_key[chosen]]

    for record in records:
        email_card(user, record, tz)


# ====================== Main ======================

handle_oauth_callback()

user_email = st.session_state.get("user_email")
user = db.get_user(user_email) if user_email else None
if user is None:
    st.session_state.pop("user_email", None)
    sign_in_page()
    st.stop()

with st.sidebar:
    st.title("📬 InboxIQ")
    st.caption(f"Signed in as **{user.email}**")
    page = st.radio("Page", ["Inbox", "Profile"], label_visibility="collapsed")
    st.divider()
    if st.button("Sign out", use_container_width=True):
        st.session_state.clear()
        st.rerun()

if st.session_state.pop("needs_consent", False) or not user.gmail_token:
    reconnect_gmail_notice()

if not user.onboarded:
    profile_form(user, first_time=True)
elif page == "Profile":
    profile_form(user, first_time=False)
else:
    inbox_page(user)
