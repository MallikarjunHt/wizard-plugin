---
title: "Inside the Wizard Plugin: the knowledge-graph builder (scripts/wizard/knowledge/)"
series: "Inside the Wizard Plugin"
published: false
tags: claudecode, ai, plugin, devtools
---

`scripts/wizard/knowledge/` is the piece of the plugin that turns a repo's own
markdown into a queryable graph. It walks a directory, pulls typed links out
of every markdown file it finds (plain `[label](target)` links, Obsidian
`[[wikilinks]]`, and `> **Type:** [label](target)` blockquotes), and writes
the result to a small `graph.json` file that the retrieval layer (covered in
`scripts/wizard/retrieval/`) later queries and walks. No LLM calls happen in
this folder — it is a fast, deterministic, regex-based extraction step that
runs on a fresh clone or after a git commit via the hooks in
`scripts/git-hooks/`.

## `__init__.py`

This file marks `scripts/wizard/knowledge/` as a Python package so `build.py`,
`extractor.py`, and `graph.py` can be imported with relative imports (`.build`,
`.extractor`, `.graph`) and so `python -m wizard.knowledge.build` resolves.

```python
```

The file is verified empty — zero bytes, no content to show. An empty
`__init__.py` is a completely normal Python convention: it exists only so the
directory is treated as an importable package, not because it needs any code
in it.

## `__main__.py`

This is the entry point invoked when someone runs
`python -m wizard.knowledge.build`. It exists purely so the package is
directly executable; it delegates immediately to `build.py`'s `main()`.

```python
from .build import main
main()
```

Two lines: import the real `main` function from `build.py`, then call it.
There's no argument parsing or logic here — that all lives in `build.py`.
This file's only job is to make `python -m wizard.knowledge.build` work as a
command.

## `build.py`

This is the orchestration layer: it wires the extractor and the graph store
together, exposes `build()` and `update_file()` as functions other code (like
the git hooks) can call directly, and provides the CLI (`main()`) that
`__main__.py` invokes.

```python
"""
Phase 7 — One-shot bootstrap: scan a directory and build wizard-knowledge/graph.json.

Usage:
    python -m wizard.knowledge.build <directory> [--graph <output>]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .extractor import extract_edges_from_dir
from .graph import KnowledgeGraph


def build(directory: Path, graph_path: Path | None = None, verbose: bool = True) -> KnowledgeGraph:
    g = KnowledgeGraph(graph_path)
    g.load()  # merge into existing if present

    edges = extract_edges_from_dir(directory, root=directory)
    added = g.add_edges(edges)
    g.save()

    if verbose:
        stats = g.stats()
        print(f"[wizard-knowledge] Scanned {directory}")
        print(f"  nodes : {stats['nodes']}")
        print(f"  edges : {stats['edges']} (+{added} new)")
        if stats["relations"]:
            for rel, count in sorted(stats["relations"].items(), key=lambda x: -x[1]):
                print(f"    {rel:<20} {count}")
    return g


def update_file(file_path: Path, root: Path, graph_path: Path | None = None) -> int:
    """Re-extract edges for one file and merge into the graph. Called by agent post-write hook."""
    from .extractor import extract_edges
    g = KnowledgeGraph(graph_path)
    g.load()

    rel = str(file_path.relative_to(root)).replace("\\", "/")
    g.prune_source(rel)

    new_edges = extract_edges(file_path, root=root)
    added = g.add_edges(new_edges)
    g.save()
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Wizard relational knowledge graph")
    parser.add_argument("directory", help="Root directory to scan")
    parser.add_argument("--graph", default=None, help="Output graph.json path")
    args = parser.parse_args()

    directory = Path(args.directory).resolve()
    if not directory.is_dir():
        print(f"Error: {directory} is not a directory", file=sys.stderr)
        sys.exit(1)

    graph_path = Path(args.graph) if args.graph else directory / "wizard-knowledge" / "graph.json"
    build(directory, graph_path=graph_path)


if __name__ == "__main__":
    main()
```

`build()` is the full-repo path: scan every markdown file under a directory,
extract all links, merge them into whatever graph already exists on disk, and
save. `update_file()` is the incremental path used after a single file
changes — it deletes that file's old edges first (`prune_source`) so stale
links don't pile up, then re-extracts just that file. `main()` is the CLI
wrapper that validates the directory argument and picks a default output path
of `wizard-knowledge/graph.json` inside the scanned directory.

## `extractor.py`

This is the regex engine that reads a markdown file and turns it into a list
of typed `Edge` objects — the raw links before they're merged into the graph
store.

