"""
Wizard CLI — /wiz knowledge commands and standalone utility.

Usage:
  python -m wizard knowledge status
  python -m wizard knowledge search "<query>"
  python -m wizard knowledge index <path>
  python -m wizard knowledge index --rebuild
  python -m wizard knowledge links
  python -m wizard knowledge rebuild
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import load as load_config, get_working_dir, get_knowledge_cfg, merge_knowledge_defaults
from ..retrieval import graphify as _graphify
from ..retrieval import lucenedb as _lucenedb
from ..retrieval import relational as _relational
from ..retrieval.unified import retrieve


def cmd_status(args, config: dict) -> None:
    wd = get_working_dir(config)
    kc = merge_knowledge_defaults(get_knowledge_cfg(config))

    print("Wizard Knowledge Status")
    print("=" * 40)

    # graphify
    graph_path = wd / kc["graphPath"]
    gs = _graphify.stats(graph_path)
    if gs.get("available"):
        print(f"\n[code graph — graphify]")
        print(f"  path   : {gs['path']}")
        print(f"  nodes  : {gs.get('nodes', '?')}")
        print(f"  edges  : {gs.get('edges', '?')}")
        print(f"  size   : {gs.get('size_kb', '?')} KB")
    else:
        print(f"\n[code graph — graphify]  NOT AVAILABLE")
        print(f"  Run: /graphify {wd}")

    # lucenedb
    lucenedb_cfg = kc.get("lucenedb", {})
    lucenedb_index = wd / lucenedb_cfg.get("indexDir", "lucenedb-index")
    print(f"\n[unified index — lucenedb]  enabled={lucenedb_cfg.get('enabled', True)}")
    if _lucenedb.available():
        ls = _lucenedb.stats(lucenedb_index)
        if ls.get("available"):
            print(f"  index  : {lucenedb_index}")
            print(f"  {ls.get('report', '').replace(chr(10), chr(10) + '  ')}")
        else:
            print(f"  jar OK, no index yet at {lucenedb_index}")
            print(f"  Run: java -jar LuceneDb/target/lucenedb.jar index {wd} --source <label> --index-dir {lucenedb_index}")
    else:
        print(f"  NOT BUILT — run: cd LuceneDb && mvn package (see LuceneDb/README.md)")

    # relational
    rel_cfg = kc.get("relational", {})
    rel_path = wd / rel_cfg.get("graphPath", "wizard-knowledge/graph.json")
    print(f"\n[relational graph]  enabled={rel_cfg.get('enabled', False)}")
    rs = _relational.stats(rel_path)
    if rs.get("available"):
        print(f"  path   : {rs['path']}")
        print(f"  nodes  : {rs.get('nodes', '?')}")
        print(f"  edges  : {rs.get('edges', '?')}")
        if rs.get("relations"):
            for rel, count in sorted(rs["relations"].items(), key=lambda x: -x[1]):
                print(f"    {rel:<22} {count}")
    else:
        print(f"  No graph at {rel_path}")
        print(f"  Run: python -m wizard.knowledge.build {wd}")


def cmd_search(args, config: dict) -> None:
    wd = get_working_dir(config)
    kc = merge_knowledge_defaults(get_knowledge_cfg(config))
    query = " ".join(args.query)
    print(f"Searching: {query!r}\n")
    context = retrieve(query, wd, kc)
    if context:
        print(context)
    else:
        print("No results found.")


def cmd_index(args, config: dict) -> None:
    wd = get_working_dir(config)
    kc = merge_knowledge_defaults(get_knowledge_cfg(config))
    lucenedb_cfg = kc.get("lucenedb", {})
    index_dir = wd / lucenedb_cfg.get("indexDir", "lucenedb-index")

    if not _lucenedb.available():
        print("LuceneDb not built. Run: cd LuceneDb && mvn package (see LuceneDb/README.md)", file=sys.stderr)
        sys.exit(1)

    if not args.path:
        print("Provide a path to index", file=sys.stderr)
        sys.exit(1)

    path = Path(args.path).resolve()
    source_label = args.source or path.name
    graph_json = wd / kc.get("graphPath", "graphify-out/graph.json")
    graph_arg = graph_json if graph_json.exists() else None

    print(f"Indexing {path} → {index_dir} (source={source_label}) ...")
    ok, msg = _lucenedb.index(path, source_label, index_dir, graph_json=graph_arg)
    print(msg)
    sys.exit(0 if ok else 1)


def cmd_links(args, config: dict) -> None:
    wd = get_working_dir(config)
    kc = merge_knowledge_defaults(get_knowledge_cfg(config))
    rel_cfg = kc.get("relational", {})
    rel_path = wd / rel_cfg.get("graphPath", "wizard-knowledge/graph.json")
    rs = _relational.stats(rel_path)
    if not rs.get("available"):
        print(f"No relational graph at {rel_path}")
        print(f"Run: python -m wizard.knowledge.build {wd}")
        return
    print(f"Relational Knowledge Graph — {rel_path}")
    print(f"  nodes : {rs.get('nodes', '?')}")
    print(f"  edges : {rs.get('edges', '?')}")
    if rs.get("relations"):
        print("  edge types:")
        for rel, count in sorted(rs["relations"].items(), key=lambda x: -x[1]):
            print(f"    {rel:<22} {count}")


def cmd_rebuild(args, config: dict) -> None:
    wd = get_working_dir(config)
    print(f"Rebuilding graphify knowledge graph for {wd} ...")
    import subprocess
    result = subprocess.run(
        [sys.executable, "-m", "graphify", "update", str(wd)],
        text=True,
    )
    sys.exit(result.returncode)


def main() -> None:
    config = load_config()
    if not config:
        print("Wizard is not configured. Run /wiz setup first.", file=sys.stderr)
        sys.exit(1)

    parser = argparse.ArgumentParser(prog="wizard", description="Wizard knowledge CLI")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="Show all knowledge source status")

    p_search = sub.add_parser("search", help="Search all knowledge sources")
    p_search.add_argument("query", nargs="+")

    p_index = sub.add_parser("index", help="Index a path into LuceneDb")
    p_index.add_argument("path", nargs="?")
    p_index.add_argument("--source", help="Source label for this path (default: directory name)")

    sub.add_parser("links", help="Show relational graph stats")
    sub.add_parser("rebuild", help="Rebuild graphify code graph")

    args = parser.parse_args()
    dispatch = {
        "status": cmd_status,
        "search": cmd_search,
        "index": cmd_index,
        "links": cmd_links,
        "rebuild": cmd_rebuild,
    }
    fn = dispatch.get(args.command)
    if fn:
        fn(args, config)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
