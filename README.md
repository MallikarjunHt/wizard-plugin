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
- `scripts/install-knowledge.sh` — one-time knowledge setup: LuceneDb clone and jar, relational graph, optional index. See Install.

User-level runtime config still lives outside the plugin, at `~/.wizard/config.json`, created/edited via `/wizard-orchestrator:wiz setup`.

**Plugin name.** The plugin is called `wizard-orchestrator`, not `wizard`. A plugin named `wizard` also
exists in the Anthropic plugin directory (a spell builder). Two plugins with one name share the `wizard:`
prefix, so this plugin uses its own prefix. The marketplace keeps the name `wizard`.

## Install

The repo is its own marketplace (`.claude-plugin/marketplace.json`).

1. Add the marketplace: `/plugin marketplace add MallikarjunHt/wizard-plugin`
2. Install the plugin: `/plugin install wizard-orchestrator@wizard`
3. Run the setup: `/wizard-orchestrator:wiz setup`
4. Run the knowledge install script from the plugin folder: `bash scripts/install-knowledge.sh`

For a local clone, use the clone path in place of `MallikarjunHt/wizard-plugin`.

The install script needs these prerequisites:

- git
- JDK 21. The script uses `JAVA_HOME` when it is set. Otherwise it uses `java` on `PATH`.
- Maven (`mvn`)
- Python 3 (`python3` or `python`). The script does not check the version.

The script names any missing item and stops before it changes anything.

A marketplace install keeps the plugin in the Claude plugin cache. Either clone this repo and run the script from the clone, or run it from the cache path. Set `WIZARD_LUCENEDB_DIR` to a writable folder first, for example `export WIZARD_LUCENEDB_DIR=/c/projects/LuceneDb`.

The script runs these steps in order:

1. Check the prerequisites.
2. Clone LuceneDb, or update it with `git pull --ff-only`.
3. Build `target/lucenedb.jar` with Maven. The build runs the LuceneDb tests. Each run takes about 1 to 3 minutes.
4. Build the relational graph for your working directory. Run the setup step first.
5. Build the LuceneDb index. This step is optional.

Steps 4 and 5 need `~/.wizard/config.json`. The script does not write that file. Graphify is NOT installed by this script. The script only reports when `graphify-out/` is missing.

Use `--index` to build the index without a question. Use `--no-index` to skip it. The script then prints the command to run later. Without a flag, the script asks only in a terminal.

Run `bash scripts/install-knowledge.sh -h` to show the usage text.

The script is safe to run again.

A fresh LuceneDb clone has no `models/model.onnx`. Search uses keywords only until you add the model. See `models/README.md` in the LuceneDb folder.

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
