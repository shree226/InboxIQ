"""LangGraph workflow that processes ONE email.

summarize mode: analyze (category + summary) -> end
draft mode:     [analyze if needed] -> write -> proofread -> (rewrite up to 3x) -> add signature -> end

Nothing is sent or saved to Gmail here: the dashboard shows the draft for human approval.
"""
from langgraph.graph import END, START, StateGraph

from .nodes import Nodes
from .state import GraphState


class Workflow:
    def __init__(self):
        nodes = Nodes()
        graph = StateGraph(GraphState)

        graph.add_node("analyze_email", nodes.analyze_email)
        graph.add_node("write_draft", nodes.write_draft)
        graph.add_node("proofread_draft", nodes.proofread_draft)
        graph.add_node("add_signature", nodes.add_signature)

        graph.add_conditional_edges(START, nodes.route_start, {
            "analyze": "analyze_email", "draft": "write_draft", "done": END,
        })
        graph.add_conditional_edges("analyze_email", nodes.route_after_analysis, {
            "draft": "write_draft", "done": END,
        })
        graph.add_edge("write_draft", "proofread_draft")
        graph.add_conditional_edges("proofread_draft", nodes.route_after_review, {
            "rewrite": "write_draft", "finalize": "add_signature",
        })
        graph.add_edge("add_signature", END)

        self.app = graph.compile()

    def summarize(self, email, profile):
        return self.app.invoke({"email": email, "profile": profile, "mode": "summarize"})

    def draft(self, email, profile, category="", summary=""):
        return self.app.invoke({
            "email": email, "profile": profile, "mode": "draft", "category": category, "summary": summary,
        })
