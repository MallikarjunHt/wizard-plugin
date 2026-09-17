---
title: "Inside the Wizard Plugin: A Tour of the Repo"
series: "Inside the Wizard Plugin"
published: false
tags: claudecode, ai, plugin, devtools
---

## What is the Wizard plugin?

Wizard is a Claude Code plugin that turns a single agent into a small
engineering team. At the center sits an orchestrator agent
(`agents/wizard.md`) that never writes code itself — it reads a task,
decides what kind of work it is, and routes it through a
spec → plan → code → review pipeline to one of 13 specialist agents (Java
dev, React dev, DBA, security, QA, and so on).

To make those routing decisions and the specialists' work grounded in the
actual codebase rather than guesses, the plugin builds and queries a
knowledge graph of the repo it's working in. A set of Python packages under
`scripts/wizard/` extract that knowledge, store it, and retrieve it back
(via a mix of relational, graph, and reranking lookups) when an agent needs
context. Git hooks under `scripts/git-hooks/` keep that knowledge graph from
going stale by refreshing it automatically after commits and checkouts. And
tying it all together is a `wiz` skill (`skills/wiz/SKILL.md`) that defines
the actual spec-driven workflow the orchestrator follows.

In short: an orchestrator, 13 specialists, a knowledge/retrieval pipeline
that keeps them grounded, git hooks that keep that pipeline fresh, and a
skill that scripts the whole pipeline together.

## The folder tree

```
.claude-plugin/plugin.json
.gitignore
ARTICLE.md
README.md
agents/wizard.md
agents/wizard-angular-dev.md
agents/wizard-architect.md
agents/wizard-ba.md
agents/wizard-dba.md
agents/wizard-devops.md
agents/wizard-java-dev.md
agents/wizard-python-dev.md
agents/wizard-qa.md
agents/wizard-react-dev.md
agents/wizard-security.md
agents/wizard-senior-dev.md
agents/wizard-setup.md
agents/wizard-ui-dev.md
scripts/git-hooks/post-checkout
scripts/git-hooks/post-commit
scripts/git-hooks/wiz-refresh-knowledge.sh
scripts/install.sh
scripts/install-hooks.sh
scripts/uninstall.sh
scripts/wizard/config/default.json
scripts/wizard/knowledge/__init__.py
scripts/wizard/knowledge/__main__.py
scripts/wizard/knowledge/build.py
scripts/wizard/knowledge/extractor.py
scripts/wizard/knowledge/graph.py
scripts/wizard/retrieval/__init__.py
scripts/wizard/retrieval/graphify.py
scripts/wizard/retrieval/lucenedb.py
scripts/wizard/retrieval/relational.py
scripts/wizard/retrieval/reranker.py
scripts/wizard/retrieval/unified.py
scripts/wizard/wizard/__init__.py
scripts/wizard/wizard/__main__.py
scripts/wizard/wizard/cli.py
scripts/wizard/wizard/config.py
scripts/wizard-retrieve.sh
skills/wiz/SKILL.md
```

## The repo root

Two files live at the repo root without belonging to any folder post:
`README.md` and `ARTICLE.md` (linked under Further Reading below), and a
`.gitignore`. The `.gitignore` is short and unremarkable by design — it
excludes `__pycache__/` and `*.pyc`, which is exactly what you'd expect for
the pure-Python `scripts/wizard/` package: compiled bytecode and cache
directories that Python generates locally but that have no place in version
control.

## The folder posts

Each folder below has its own post containing every file in that folder,
in full, with an explanation of what it does:

1. [`.claude-plugin/`](./.claude-plugin/_index.md) — the plugin manifest that tells Claude Code this repo is a plugin.
2. [`agents/`](./agents/_index.md) — the orchestrator and all 13 specialist personas.
3. [`scripts/`](./scripts/_index.md) — top-level install/uninstall entry points and the CLI's retrieval wrapper.
4. [`scripts/git-hooks/`](./scripts/git-hooks/_index.md) — the git hooks that keep the knowledge graph fresh.
5. [`scripts/wizard/config/`](./scripts/wizard/config/_index.md) — default configuration for the knowledge/retrieval pipeline.
6. [`scripts/wizard/knowledge/`](./scripts/wizard/knowledge/_index.md) — builds the knowledge graph from repo content.
7. [`scripts/wizard/retrieval/`](./scripts/wizard/retrieval/_index.md) — the retrieval backends the knowledge graph is queried through.
8. [`scripts/wizard/wizard/`](./scripts/wizard/wizard/_index.md) — the installable `wizard` CLI package.
9. [`skills/wiz/`](./skills/wiz/_index.md) — the `wiz` skill that drives the spec → plan → code → review pipeline.

## Further reading

- [`README.md`](../README.md) — the repo's own readme.
- [`ARTICLE.md`](../ARTICLE.md) — a longer-form article about the plugin.
