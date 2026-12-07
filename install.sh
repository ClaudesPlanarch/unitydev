#!/usr/bin/env bash
# UnityDev Core installer: adds the marketplace and installs the plugin with the Claude Code CLI.
#   curl -fsSL https://raw.githubusercontent.com/ClaudesPlanarch/unitydev/main/install.sh | bash
#   ... | bash -s -- --scope project     (run inside your Unity project: enable it there only)
set -euo pipefail

REPO="ClaudesPlanarch/unitydev"
PLUGIN="unitydev@unitydev-marketplace"
SCOPE="user"

while [ $# -gt 0 ]; do
  case "$1" in
    --scope) SCOPE="${2:-user}"; shift 2 ;;
    --project) SCOPE="project"; shift ;;
    -h|--help) echo "Usage: install.sh [--scope user|project|local] [--project]"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

c() { printf '\033[%sm%s\033[0m' "$1" "$2"; }
echo
c "1;36" "  ▲ UnityDev Core"; echo " · token-efficient Unity development for Claude Code"
echo

if ! command -v claude >/dev/null 2>&1; then
  c "1;31" "  ✗ "; echo "Claude Code CLI not found. Install it first: https://claude.com/claude-code"
  exit 1
fi
c "1;32" "  ✓ "; echo "Claude Code $(claude --version 2>/dev/null | head -n1)"

PY=""
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then PY="$p"; break; fi
done
if [ -n "$PY" ]; then
  c "1;32" "  ✓ "; echo "$("$PY" --version 2>&1) (hooks enabled)"
else
  c "1;33" "  ! "; echo "Python 3.8+ not found: skills still work, memory and guard hooks stay off until it is installed"
fi

echo "  → Adding marketplace $REPO"
claude plugin marketplace add "$REPO" || claude plugin marketplace update unitydev-marketplace || true

echo "  → Installing $PLUGIN (scope: $SCOPE)"
claude plugin install "$PLUGIN" --scope "$SCOPE"

echo
c "1;32" "  ✓ Installed."; echo " Open your Unity project, start Claude Code and run:"
echo
c "1;37" "      /unitydev:init <one-line goal for your game>"; echo
echo
