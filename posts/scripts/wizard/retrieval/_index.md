---
title: "Wizard Plugin Internals: The Retrieval Backends Behind the Knowledge Graph"
series: "Inside the Wizard Plugin"
published: false
tags: claudecode, ai, plugin, devtools
---

`scripts/wizard/retrieval/` is where the wizard-plugin's knowledge graph actually gets *queried*. Building the graph (covered in the `scripts/wizard/knowledge/` post) is only half the story — this folder holds the backends that turn a task summary into a ranked `<knowledge_context>` block: a wrapper around the `graphify` code-graph CLI, a wrapper around the pure-Java `LuceneDb` unified index, a thin query layer over the relational `graph.json`, an optional cross-encoder reranker stub, and the `unified.py` orchestrator that merges all of them (with a `grep` fallback) into the single context string injected into specialist agent prompts.

## `__init__.py`

Marks `retrieval/` as a Python package so `scripts/wizard/retrieval` can be imported (e.g. `from . import graphify as _graphify` inside `unified.py`). It's completely empty — no re-exports, no package-level logic.

```python
```

There's nothing to explain beyond that: an empty `__init__.py` is a standard Python convention to make a directory importable as a package, and this one carries zero additional behavior.

## `graphify.py`

This is the wrapper around the external `graphify` CLI — the code-structure graph built in earlier phases (the module docstring calls it "Phase 2 / Phase 8"). `unified.py` calls its `query()` function as a fallback source when the newer LuceneDb index hasn't been built yet.

```python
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
```

`query()` shells out to `graphify` (run as a Python module via `sys.executable -m graphify`) and hands back whatever text it prints, or `None` if the graph file is missing, the process times out, or output decoding fails — every failure mode is swallowed so a broken graph never crashes the caller. `available()` is a simple existence check used by `unified.py` to decide whether to bother, and `stats()` peeks inside the graph JSON to report node/edge counts and file size for diagnostics, again failing soft into an `{"error": ...}` dict rather than raising.

## `lucenedb.py`

This wraps the `LuceneDb` CLI — a separate, pure-Java project (no Node/npm, no runtime network calls) that indexes both documentation and `graphify`'s `graph.json` into one Lucene index. Per its own docstring, it's meant to replace *both* `graphify.py`'s subprocess call and an older Node-based `qmd.py` call with a single JVM invocation, and `unified.py` treats it as the preferred source, falling back to `graphify` only if this jar hasn't been built yet.

```python
"""
Phase 9 — LuceneDb query wrapper.

Calls the LuceneDb CLI (pure Java, no Node/npm, no runtime network calls) and returns its
<knowledge_context> output directly. Replaces both graphify.py's subprocess call and qmd.py's
Node-CLI call with a single JVM invocation over a unified Lucene index (docs + graphify's
graph.json, ingested together).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

_JAVA_HOME_CANDIDATES = [
    Path("C:/Program Files/Java/jdk-21.0.5.11"),
    Path("C:/Program Files/Java/jdk-21"),
]
_LUCENEDB_JAR = Path("C:/projects/LuceneDb/target/lucenedb.jar")
_BUDGET_DEFAULT = 3000


def _java_bin() -> str:
    for candidate in _JAVA_HOME_CANDIDATES:
        java_exe = candidate / "bin" / "java.exe"
        if java_exe.exists():
            return str(java_exe)
    return "java"


def available(jar_path: Path | None = None) -> bool:
    return (jar_path or _LUCENEDB_JAR).exists()


def query(
    question: str,
    index_dir: str | Path,
    limit: int = 10,
    jar_path: Path | None = None,
) -> str | None:
    """
    Run `lucenedb search` and return its <knowledge_context source="lucenedb"> output.
    Returns None if the jar/index is missing or the command fails — callers fall back to
    graphify/qmd/grep automatically, same contract as the other retrieval sources.
    """
    jar = jar_path or _LUCENEDB_JAR
    if not jar.exists():
        return None
    idx = Path(index_dir)
    if not idx.exists():
        return None

    try:
        result = subprocess.run(
            [
                _java_bin(), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
                "-jar", str(jar),
                "search", question,
                "--index-dir", str(idx),
                "--limit", str(limit),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        output = result.stdout.strip()
        return output if output else None
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError, UnicodeDecodeError):
        return None


def index(
    source_dir: str | Path,
    source_label: str,
    index_dir: str | Path,
    graph_json: str | Path | None = None,
    jar_path: Path | None = None,
) -> tuple[bool, str]:
    """Runs `lucenedb index` to (re)build the index for one source. Returns (success, output)."""
    jar = jar_path or _LUCENEDB_JAR
    if not jar.exists():
        return False, f"lucenedb.jar not found at {jar} — run `mvn package` in LuceneDb/"

    args = [
        _java_bin(), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
        "-jar", str(jar),
        "index", str(source_dir),
        "--source", source_label,
        "--index-dir", str(index_dir),
    ]
    if graph_json:
        args += ["--graph", str(graph_json)]

    try:
        result = subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        )
        output = (result.stdout or "") + (result.stderr or "")
        return result.returncode == 0, output.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError, UnicodeDecodeError) as e:
        return False, str(e)


def stats(index_dir: str | Path, jar_path: Path | None = None) -> dict:
    jar = jar_path or _LUCENEDB_JAR
    idx = Path(index_dir)
    if not jar.exists() or not idx.exists():
        return {"available": False}
    try:
        result = subprocess.run(
            [_java_bin(), "-Dstdout.encoding=UTF-8", "-jar", str(jar), "doctor", "--index-dir", str(idx)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        return {"available": True, "path": str(idx), "report": result.stdout.strip()}
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError, UnicodeDecodeError):
        return {"available": True, "path": str(idx), "error": "doctor command failed"}
```

