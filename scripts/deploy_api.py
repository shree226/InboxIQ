"""Optional REST API (FastAPI + LangServe) on port 8000.

- POST /workflow/invoke  runs the LangGraph workflow on one email (input: email, profile, mode)
- GET  /search?user=...&q=...  searches a user's stored emails

For local use only: it has no authentication.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn
from fastapi import FastAPI, Query
from langserve import add_routes

from src import db
from src.graph import Workflow

app = FastAPI(title="InboxIQ API", version="2.0", description="LangGraph backend for InboxIQ")


@app.get("/search")
def search(user: str = Query(...), q: str = Query(..., min_length=1), limit: int = Query(20, ge=1, le=100)):
    records = db.list_emails(user.lower(), datetime(1970, 1, 1), datetime(9999, 1, 1), q)[:limit]
    return {"query": q, "results": [
        {"gmail_id": r.gmail_id, "sender": r.sender, "subject": r.subject, "category": r.category,
         "summary": r.summary, "status": r.status, "received_at": r.received_at.isoformat()}
        for r in records
    ]}


add_routes(app, Workflow().app, path="/workflow")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
