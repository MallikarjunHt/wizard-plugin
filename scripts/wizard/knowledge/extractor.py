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
