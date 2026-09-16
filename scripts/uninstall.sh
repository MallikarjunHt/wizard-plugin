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
