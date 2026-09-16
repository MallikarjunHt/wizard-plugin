"""
Phase 8 — Unified retrieval pipeline.

Merges results from LuceneDb (unified doc + code-graph index, pure Java, no Node/npm/network
dependency), graphify (code graph, fallback if LuceneDb isn't built), and the relational
knowledge graph into a single ranked context block.

Weights (configurable via config):
  graph      : 0.50  — code structure queries (also covers LuceneDb's doc role)
  qmd        : 0.30  — kept for config/back-compat; folded into LuceneDb's combined weight
  relational : 0.20  — typed-edge relationship queries
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import graphify as _graphify
from . import lucenedb as _lucenedb
from . import relational as _relational

_DEFAULT_WEIGHTS = {"graph": 0.50, "qmd": 0.30, "relational": 0.20}
_DEFAULT_BUDGET = 6000


def retrieve(
    task_summary: str,
    working_dir: str | Path,
    config: dict | None = None,
) -> str:
    """
    Run all enabled knowledge sources and return a merged <knowledge_context> string.
    config mirrors the knowledge section of ~/.wizard/config.json.
    """
    cfg = config or {}
    wd = Path(working_dir)
    budget = int(cfg.get("maxContextTokens", _DEFAULT_BUDGET))
    weights = {**_DEFAULT_WEIGHTS, **cfg.get("weights", {})}

    parts: list[tuple[str, str, float]] = []  # (source_name, content, weight)

    # --- Source 0: LuceneDb — pure-Java unified index (docs + graphify's graph.json).
    # No Node/npm, no runtime network call. Preferred over graphify below when built; graphify
    # remains as an automatic fallback if LuceneDb hasn't been built yet (see LuceneDb/README.md).
    lucenedb_cfg = cfg.get("lucenedb", {})
    lucenedb_index = lucenedb_cfg.get("indexDir", "lucenedb-index")
    lucenedb_index_path = wd / lucenedb_index if not Path(lucenedb_index).is_absolute() else Path(lucenedb_index)
    lucenedb_used = False
    if lucenedb_cfg.get("enabled", True) and _lucenedb.available():
        result = _lucenedb.query(task_summary, lucenedb_index_path, limit=10)
        if result:
            parts.append(("lucenedb", result, weights.get("graph", 0.5) + weights.get("qmd", 0.3)))
            lucenedb_used = True

    # --- Source 1: graphify code graph (fallback if LuceneDb unavailable/unbuilt) ---
    graph_cfg = cfg.get("graphPath", "graphify-out/graph.json")
    graph_path = wd / graph_cfg if not Path(graph_cfg).is_absolute() else Path(graph_cfg)
    if not lucenedb_used and _graphify.available(graph_path):
        graph_budget = int(budget * weights["graph"])
        result = _graphify.query(task_summary, graph_path, budget=max(500, graph_budget // 4))
        if result:
            parts.append(("graphify", result, weights["graph"]))

    # --- Source 2: relational knowledge graph ---
    rel_cfg = cfg.get("relational", {})
    if rel_cfg.get("enabled"):
        rel_graph = rel_cfg.get("graphPath", "wizard-knowledge/graph.json")
        rel_path = wd / rel_graph if not Path(rel_graph).is_absolute() else Path(rel_graph)
        if _relational.available(rel_path):
            terms = _extract_terms(task_summary)
            rel_budget = int(budget * weights["relational"])
            edges = _relational.query(terms, rel_path, limit=10)
            formatted = _relational.format_results(edges, budget_chars=rel_budget)
            if formatted:
                parts.append(("knowledge-graph", formatted, weights["relational"]))

    # --- Fallback: grep ---
    if not parts:
        grep_results = _grep_fallback(task_summary, wd, cfg.get("fallbackGlob", "**/*.{md,txt,java,ts,py}"))
        if grep_results:
            parts.append(("grep", grep_results, 1.0))

    if not parts:
        return ""

    # Assemble output
    blocks = []
    for source, content, _ in parts:
        blocks.append(
            f'<knowledge_context source="{source}">\n{content}\n</knowledge_context>'
        )
    return "\n\n".join(blocks)


def _extract_terms(text: str) -> list[str]:
    """Pull meaningful tokens from free text for keyword-based sources."""
    words = re.findall(r"\b[A-Za-z][A-Za-z0-9_]{2,}\b", text)
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "into",
        "how", "what", "when", "where", "which", "should", "would",
        "could", "write", "create", "add", "get", "use",
    }
    seen: set[str] = set()
    result: list[str] = []
    for w in words:
        lw = w.lower()
        if lw not in stop and lw not in seen:
            seen.add(lw)
            result.append(w)
    return result[:10]


def _grep_fallback(task_summary: str, wd: Path, glob_pattern: str) -> str:
    """Last-resort grep over source files when no index is available."""
    import subprocess
    terms = _extract_terms(task_summary)
    if not terms:
        return ""
    pattern = "|".join(re.escape(t) for t in terms[:5])
    exts = re.findall(r"\w+", glob_pattern)
    include_args = []
    for ext in set(exts):
        if len(ext) <= 4 and ext not in {"md", "txt", "java", "ts", "py", "json"}:
            continue
        include_args += ["--include", f"*.{ext}"]
    if not include_args:
        include_args = ["--include", "*.java", "--include", "*.ts", "--include", "*.md"]

    try:
        r = subprocess.run(
            ["grep", "-r", "-l", "-E", pattern, str(wd)] + include_args,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        files = [l.strip() for l in r.stdout.splitlines() if l.strip()][:8]
        return "Relevant files (grep):\n" + "\n".join(files) if files else ""
    except (subprocess.TimeoutExpired, OSError, UnicodeDecodeError):
        return ""
