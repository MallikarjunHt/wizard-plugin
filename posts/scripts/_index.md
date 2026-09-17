---
title: "Inside the Wizard Plugin: Install, Uninstall, and Retrieval Scripts"
series: "Inside the Wizard Plugin"
published: false
tags: claudecode, ai, plugin, devtools
---

`scripts/` is the plugin's operational layer: the shell entry points a user
runs directly (`install.sh`, `install-hooks.sh`, `uninstall.sh`) to get Wizard
into `~/.claude/` and keep its knowledge graph fresh, plus a standalone
retrieval fallback (`wizard-retrieve.sh`) the orchestrator can call at
runtime. The Python `wizard` CLI package and the git hooks it installs live
in subfolders under here (`scripts/wizard/` and `scripts/git-hooks/`) — those
get their own posts; this one covers only the four files directly in
`scripts/`.

## `install.sh`

This is the main installer. It copies every `wizard*.md` agent definition and
the `wiz` skill into `~/.claude/agents/` and `~/.claude/skills/wizard/` so
they're available globally in Claude Code, then symlinks the Python knowledge
modules (`config/`, `retrieval/`, `wizard/`) from the repo into
`~/.wizard/lib/` so the CLI can find them without a package install step. It
finishes by printing the optional next steps (building the LuceneDb index,
setting a reranker API key, running the hooks installer, running `/wiz
setup`).

```bash
#!/usr/bin/env bash
# Wizard install script
# Copies agents and skills into ~/.claude/ so they're available globally in Claude Code

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
CLAUDE_DIR="$HOME/.claude"
AGENTS_DIR="$CLAUDE_DIR/agents"
SKILLS_DIR="$CLAUDE_DIR/skills"

echo "Installing Wizard into $CLAUDE_DIR"

# Create target directories
mkdir -p "$AGENTS_DIR"
mkdir -p "$SKILLS_DIR/wizard"

# Copy agent definitions
echo "  Copying agents..."
for agent_file in "$REPO_DIR"/agents/wizard*.md; do
  filename=$(basename "$agent_file")
  cp "$agent_file" "$AGENTS_DIR/$filename"
  echo "    + $filename"
done

# Copy skill
echo "  Copying skill..."
cp "$REPO_DIR/skills/wiz/SKILL.md" "$SKILLS_DIR/wizard/SKILL.md"
echo "    + skills/wiz/SKILL.md"

# Install Python knowledge modules (symlink into a discoverable location)
WIZARD_LIB_DIR="$HOME/.wizard/lib"
mkdir -p "$WIZARD_LIB_DIR"
if [ -d "$REPO_DIR/scripts/wizard/config" ] && [ -d "$REPO_DIR/scripts/wizard/retrieval" ] && [ -d "$REPO_DIR/scripts/wizard/wizard" ]; then
  echo "  Linking Python knowledge modules..."
  ln -sfn "$REPO_DIR/scripts/wizard/config" "$WIZARD_LIB_DIR/config"
  ln -sfn "$REPO_DIR/scripts/wizard/retrieval" "$WIZARD_LIB_DIR/retrieval"
  ln -sfn "$REPO_DIR/scripts/wizard/wizard" "$WIZARD_LIB_DIR/wizard"
  echo "    + $WIZARD_LIB_DIR/config    -> $REPO_DIR/scripts/wizard/config"
  echo "    + $WIZARD_LIB_DIR/retrieval -> $REPO_DIR/scripts/wizard/retrieval"
  echo "    + $WIZARD_LIB_DIR/wizard    -> $REPO_DIR/scripts/wizard/wizard"
fi

echo ""
echo "Wizard installed."
echo ""
echo "Optional knowledge sources:"
echo "  unified index (LuceneDb) : cd LuceneDb && mvn package (see LuceneDb/README.md)"
echo "  reranker (zerank-2)      : set ZEROENTROPY_API_KEY env var"
echo "  relational graph         : python -m wizard.knowledge.build <working-dir>"
echo ""
echo "Optional automation:"
echo "  ./scripts/install-hooks.sh   auto-refresh graphify + LuceneDb on every commit/branch switch"
echo ""
echo "Next step: run /wiz setup in Claude Code to configure your working directory and team."
```

In plain terms: run this once after cloning the plugin and it wires
everything into your global Claude Code config — agent personas, the skill
that drives `/wiz`, and shortcuts so the Python retrieval code is importable
without any `pip install`. Nothing here touches your actual project repos; it
only populates `~/.claude/` and `~/.wizard/`. The symlinking step is
defensive — it only links the Python modules if all three expected
subdirectories are present, so a partial checkout doesn't half-install.

## `install-hooks.sh`

This is the optional companion installer for the git hooks that keep the
knowledge graph fresh automatically. It reads (or sets) git's global
`core.hooksPath`, then copies `wiz-refresh-knowledge.sh`, `post-commit`, and
`post-checkout` into that hooks directory, refusing to overwrite any existing
hook file that already has different content.

