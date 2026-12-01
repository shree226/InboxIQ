from typing import List

from typing_extensions import TypedDict


class EmailInput(TypedDict):
    sender: str
    subject: str
    body: str


class Profile(TypedDict):
    name: str
    signature: str
    about_me: str


class GraphState(TypedDict, total=False):
    # inputs
    email: EmailInput
    profile: Profile
    mode: str            # "summarize" (categorize + summary only) or "draft" (also write a reply)
    # analysis
    category: str
    summary: str
    # drafting
    draft: str           # final reply including signature
    feedback: str        # last proofreader feedback
    approved: bool       # proofreader verdict on the last draft
    trials: int
    history: List[str]   # previous drafts + feedback, shown to the writer on rewrites
