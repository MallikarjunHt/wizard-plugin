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
