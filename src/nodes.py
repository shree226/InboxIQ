"""Workflow steps. Each node takes the graph state and returns the fields it updates."""
from langgraph.graph import END

from .agents import Agents
from .state import GraphState

MAX_BODY_CHARS = 8000  # keep very long emails within the model's limits
MAX_TRIALS = 3


def _body(state):
    return state["email"]["body"][:MAX_BODY_CHARS]


class Nodes:
    def __init__(self):
        self.agents = Agents()

    # ----- steps -----

    def analyze_email(self, state: GraphState) -> GraphState:
        email = state["email"]
        result = self.agents.analyze_email.invoke({
            "sender": email["sender"], "subject": email["subject"], "email": _body(state),
        })
        return {"category": result.category.value, "summary": result.summary}

    def write_draft(self, state: GraphState) -> GraphState:
        profile = state["profile"]
        info = (
            f"# STUDENT NAME: {profile.get('name') or 'the student'}\n\n"
            f"# ABOUT ME:\n{profile.get('about_me') or '(no details provided)'}\n\n"
            f"# EMAIL CATEGORY: {state.get('category', 'other')}\n\n"
            f"# FROM: {state['email']['sender']}\n"
            f"# SUBJECT: {state['email']['subject']}\n\n"
            f"# EMAIL CONTENT:\n{_body(state)}"
        )
        history = list(state.get("history", []))
        result = self.agents.email_writer.invoke({"email_information": info, "history": history})
        trials = state.get("trials", 0) + 1
        history.append(f"Draft {trials}:\n{result.email}")
        return {"draft": result.email.strip(), "trials": trials, "history": history}

    def proofread_draft(self, state: GraphState) -> GraphState:
        review = self.agents.email_proofreader.invoke({
            "initial_email": _body(state), "generated_email": state["draft"],
        })
        history = list(state.get("history", [])) + [f"Proofreader feedback:\n{review.feedback}"]
        return {"approved": review.send, "feedback": review.feedback, "history": history}

    def add_signature(self, state: GraphState) -> GraphState:
        profile = state["profile"]
        signature = (profile.get("signature") or profile.get("name") or "").strip()
        draft = state["draft"].rstrip()
        if signature:
            draft = f"{draft}\n{signature}"
        return {"draft": draft}

    # ----- routing -----

    @staticmethod
    def route_start(state: GraphState) -> str:
        if not state.get("category"):
            return "analyze"
        return "draft" if state.get("mode") == "draft" else "done"

    @staticmethod
    def route_after_analysis(state: GraphState) -> str:
        return "draft" if state.get("mode") == "draft" else "done"

    @staticmethod
    def route_after_review(state: GraphState) -> str:
        if state.get("approved") or state.get("trials", 0) >= MAX_TRIALS:
            return "finalize"
        return "rewrite"


__all__ = ["Nodes", "END"]