`_java_bin()` hunts for a known JDK 21 install before falling back to whatever `java` resolves to on `PATH`, so the wrapper works whether or not `JAVA_HOME` is set. `query()` runs `lucenedb search` against a prebuilt index and hands back its output string, `index()` (re)builds that index by shelling out to `lucenedb index`, and `stats()` runs a `doctor` subcommand for diagnostics — all three follow the same fail-soft pattern as `graphify.py`, returning `None`/`False`/an error dict instead of raising so a missing jar or a slow JVM start never breaks the calling pipeline.

## `relational.py`

This is the query layer over the *relational* knowledge graph — the typed-edge `graph.json` built by `scripts/wizard/knowledge/`. It's a separate, complementary signal to graphify/LuceneDb's code-structure search: instead of full-text or graph-of-code queries, it looks up entities by keyword and returns typed relationship edges.

```python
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
```

The `try`/`except` import block is the notable detail here: it handles `KnowledgeGraph` being importable either as a relative sibling package (`..knowledge.graph`, when `retrieval` is nested under `wizard`) or as a top-level absolute import (when `retrieval` itself is the top-level package on `sys.path`), so the module works under both invocation styles documented elsewhere in the plugin. `query()` delegates the actual lookup to `KnowledgeGraph` (defined in the `knowledge/` folder), `format_results()` turns the returned edges into `[relation] source → target (label)` lines truncated to a character budget, and `stats()` reports whether the graph loaded plus its size, mirroring the `stats()` shape used by the other two wrappers.

## `reranker.py`

An optional cross-encoder reranker, explicitly disabled by default and only wired into `unified.py` when a config flag (`knowledge.reranker.enabled`) turns it on. The module's own docstring calls it "a stub" — it exists so a future pass can slot in smarter result ordering without changing the rest of the retrieval pipeline.

```python
"""
Phase 8 — Optional cross-encoder reranker.

Supports ZeroEntropy zerank-2 (API) or a local reranker via sentence-transformers.
Disabled by default; enabled via config: knowledge.reranker.enabled = true.

This is a stub — wired into unified.py when enabled.
"""
from __future__ import annotations

import os


def rerank(
    query: str,
    documents: list[dict],
    model: str = "zerank-2",
    top_n: int = 10,
) -> list[dict]:
    """
    Rerank a list of {text, source, score} dicts using a cross-encoder.
    Returns the top_n results in new order.
    Falls back to original order if the reranker is unavailable.
    """
    api_key = os.environ.get("ZEROENTROPY_API_KEY")
    if api_key:
        return _zerank(query, documents, model, top_n, api_key)
    return _local_rerank(query, documents, top_n)


def _zerank(
    query: str,
    documents: list[dict],
    model: str,
    top_n: int,
    api_key: str,
) -> list[dict]:
    try:
        import urllib.request, json as _json
        payload = _json.dumps({
            "model": model,
            "query": query,
            "documents": [d.get("text", d.get("snippet", "")) for d in documents],
            "top_n": top_n,
        }).encode()
        req = urllib.request.Request(
            "https://api.zeroentropy.dev/v1/rerank",
            data=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = _json.loads(resp.read())
        ranked = sorted(data.get("results", []), key=lambda x: -x.get("relevance_score", 0))
        return [documents[r["index"]] for r in ranked[:top_n] if r["index"] < len(documents)]
    except Exception:
        return documents[:top_n]


def _local_rerank(query: str, documents: list[dict], top_n: int) -> list[dict]:
    """Local reranker using sentence-transformers cross-encoder (if installed)."""
    try:
        from sentence_transformers import CrossEncoder
        model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
        texts = [d.get("text", d.get("snippet", "")) for d in documents]
        pairs = [(query, t) for t in texts]
        scores = model.predict(pairs)
        ranked = sorted(zip(scores, documents), key=lambda x: -x[0])
        return [d for _, d in ranked[:top_n]]
    except ImportError:
        return documents[:top_n]
```

`rerank()` picks a strategy based on environment: if `ZEROENTROPY_API_KEY` is set it calls the hosted ZeroEntropy `zerank-2` API (`_zerank`), otherwise it tries a local `sentence-transformers` cross-encoder (`_local_rerank`). Both paths degrade gracefully — a failed API call or a missing `sentence_transformers` install just returns the first `top_n` documents in their original order — so turning this feature on can never break retrieval, only skip the reordering it would have added.

## `unified.py`

This is the orchestrator that ties the whole folder together. `wizard`'s CLI calls `retrieve()` with a task summary and working directory, and this module runs each backend in priority order — LuceneDb first, `graphify` as a fallback, the relational graph as a supplementary source, and a raw `grep` as the last resort if nothing else returned anything — then wraps every non-empty result in an `<knowledge_context source="...">` block and joins them into one string that gets injected into the specialist agent's prompt.

```python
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
```

`retrieve()` is the single entry point: it tries LuceneDb first (weighted as the combined `graph` + `qmd` share since it now covers both roles), falls back to `graphify` only if LuceneDb wasn't used, always layers in the relational graph if enabled, and — if literally nothing produced a result — shells out to `grep` for a bare list of files matching extracted keywords. `_extract_terms()` is a small regex-based keyword extractor shared by the relational query and the grep fallback, filtering out a hardcoded stopword list so common English/instruction words don't pollute the search terms. Every source's output gets wrapped in its own `<knowledge_context source="...">` tag before being joined, which is the same tag format each individual wrapper's docstring already promises, so downstream prompt assembly can tell which backend produced which chunk.

## Related posts

- [Back to the series overview](../../../index.md)
- [Back to `scripts/` (nearest parent folder post)](../../_index.md)
