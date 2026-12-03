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

- `skills/wiz/SKILL.md` — the `/wiz` command, namespaced as `/wizard-orchestrator:wiz` once installed as a plugin.
- `agents/` — the orchestrator (`wizard.md`), setup wizard (`wizard-setup.md`), and 11 specialists.
- `scripts/wizard-retrieve.sh` — unified knowledge retrieval (LuceneDb -> relational graph -> grep fallback).
- `scripts/wizard/` — the Python `knowledge` CLI (`/wiz knowledge status|rebuild|index|links|search`), preserving the original nested `wizard.wizard.cli` package layout.
- `scripts/install.sh`, `scripts/install-hooks.sh`, `scripts/git-hooks/` — optional git-hook automation that refreshes the knowledge index on checkout/commit.

User-level runtime config still lives outside the plugin, at `~/.wizard/config.json`, created/edited via `/wizard-orchestrator:wiz setup`.

**Plugin name.** The plugin is called `wizard-orchestrator`, not `wizard`. A plugin named `wizard` also
exists in the Anthropic plugin directory (a spell builder). Two plugins with one name share the `wizard:`
prefix, so this plugin uses its own prefix. The marketplace keeps the name `wizard`.

## Install

The repo is its own marketplace (`.claude-plugin/marketplace.json`).

```
/plugin marketplace add MallikarjunHt/wizard-plugin
/plugin install wizard-orchestrator@wizard
/wizard-orchestrator:wiz setup
```

For a local clone, use the clone path in place of `MallikarjunHt/wizard-plugin`.

## Make wizard the default orchestrator

This is opt-in. A plugin cannot set the default agent itself, and Wizard never sets it without your yes.
You have two ways to choose:

- `/wizard-orchestrator:wiz setup` asks the question in Step 4b. Enter means No.
- `/wizard-orchestrator:wiz orchestrator on` asks you to confirm, and `/wizard-orchestrator:wiz orchestrator off` undoes it.
  `/wizard-orchestrator:wiz orchestrator status` only reads the setting.

Both ways add one line to the user settings, `~/.claude/settings.json`:

```json
"agent": "wizard-orchestrator:wizard"
```

Every new session then starts as the Wizard orchestrator. You can also add or delete the line by hand. The orchestrator
file `agents/wizard.md` has no `tools:` line on purpose: the agent needs all tools to run the skill,
ask for gate approvals and spawn the specialists.

## Local testing

```bash
claude --plugin-dir /c/projects/personal/git/wizard-plugin
/wizard-orchestrator:wiz setup
/wizard-orchestrator:wiz knowledge status
```
