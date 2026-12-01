from enum import Enum

from pydantic import BaseModel, Field


class EmailCategory(str, Enum):
    thesis_research = "thesis_research"
    engineering_school = "engineering_school"
    events = "events"
    spam_promotions = "spam_promotions"
    job_opportunities = "job_opportunities"
    other = "other"


# Categories whose emails usually deserve a reply ("Draft replies" button drafts only these)
ACTIONABLE_CATEGORIES = {"thesis_research", "engineering_school", "events", "job_opportunities"}


class AnalyzeEmailOutput(BaseModel):
    category: EmailCategory = Field(..., description="The category that best fits the email.")
    summary: str = Field(..., description="Short summary: why the sender wrote and any requested action or deadline.")


class WriterOutput(BaseModel):
    email: str = Field(..., description="The reply email text, ending with 'Best regards,'.")


class ProofReaderOutput(BaseModel):
    feedback: str = Field(..., description="Feedback explaining why the email is or is not ready to send.")
    send: bool = Field(..., description="True if the reply is ready to send, false if it needs rewriting.")
