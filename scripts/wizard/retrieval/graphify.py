"""
Phase 2 / Phase 8 — graphify query wrapper.

Calls the graphify CLI and returns structured results for context injection.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

GRAPHIFY_BIN = sys.executable
_BUDGET_DEFAULT = 3000


def query(
    question: str,
    graph_path: str | Path,
    budget: int = _BUDGET_DEFAULT,
) -> str | None:
    """
    Run `graphify query` and return the text output.
    Returns None if the graph file doesn't exist or the command fails.
    """
    gp = Path(graph_path)
    if not gp.exists():
        return None

    try:
        result = subprocess.run(
            [
                GRAPHIFY_BIN, "-m", "graphify", "query",
                question,
                "--graph", str(gp),
                "--budget", str(budget),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        output = result.stdout.strip()
        return output if output else None
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError, UnicodeDecodeError):
        return None


def available(graph_path: str | Path) -> bool:
    return Path(graph_path).exists()


def stats(graph_path: str | Path) -> dict:
    import json
    gp = Path(graph_path)
    if not gp.exists():
        return {"available": False}
    try:
        data = json.loads(gp.read_text(encoding="utf-8"))
        nodes = len(data.get("nodes", []))
        edges = len(data.get("edges", data.get("links", [])))
        size_kb = gp.stat().st_size // 1024
        return {
            "available": True,
            "path": str(gp),
            "nodes": nodes,
            "edges": edges,
            "size_kb": size_kb,
        }
    except Exception:
        return {"available": True, "path": str(gp), "error": "could not parse"}
