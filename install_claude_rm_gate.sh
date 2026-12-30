#!/usr/bin/env bash
# Register claude-rm-gate, which answers the dangerous-rm prompt that Claude Code
# shows even with --dangerously-skip-permissions. shfmt parses the commands.
set -euo pipefail
sudo pacman -S --needed --noconfirm shfmt
settings=$HOME/.claude/settings.json
mkdir -p "$(dirname "$settings")"
[[ -s $settings ]] || echo '{}' >"$settings"
if ! jq -e 'any(.hooks.PermissionRequest[]?.hooks[]?; .command | endswith("/claude-rm-gate"))' "$settings" >/dev/null; then
  updated=$(mktemp "$settings.XXXXXX")
  trap 'rm -f -- "$updated"' EXIT
  jq --arg command "$HOME/bin/claude-rm-gate" \
    '.hooks.PermissionRequest += [{matcher: "Bash", hooks: [{type: "command", command: $command, timeout: 10}]}]' \
    "$settings" >"$updated"
  chmod --reference="$settings" "$updated"
  mv -- "$updated" "$settings"
fi
echo "claude-rm-gate is registered in $settings."
