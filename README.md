# Wizard (plugin)

Claude Code plugin packaging of the Wizard orchestrator — a spec-driven task
pipeline (Blake writes spec.md, Archie writes plan.md, specialists implement
the numbered tasks, Quinn renders a final verdict) with knowledge-graph
context injection and per-task model tier selection.

Converted from the loose setup previously under `~/.claude/skills/wizard` +
`~/.claude/agents/wizard*.md` + the standalone `wizard` source repo's
`scripts/`/`retrieval/`/`wizard/` folders. No business logic changed —
this is a structural repackaging. See `../wizard/DESIGN.md` for the original
design rationale.

## Layout

- `skills/wiz/SKILL.md` — the `/wiz` command, namespaced as `/wizard:wiz` once installed as a plugin.
- `agents/` — the orchestrator (`wizard.md`), setup wizard (`wizard-setup.md`), and 11 specialists.
- `scripts/wizard-retrieve.sh` — unified knowledge retrieval (LuceneDb -> relational graph -> grep fallback).
- `scripts/wizard/` — the Python `knowledge` CLI (`/wiz knowledge status|rebuild|index|links|search`), preserving the original nested `wizard.wizard.cli` package layout.
- `scripts/install.sh`, `scripts/install-hooks.sh`, `scripts/git-hooks/` — optional git-hook automation that refreshes the knowledge index on checkout/commit.

User-level runtime config still lives outside the plugin, at `~/.wizard/config.json`, created/edited via `/wizard:wiz setup`.

## Local testing

```bash
claude --plugin-dir /c/projects/personal/git/wizard-plugin
/wizard:wiz setup
/wizard:wiz knowledge status
```
