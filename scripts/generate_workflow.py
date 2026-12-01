"""Regenerate docs/workflow.png and docs/workflow.mmd from the current LangGraph definition.

Note: the PNG is rendered by the free mermaid.ink web service (only node names are sent).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.graph import Workflow

if __name__ == "__main__":
    docs = config.PROJECT_ROOT / "docs"
    docs.mkdir(exist_ok=True)
    graph = Workflow().app.get_graph()
    (docs / "workflow.mmd").write_text(graph.draw_mermaid(), encoding="utf-8")
    (docs / "workflow.png").write_bytes(graph.draw_mermaid_png())
    print("Saved docs/workflow.png and docs/workflow.mmd")
