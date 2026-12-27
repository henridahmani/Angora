#!/usr/bin/env bash
# Lance Agora sur macOS ou Linux (Python 3.10+ requis).
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null || {
  echo "Python 3.10+ est requis : https://www.python.org/downloads/" >&2
  exit 1
}

if ! "$PYTHON" -c "import fastapi, uvicorn, httpx, pydantic" >/dev/null 2>&1; then
  echo "Installation des dépendances, une seule fois…"
  "$PYTHON" -m pip install --user --quiet fastapi "uvicorn[standard]" httpx pydantic
fi

exec "$PYTHON" -m agora "$@"
