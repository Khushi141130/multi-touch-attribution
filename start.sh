#!/usr/bin/env bash
# One command to set everything up and start the dashboard:
#
#   ./start.sh                 start the dashboard (http://127.0.0.1:8765) and open the browser
#   ./start.sh --refresh       re-run the analysis first
#   ./start.sh --port 9000     use another port
#
# It (re)builds the Python environment in .venv when it is missing, broken,
# or was created in another folder (for example after renaming this folder).
set -euo pipefail
cd "$(dirname "$0")"
HERE="$(pwd)"

pick_python() {
  for p in python3.13 python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      command -v "$p"; return 0
    fi
  done
  return 1
}

needs_setup() {
  [ -x .venv/bin/python ] || return 0
  grep -qF "$HERE/.venv" .venv/bin/activate 2>/dev/null || return 0          # folder was moved or renamed
  .venv/bin/python -c 'import numpy, pandas, matplotlib, yaml' 2>/dev/null || return 0
  return 1
}

if needs_setup; then
  PY="$(pick_python)" || { echo "Python 3.10 or newer is needed. Install it with: brew install python@3.12"; exit 1; }
  echo "Setting up the Python environment with $PY (one time, about a minute)..."
  rm -rf .venv
  "$PY" -m venv .venv
  .venv/bin/pip install --quiet --disable-pip-version-check -r requirements-dev.txt
  echo "Environment ready."
fi

exec .venv/bin/python serve.py --open "$@"