```bash
#!/usr/bin/env bash
# Installs the post-commit/post-checkout knowledge-refresh hooks so wiz's
# graphify + LuceneDb indices stay current automatically — no manual
# `/wiz knowledge rebuild` needed after committing or switching branches.
#
# Uses whatever `git config --global core.hooksPath` already points to;
# defaults to ~/.git-hooks and sets that config if none is set yet. Existing
# hooks of OTHER names (e.g. commit-msg, pre-commit) are left untouched —
# this only ever touches post-commit/post-checkout/wiz-refresh-knowledge.sh.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
SRC_DIR="$REPO_DIR/hooks/git"

HOOKS_DIR="$(git config --global core.hooksPath || true)"
if [ -z "$HOOKS_DIR" ]; then
  HOOKS_DIR="$HOME/.git-hooks"
  echo "No core.hooksPath configured — setting it to $HOOKS_DIR"
  git config --global core.hooksPath "$HOOKS_DIR"
fi
# Expand ~ if the configured path used it literally
HOOKS_DIR="${HOOKS_DIR/#\~/$HOME}"
mkdir -p "$HOOKS_DIR"

for f in wiz-refresh-knowledge.sh post-commit post-checkout; do
  target="$HOOKS_DIR/$f"
  if [ -f "$target" ] && ! diff -q "$SRC_DIR/$f" "$target" >/dev/null 2>&1; then
    echo "  ! $target already exists with different content — not overwriting. Diff manually if you want the update."
    continue
  fi
  cp "$SRC_DIR/$f" "$target"
  chmod +x "$target"
  echo "  + $target"
done

echo ""
echo "Hooks installed. They only act on repos under C:/projects (or /c/projects),"
echo "run detached in the background, and log to ~/.wizard/knowledge-refresh.log."
```

In plain terms: because git only supports one hooks directory per machine
(not per repo, unless you opt into `core.hooksPath` yourself), this script
installs into whatever global hooks path git already uses, creating one if
none exists. It's careful not to clobber a hook you've customized — if a
target file exists and differs from the plugin's version, it skips that file
and tells you to reconcile it by hand instead of silently overwriting it.

## `uninstall.sh`

The mirror image of `install.sh`: it removes every `wizard*.md` file from
`~/.claude/agents/` and deletes the `~/.claude/skills/wizard/` directory,
leaving `~/.wizard/config.json` in place in case the user reinstalls later.

```bash
#!/usr/bin/env bash
# Wizard uninstall script
# Removes wizard agents and skills from ~/.claude/

set -euo pipefail

CLAUDE_DIR="$HOME/.claude"
AGENTS_DIR="$CLAUDE_DIR/agents"
SKILLS_DIR="$CLAUDE_DIR/skills"

echo "Uninstalling Wizard from $CLAUDE_DIR"

# Remove agent files
echo "  Removing agents..."
for f in "$AGENTS_DIR"/wizard*.md; do
  [ -f "$f" ] && rm "$f" && echo "    - $(basename "$f")"
done

# Remove skill
if [ -d "$SKILLS_DIR/wizard" ]; then
  rm -rf "$SKILLS_DIR/wizard"
  echo "    - skills/wizard/"
fi

echo ""
echo "Wizard uninstalled."
echo "Your config at ~/.wizard/config.json was not removed."
echo "To remove it: rm -rf ~/.wizard"
```

In plain terms: this undoes exactly what `install.sh` did — agent files and
the skill directory — and nothing more. It deliberately leaves your saved
configuration and any symlinked knowledge modules' targets untouched, and
tells you the one extra command to run if you want a completely clean slate.

## `wizard-retrieve.sh`

A pure-shell fallback for the wizard orchestrator's knowledge retrieval step,
written after the Python `retrieval/` package broke on a cross-package
relative import. Given a task summary and an optional working directory, it
tries three sources in order — LuceneDb (Java BM25/vector index), the
relational knowledge graph (`graph.json`, parsed with `awk`, no `jq`
dependency), and finally a `ripgrep`/`grep` fallback over source files — and
prints whichever ones return results as `<knowledge_context>` blocks.

