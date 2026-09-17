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
