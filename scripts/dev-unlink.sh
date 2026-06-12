#!/usr/bin/env bash
# dev-unlink.sh — Switch back to plugin-install mode.
#
# Removes the dev symlink and prints instructions to reinstall the plugin.
#
# Usage: bash scripts/dev-unlink.sh

set -euo pipefail

SKILL_DEST="$HOME/.claude/skills/things3"

echo "==> Removing dev symlink"

if [ -L "$SKILL_DEST" ]; then
    rm "$SKILL_DEST"
    echo "--> Symlink removed: $SKILL_DEST"
elif [ -d "$SKILL_DEST" ]; then
    echo "--> $SKILL_DEST is not a symlink; nothing to remove."
else
    echo "--> $SKILL_DEST does not exist; nothing to remove."
fi

echo ""
echo "To reinstall from the published repo, run:"
echo "  /plugin marketplace add amohield/things3-for-claude"
echo "  /plugin install things3@things3-for-claude"
echo ""
echo "Or to re-link for dev, run: bash scripts/dev-link.sh"