```bash
#!/usr/bin/env bash
#
# wizard-retrieve.sh — Unified knowledge retrieval for the wizard orchestrator.
#
# Pure-shell replacement for the Python retrieval/ package (which broke on a
# cross-package relative import). Merges the same sources the old unified.py did:
#   1. LuceneDb   — pure-Java BM25/vector index over docs + code graph (primary)
#   2. relational — wizard-knowledge/graph.json doc-relationship edges (awk, no jq)
#   3. grep       — ripgrep/grep over source as a last-resort fallback
#
# Emits <knowledge_context source="..."> blocks on stdout, same contract as before,
# so the wizard agent can inject the output verbatim.
#
# Usage:  wizard-retrieve.sh "<task summary>" [working_dir]
#   working_dir defaults to the current directory.
set -uo pipefail

QUERY="${1:-}"
WORKDIR="${2:-$PWD}"
LIMIT="${WIZARD_RETRIEVE_LIMIT:-10}"

if [ -z "$QUERY" ]; then
  echo "usage: wizard-retrieve.sh \"<task summary>\" [working_dir]" >&2
  exit 2
fi

# --- Config (paths mirror ~/.wizard/config.json knowledge section) ---
JAR="C:/projects/LuceneDb/target/lucenedb.jar"
INDEX_DIR="C:/projects/lucenedb-index"
REL_GRAPH="C:/projects/wizard-knowledge/graph.json"
REL_BUDGET="${WIZARD_REL_BUDGET:-1500}"

# JDK 21 (vector API + the jar target); fall back to PATH java.
JAVA_BIN="C:/Program Files/Java/jdk-21.0.5.11/bin/java.exe"
[ -x "$JAVA_BIN" ] || JAVA_BIN="java"

emitted=0

# --- Source 1: LuceneDb ------------------------------------------------------
if [ -f "$JAR" ] && [ -d "$INDEX_DIR" ]; then
  lucene_out="$(
    "$JAVA_BIN" -Dfile.encoding=UTF-8 -Dstdout.encoding=UTF-8 -Dstderr.encoding=UTF-8 \
      -jar "$JAR" search "$QUERY" \
      --index-dir "$INDEX_DIR" --limit "$LIMIT" 2>/dev/null
  )"
  if [ -n "$lucene_out" ]; then
    printf '<knowledge_context source="lucenedb">\n%s\n</knowledge_context>\n\n' "$lucene_out"
    emitted=1
  fi
fi

# --- Source 2: relational knowledge graph ------------------------------------
# Extract meaningful query terms (>=3 chars, drop common stopwords), then match
# edges. awk state machine rebuilds each edge as: [relation] source -> target (label)
if [ -f "$REL_GRAPH" ]; then
  terms="$(
    printf '%s\n' "$QUERY" \
      | grep -oE '[A-Za-z][A-Za-z0-9_]{2,}' \
      | tr '[:upper:]' '[:lower:]' \
      | grep -viE '^(the|and|for|with|that|this|from|into|how|what|when|where|which|should|would|could|write|create|add|get|use)$' \
      | sort -u | head -10 | paste -sd'|' -
  )"
  if [ -n "$terms" ]; then
    rel_out="$(
      awk '
        /"source":/   { s=$0; sub(/.*"source": *"/,"",s);   sub(/".*/,"",s) }
        /"target":/   { t=$0; sub(/.*"target": *"/,"",t);   sub(/".*/,"",t) }
        /"relation":/ { r=$0; sub(/.*"relation": *"/,"",r); sub(/".*/,"",r) }
        /"label":/    { l=$0; sub(/.*"label": *"/,"",l);    sub(/".*/,"",l);
                        if (r!="" && s!="") { print "["r"] "s" -> "t" ("l")"; r=s=t=l="" } }
      ' "$REL_GRAPH" 2>/dev/null \
        | grep -iE "$terms" \
        | head -10 \
        | cut -c1-"$REL_BUDGET"
    )"
    if [ -n "$rel_out" ]; then
      printf '<knowledge_context source="knowledge-graph">\n%s\n</knowledge_context>\n\n' "$rel_out"
      emitted=1
    fi
  fi
fi

# --- Fallback: grep/ripgrep over source (only if nothing above hit) ----------
if [ "$emitted" -eq 0 ]; then
  terms_grep="$(
    printf '%s\n' "$QUERY" \
      | grep -oE '[A-Za-z][A-Za-z0-9_]{2,}' \
      | grep -viE '^(the|and|for|with|that|this|from|into|how|what|when)$' \
      | head -5 | paste -sd'|' -
  )"
  if [ -n "$terms_grep" ]; then
    if command -v rg >/dev/null 2>&1; then
      files="$(rg -l -i -e "$terms_grep" -g '*.{java,ts,md,py,json}' "$WORKDIR" 2>/dev/null | head -8)"
    else
      files="$(grep -rl -iE "$terms_grep" --include='*.java' --include='*.ts' --include='*.md' "$WORKDIR" 2>/dev/null | head -8)"
    fi
    if [ -n "$files" ]; then
      printf '<knowledge_context source="grep">\nRelevant files (grep):\n%s\n</knowledge_context>\n' "$files"
      emitted=1
    fi
  fi
fi

exit 0
```

In plain terms: this script is the orchestrator's safety net for finding
relevant context about a task even when the fancier Python retrieval stack
is broken. It tries the best source first (a real search index), falls back
to a hand-parsed relationship graph if that's unavailable, and if even that
comes up empty, falls back to a plain keyword grep over the codebase — so
the orchestrator always gets *something* rather than nothing.

---

Back to [the series overview](../index.md).
