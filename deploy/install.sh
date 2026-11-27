#!/usr/bin/env bash
# OpenExplee installer — idempotent. Prefers Docker when available,
# otherwise falls back to a local venv + pip install.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"

echo "==> OpenExplee install (root: $ROOT)"

# .env from example, only if missing (never overwrite an existing one)
if [ ! -f .env ] && [ -f .env.example ]; then
  cp .env.example .env
  echo "==> Created .env from .env.example — edit it to add your API keys (optional)."
elif [ -f .env ]; then
  echo "==> .env already exists, leaving it untouched."
fi

mkdir -p data

if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  echo "==> Docker found — building and starting via docker compose…"
  docker compose -f deploy/docker-compose.yml up -d --build
  echo ""
  echo "Done. OpenExplee is starting at http://localhost:8000"
  echo "  Logs:    docker compose -f deploy/docker-compose.yml logs -f"
  echo "  Stop:    docker compose -f deploy/docker-compose.yml down"
  echo "  Next:    open the URL above and register the first account."
  exit 0
fi

echo "==> Docker not found — using the venv path."
PY=""
for cand in python3.12 python3; do
  if command -v "$cand" >/dev/null 2>&1; then PY="$cand"; break; fi
done
if [ -z "$PY" ]; then
  echo "ERROR: python3 not found. Install Python 3.12+ or Docker, then re-run." >&2
  exit 1
fi
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' || {
  echo "ERROR: OpenExplee needs Python 3.12+ (found: $("$PY" --version))." >&2; exit 1; }

if [ ! -d .venv ]; then
  "$PY" -m venv .venv
  echo "==> Created .venv"
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install -r requirements.txt

echo ""
echo "Done (venv install). Next steps:"
echo "  1. (optional) edit .env to add API keys — everything works keyless with the mock provider + DuckDuckGo fallback."
echo "  2. Start:  python run.py        (or: .venv/bin/python run.py)"
echo "  3. Open http://localhost:8000 and register the first account."
echo "  For a VPS with systemd, see docs/deployment.md."