```python
"""
Phase 7 — Regex link extractor for relational knowledge graph.

Extracts typed edges from markdown files using three zero-LLM patterns:
  1. Standard markdown links:    [Label](path)
  2. Obsidian wikilinks:         [[path|Label]] or [[path]]
  3. Typed-link blockquotes:     > **Type:** [Label](path)

Edge types inferred from sentence context or explicit typed-link prefix.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_TYPED_LINK = re.compile(
    r"^>\s*\*\*(?P<rel>[^*]+)\*\*[:\s]+\[(?P<label>[^\]]*)\]\((?P<target>[^)]+)\)",
    re.MULTILINE,
)
_MD_LINK = re.compile(r"\[(?P<label>[^\]]+)\]\((?P<target>[^)#?\s]+)\)")
_WIKI_LINK = re.compile(r"\[\[(?P<target>[^\]|]+)(?:\|(?P<label>[^\]]+))?\]\]")

# Heuristic sentence-context patterns → edge type
_CONTEXT_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(decided|decision|agreed)\b", re.I), "decided"),
    (re.compile(r"\b(supersedes|replaces|deprecated by)\b", re.I), "supersedes"),
    (re.compile(r"\b(implements|implemented by)\b", re.I), "implements"),
    (re.compile(r"\b(blocked by|blocking)\b", re.I), "blocked-by"),
    (re.compile(r"\b(relates to|related to|see also)\b", re.I), "relates-to"),
    (re.compile(r"\b(references|referenced by|see)\b", re.I), "references"),
]
_DEFAULT_RELATION = "references"


@dataclass
class Edge:
    source: str       # repo-relative source file path
    target: str       # link target (path or URL)
    label: str        # display label
    relation: str     # edge type
    line: int         # source line number


def _infer_relation(context_line: str) -> str:
    for pattern, rel in _CONTEXT_PATTERNS:
        if pattern.search(context_line):
            return rel
    return _DEFAULT_RELATION


def extract_edges(file_path: Path, root: Path | None = None) -> list[Edge]:
    """Extract typed edges from a single markdown file."""
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    src = str(file_path.relative_to(root)) if root else str(file_path)
    src = src.replace("\\", "/")
    lines = text.splitlines()
    edges: list[Edge] = []

    for lineno, line in enumerate(lines, 1):
        # Pattern 1: typed-link blockquotes  > **Relation:** [label](target)
        for m in _TYPED_LINK.finditer(line):
            rel = m.group("rel").strip().lower().replace(" ", "-")
            edges.append(Edge(
                source=src,
                target=m.group("target"),
                label=m.group("label"),
                relation=rel,
                line=lineno,
            ))

        # Pattern 2: standard markdown links — infer relation from context
        for m in _MD_LINK.finditer(line):
            target = m.group("target")
            # Skip external URLs and image assets
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if target.endswith((".png", ".jpg", ".gif", ".svg", ".ico")):
                continue
            edges.append(Edge(
                source=src,
                target=target,
                label=m.group("label"),
                relation=_infer_relation(line),
                line=lineno,
            ))

        # Pattern 3: Obsidian wikilinks
        for m in _WIKI_LINK.finditer(line):
            target = m.group("target").strip()
            label = (m.group("label") or target).strip()
            edges.append(Edge(
                source=src,
                target=target,
                label=label,
                relation=_infer_relation(line),
                line=lineno,
            ))

    return edges


_EXCLUDED_DIR_NAMES = {"node_modules", ".git", "dist", "build", "target", ".venv", "venv", "__pycache__"}


def extract_edges_from_dir(directory: Path, root: Path | None = None) -> list[Edge]:
    """Walk a directory and extract edges from all markdown files, skipping vendored/build dirs."""
    all_edges: list[Edge] = []
    root = root or directory
    for md_file in sorted(directory.rglob("*.md")):
        if _EXCLUDED_DIR_NAMES & set(md_file.relative_to(directory).parts):
            continue
        all_edges.extend(extract_edges(md_file, root=root))
    return all_edges
```

Three regexes do all the work: one for plain `[label](target)` links, one for
Obsidian-style `[[wikilinks]]`, and one for blockquotes that explicitly state
their relationship type (`> **Decided:** [ADR-3](...)`). When a link doesn't
declare its own type, `_infer_relation` guesses one by scanning the
surrounding line for words like "supersedes" or "blocked by" and falls back to
a generic `references` relation. `extract_edges_from_dir` is the batch
version — it walks every `.md` file under a directory, skipping common
vendored/build folders like `node_modules` and `.git`, and returns one flat
list of edges for the whole tree.

## `graph.py`

