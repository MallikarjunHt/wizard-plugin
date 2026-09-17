---
title: "Keeping the Knowledge Graph Fresh: The Wizard Plugin's Git Hooks"
series: "Inside the Wizard Plugin"
published: false
tags: claudecode, ai, plugin, devtools
---

`scripts/git-hooks/` holds the git hooks the plugin installs into a repo (via
`scripts/install-hooks.sh`, covered in the `scripts/` post) so that every
checkout and commit automatically refreshes wiz's knowledge graph and
LuceneDb index for that repo. Instead of the developer remembering to rerun
an indexing command, these hooks fire on the git events that actually change
what's on disk and quietly trigger the refresh in the background.

## `post-checkout`

This is git's standard `post-checkout` hook, dropped into a repo's
`.git/hooks/post-checkout`. Git invokes it after any checkout, passing the
previous HEAD, the new HEAD, and a flag for whether this was a branch
checkout (vs a single-file checkout). The hook uses that flag to only
refresh when a real branch switch happened.

```bash
#!/usr/bin/env bash
# git passes: $1=previous HEAD, $2=new HEAD, $3=1 if a branch checkout, 0 if a file checkout
prev_head="$1"
new_head="$2"
is_branch_checkout="$3"

if [ "$is_branch_checkout" = "1" ] && [ "$prev_head" != "$new_head" ]; then
  "$HOME/.git-hooks/wiz-refresh-knowledge.sh"
fi
```

In plain terms: git calls this script with three arguments every time you
run `git checkout`. The script only cares about actual branch switches (flag
`1`) where the commit you landed on differs from the one you started at —
plain file checkouts or a no-op checkout back to the same commit are
ignored. When those conditions are met, it hands off to the shared
`wiz-refresh-knowledge.sh` script installed at `~/.git-hooks/`.

## `post-commit`

This is git's standard `post-commit` hook. Git runs it immediately after a
commit is created, with no arguments — there's nothing to decide here, so
the script is a single line.

```bash
#!/usr/bin/env bash
"$HOME/.git-hooks/wiz-refresh-knowledge.sh"
```

Every commit changes the repo's content, so unlike `post-checkout` there's
no condition to check — the hook unconditionally calls the same shared
refresh script. This keeps the knowledge graph in step with whatever code
was just committed, without the developer having to do anything extra.

## `wiz-refresh-knowledge.sh`

This is the shared worker both hooks above delegate to. It's the one that
actually does the work: deciding whether the current repo is one wiz cares
about, then rebuilding the knowledge graph and reindexing the repo into
LuceneDb, all detached so the triggering `git checkout` or `git commit`
returns immediately instead of waiting on it.

```bash
#!/usr/bin/env bash
# Shared logic for post-commit/post-checkout: refresh wiz's graphify + LuceneDb
# knowledge for whichever repo just changed. Only runs for repos under
# C:/projects (where ~/.wizard/config.json's workingDirectory points) and
# always runs detached so it never blocks the git command that triggered it.

TOPLEVEL=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
TOPLEVEL_LC=$(echo "$TOPLEVEL" | tr '[:upper:]' '[:lower:]')
case "$TOPLEVEL_LC" in
  c:/projects/*|/c/projects/*) ;;
  *) exit 0 ;;
esac

REPO_NAME=$(basename "$TOPLEVEL")
LOG="$HOME/.wizard/knowledge-refresh.log"
mkdir -p "$HOME/.wizard"

(
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') refresh triggered for $REPO_NAME ($TOPLEVEL) ==="
  cd /c/projects || exit 1
  echo "-- graphify rebuild --"
  PYTHONIOENCODING=utf-8 /c/Python312/python -m wizard.wizard.cli rebuild
  echo "-- lucenedb reindex: $REPO_NAME --"
  PYTHONIOENCODING=utf-8 /c/Python312/python -m wizard.wizard.cli index "$TOPLEVEL" --source "$REPO_NAME"
  echo "=== done ==="
) >> "$LOG" 2>&1 &
disown
exit 0
```

Step by step: it finds the current repo's top-level directory and bails out
silently (`exit 0`) if that fails or if the repo isn't under `C:/projects` —
that's the only location wiz's config points at, so anything else is out of
scope. If it's an in-scope repo, it logs a timestamped entry to
`~/.wizard/knowledge-refresh.log`, runs the `wizard` CLI's `rebuild` command
to regenerate the whole knowledge graph, then runs `index` to reindex just
this repo into LuceneDb. The whole block runs in a background subshell
(`&` plus `disown`) so the git command that triggered it isn't held up
waiting for the rebuild to finish.

---

Back to the [series index](../../index.md) or the [`scripts/` folder post](../_index.md).
