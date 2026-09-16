"""
Phase 7 — Relational knowledge graph query wrapper.

Queries wizard-knowledge/graph.json for entity links relevant to a task.
"""
from __future__ import annotations

import re
from pathlib import Path

try:
    # When imported as part of the ``wizard`` package (e.g. ``wizard.retrieval``).
    from ..knowledge.graph import KnowledgeGraph
except (ImportError, ValueError):
    # When ``retrieval`` is imported as a top-level package (the documented
    # invocation), ``retrieval`` and ``knowledge`` are siblings on sys.path,
    # so a relative hop above ``retrieval`` fails. Fall back to the absolute
    # import, which resolves as long as the project root is on sys.path.
    from knowledge.graph import KnowledgeGraph


def available(graph_path: str | Path) -> bool:
    return Path(graph_path).exists()


def query(
    terms: list[str],
    graph_path: str | Path,
    limit: int = 10,
) -> list[dict]:
    """Return edges from the relational graph matching any of the given terms."""
    g = KnowledgeGraph(graph_path)
    if not g.load():
        return []
    return g.query(terms, limit=limit)


def format_results(edges: list[dict], budget_chars: int = 1500) -> str:
    """Format relational graph results into a context string."""
    if not edges:
        return ""
    parts = []
    total = 0
    for edge in edges:
        line = (
            f"[{edge.get('relation','references')}] "
            f"{edge.get('source','')} → {edge.get('target','')} "
            f"({edge.get('label','')})"
        )
        if total + len(line) > budget_chars:
            break
        parts.append(line)
        total += len(line)
    return "\n".join(parts)


def stats(graph_path: str | Path) -> dict:
    g = KnowledgeGraph(graph_path)
    if not g.load():
        return {"available": False}
    s = g.stats()
    s["available"] = True
    s["path"] = str(graph_path)
    return s
