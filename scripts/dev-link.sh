#!/usr/bin/env bash
# dev-link.sh — Switch to live-symlink dev mode.
#
# Removes the plugin-installed copy of the things3 skill and replaces it with
# a symlink pointing to this repo's skill directory. Edits take effect immediately
# in any Claude Code session without reinstalling.
#
# Usage: bash scripts/dev-link.sh

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL_SRC="$REPO_DIR/plugins/things3/skills/things3"
SKILL_DEST="$HOME/.claude/skills/things3"

echo "==> Switching to dev-link mode"
echo "    repo:    $REPO_DIR"
echo "    skill:   $SKILL_SRC"
echo "    target:  $SKILL_DEST"
echo ""

# Uninstall the plugin-installed skill if present (non-symlink directory)
if [ -d "$SKILL_DEST" ] && [ ! -L "$SKILL_DEST" ]; then
    echo "--> Removing plugin-installed skill at $SKILL_DEST"
    rm -rf "$SKILL_DEST"
elif [ -L "$SKILL_DEST" ]; then
    echo "--> Removing existing symlink at $SKILL_DEST"
    rm "$SKILL_DEST"
fi

mkdir -p "$HOME/.claude/skills"
ln -s "$SKILL_SRC" "$SKILL_DEST"
echo "--> Symlink created: $SKILL_DEST -> $SKILL_SRC"
echo ""
echo "Dev mode active. Edits in plugins/things3/skills/things3/ are live immediately."
echo "Run scripts/dev-unlink.sh to restore the plugin install."