This is the storage and query layer — a small class that reads and writes the
`graph.json` file and answers the two questions the retrieval layer needs
asked of it: "what's connected to this node?" and "what edges match these
search terms?"

```python
"""
Phase 7 — Lightweight JSON knowledge graph store.

Stores nodes (markdown files) and typed edges (extracted links) in
wizard-knowledge/graph.json. Designed to be fast, small, and readable.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .extractor import Edge

_DEFAULT_PATH = Path("wizard-knowledge/graph.json")


class KnowledgeGraph:
    def __init__(self, graph_path: Path | None = None) -> None:
        self.path = Path(graph_path) if graph_path else _DEFAULT_PATH
        self.nodes: dict[str, dict] = {}   # id -> {label, source_file, type}
        self.edges: list[dict] = []         # [{source, target, relation, label, line}]

    # ------------------------------------------------------------------
    # Load / save
    # ------------------------------------------------------------------

    def load(self) -> bool:
        if not self.path.exists():
            return False
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.nodes = {n["id"]: n for n in data.get("nodes", [])}
            self.edges = data.get("edges", [])
            return True
        except (json.JSONDecodeError, OSError):
            return False

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "nodes": list(self.nodes.values()),
            "edges": self.edges,
        }
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------

    def add_file_node(self, file_path: str) -> str:
        nid = _path_to_id(file_path)
        if nid not in self.nodes:
            self.nodes[nid] = {
                "id": nid,
                "label": Path(file_path).stem,
                "source_file": file_path,
                "type": "document",
            }
        return nid

    def add_edges(self, new_edges: list[Edge]) -> int:
        added = 0
        existing = {
            (e["source"], e["target"], e["relation"])
            for e in self.edges
        }
        for edge in new_edges:
            self.add_file_node(edge.source)
            key = (edge.source, edge.target, edge.relation)
            if key not in existing:
                self.edges.append({
                    "source": edge.source,
                    "target": edge.target,
                    "relation": edge.relation,
                    "label": edge.label,
                    "line": edge.line,
                })
                existing.add(key)
                added += 1
        return added

    def prune_source(self, source_file: str) -> int:
        before = len(self.edges)
        self.edges = [e for e in self.edges if e["source"] != source_file]
        node_id = _path_to_id(source_file)
        self.nodes.pop(node_id, None)
        return before - len(self.edges)

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def query(self, terms: list[str], limit: int = 10) -> list[dict]:
        """Return edges whose source, target, label, or relation match any term."""
        terms_lower = [t.lower() for t in terms]
        scored: list[tuple[int, dict]] = []
        for edge in self.edges:
            haystack = " ".join([
                edge.get("source", ""),
                edge.get("target", ""),
                edge.get("label", ""),
                edge.get("relation", ""),
            ]).lower()
            score = sum(1 for t in terms_lower if t in haystack)
            if score > 0:
                scored.append((score, edge))
        scored.sort(key=lambda x: -x[0])
        return [e for _, e in scored[:limit]]

    def neighbors(self, node_id: str, depth: int = 2) -> list[dict]:
        """BFS from node_id, return edges within depth hops."""
        visited: set[str] = {node_id}
        frontier = {node_id}
        result: list[dict] = []
        for _ in range(depth):
            next_frontier: set[str] = set()
            for edge in self.edges:
                src_id = _path_to_id(edge["source"])
                tgt_id = _path_to_id(edge["target"])
                if src_id in frontier and tgt_id not in visited:
                    result.append(edge)
                    next_frontier.add(tgt_id)
                    visited.add(tgt_id)
            frontier = next_frontier
            if not frontier:
                break
        return result

    def stats(self) -> dict:
        relations: dict[str, int] = {}
        for e in self.edges:
            rel = e.get("relation", "unknown")
            relations[rel] = relations.get(rel, 0) + 1
        return {
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "relations": relations,
        }


def _path_to_id(path: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", path.lower().replace("\\", "/")).strip("_")
```

`load()`/`save()` handle reading and writing the JSON file, tolerating a
missing or corrupt file by starting fresh. `add_edges()` deduplicates by
`(source, target, relation)` so re-scanning the same content never creates
duplicate edges, while `prune_source()` clears out a file's old edges before
it's re-scanned — this is what keeps `update_file()` in `build.py` from
accumulating stale links after a file is edited. `query()` does simple
term-matching search across edges, and `neighbors()` does a breadth-first
walk outward from a node — together these are the two lookup operations the
retrieval backends in `scripts/wizard/retrieval/` build on top of.

---

Back to the [series overview](../../../index.md) or the parent
[`scripts/` folder post](../../_index.md).
