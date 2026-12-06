#!/usr/bin/env bash
# Digimon Rumble Arena Recomp — Linux / Steam Deck Launcher
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Prevent AppImage host from hijacking psxrecomp's config directory
unset APPIMAGE ARGV0
PY="python3"
if [[ -x "${ROOT}/toolset/python/bin/python3" ]]; then
  PY="${ROOT}/toolset/python/bin/python3"
fi
exec "${PY}" "${ROOT}/tools/dra_launcher.py" "$@"
