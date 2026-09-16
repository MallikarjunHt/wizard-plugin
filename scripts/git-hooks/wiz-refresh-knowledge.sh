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
