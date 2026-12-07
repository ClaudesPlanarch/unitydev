#!/usr/bin/env bash
# UnityDev Core launcher: locates Python 3.8+ and runs ud.py.
# Hooks must never break a session: outside Unity projects they exit at once
# (no Python start-up), and a missing interpreter only disables the plugin.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

is_unity_dir() {
  local d="$1" i p
  [ -n "$d" ] || return 1
  [ -n "${UNITYDEV_PROJECT:-}" ] && return 0
  for i in 1 2 3 4 5 6; do
    [ -f "$d/ProjectSettings/ProjectVersion.txt" ] && return 0
    p="$(dirname "$d")"; [ "$p" = "$d" ] && break; d="$p"
  done
  d="$1"
  for p in "$d"/*/ProjectSettings/ProjectVersion.txt "$d"/*/*/ProjectSettings/ProjectVersion.txt; do
    [ -f "$p" ] && return 0
  done
  return 1
}

if [ "${1:-}" = "hook" ]; then
  is_unity_dir "$PWD" || is_unity_dir "${CLAUDE_PROJECT_DIR:-}" || exit 0
fi

PY=()
for c in "${UNITYDEV_PYTHON:-}" python3 python py; do
  [ -n "$c" ] || continue
  command -v "$c" >/dev/null 2>&1 || continue
  if [ "$c" = "py" ]; then args=(-3); else args=(); fi
  if "$c" "${args[@]}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1; then
    PY=("$c" "${args[@]}"); break
  fi
done

if [ ${#PY[@]} -eq 0 ]; then
  if [ "${1:-}" = "hook" ]; then
    if [ "${2:-}" = "session-start" ]; then
      echo "[UnityDev Core] Python 3.8+ not found: memory, guards and handoffs are disabled. Install Python 3 or set UNITYDEV_PYTHON."
    fi
    exit 0
  fi
  echo "UnityDev: Python 3.8+ is required (set UNITYDEV_PYTHON to its path)." >&2
  exit 1
fi

exec "${PY[@]}" -I "$HERE/ud.py" "$@"
