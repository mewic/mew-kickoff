#!/usr/bin/env bash
# Explicit, private Mew Kickoff Pro installer. The original install.sh is untouched.
set -euo pipefail
if ! command -v python3 >/dev/null 2>&1; then
  echo 'python3 is required; nothing was installed' >&2
  exit 127
fi
ROOT="$(cd "$(dirname "$0")" && pwd -P)"
exec python3 "$ROOT/scripts/install_pro.py" "$@"
