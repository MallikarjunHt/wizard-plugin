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
