---
title: "Inside the Wizard Plugin: the wizard CLI package"
series: "Inside the Wizard Plugin"
published: false
tags: claudecode, ai, plugin, devtools
---

`scripts/wizard/wizard/` is the installable `wizard` CLI package itself — the
thin command-line front end (`python -m wizard ...`) that a user or the `wiz`
skill invokes to check knowledge status, search, index, or rebuild the
knowledge graph. It's distinct from the `knowledge/` package (which builds
the graph) and the `retrieval/` package (which queries it): this package
just parses arguments, loads `~/.wizard/config.json`, and dispatches into
those other two packages.

## `__init__.py`

This file marks `wizard` as a regular Python package so `import wizard` and
`python -m wizard` work. It is completely empty — no re-exports, no
package-level docstring, nothing.

```python
```

There is nothing to explain beyond what's stated above: the file exists,
contains zero bytes, and its only job is to make the directory importable as
a package.

## `__main__.py`

This is the entry point Python runs when you invoke `python -m wizard`. It
does exactly one thing: import `main` from `cli.py` and call it immediately.

```python
from .cli import main
main()
```

This is the standard Python idiom for making a package runnable with `-m`.
It deliberately contains no logic of its own — all argument parsing and
dispatch lives in `cli.py`, so `__main__.py` stays a one-line trampoline that
never needs to change when the CLI grows new subcommands.

## `cli.py`

This is the actual CLI: it defines the `argparse` parser for `status`,
`search`, `index`, `links`, and `rebuild` subcommands, loads the user's
wizard config, and dispatches to a handler function for whichever subcommand
was invoked. Each handler pulls in the `knowledge/` and `retrieval/`
packages to do the real work.

```python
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
```

`cli.py` is the CLI's brain. `cmd_status` prints a health report across all
three knowledge backends (graphify code graph, LuceneDb unified index, and
the optional relational graph), telling the user exactly what command to run
if any piece is missing. `cmd_search` and `cmd_index` are thin wrappers that
forward to the `retrieval` and `knowledge` packages respectively, while
`cmd_rebuild` shells out to `graphify` as a subprocess. `main()` ties it all
together: it refuses to run at all if `~/.wizard/config.json` hasn't been
set up yet, then builds the `argparse` subcommand tree and dispatches to
whichever `cmd_*` function matches what the user typed.

## `config.py`

This module reads and writes the user-level wizard configuration file at
`~/.wizard/config.json`, and supplies sensible defaults for anything the
knowledge pipeline needs that the user hasn't configured explicitly. Both
`cli.py` and the wider knowledge/retrieval packages rely on it to know which
working directory to operate on and which knowledge sources are enabled.

```python
"""
Wizard config reader/writer for ~/.wizard/config.json
"""
from __future__ import annotations

import json
from pathlib import Path

CONFIG_PATH = Path.home() / ".wizard" / "config.json"


def load() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


def get_working_dir(config: dict) -> Path:
    wd = config.get("workingDirectory", ".")
    return Path(wd).expanduser().resolve()


def get_knowledge_cfg(config: dict) -> dict:
    return config.get("knowledge", {})


def merge_knowledge_defaults(cfg: dict) -> dict:
    defaults = {
        "graphPath": "graphify-out/graph.json",
        "autoQuery": True,
        "fallbackGlob": "**/*.{md,txt,java,ts,py}",
        "maxContextTokens": 6000,
        "weights": {"graph": 0.5, "qmd": 0.3, "relational": 0.2},
        "lucenedb": {"enabled": True, "indexDir": "lucenedb-index"},
        "relational": {"enabled": False, "graphPath": "wizard-knowledge/graph.json", "autoExtractLinks": True},
    }
    return {**defaults, **cfg}
```

`load()` and `save()` are simple JSON read/write helpers that fail safe —
`load()` returns an empty dict instead of crashing if the file is missing or
corrupt. `get_working_dir()` resolves the directory the whole knowledge
pipeline operates on, defaulting to the current directory if unset.
`merge_knowledge_defaults()` layers the user's saved knowledge settings on
top of a hard-coded defaults dict, so every other module can assume all
expected keys (weights, index paths, feature flags) are always present.

---

Back to [the main post](../../../index.md) or the parent folder post,
[`scripts/`](../../_index.md).
