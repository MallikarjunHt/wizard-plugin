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
