#!/usr/bin/env bash
# Dev check: run the test suite, then boot the real server on a test port
# with a throwaway data dir and curl the health endpoint.
set -uo pipefail

cd "$(dirname "$0")/.."
PY=".venv/bin/python"
[ -x "$PY" ] || PY="python3"

echo "==> pytest"
"$PY" -m pytest tests/ -q
PYTEST_RC=$?

echo "==> boot smoke"
TMP_DATA="$(mktemp -d)"
PORT="${OPENEXPLEE_DEVCHECK_PORT:-8123}"
OPENEXPLEE_DATA_DIR="$TMP_DATA" OPENEXPLEE_PROVIDER=mock OPENEXPLEE_PORT="$PORT" \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >/tmp/openexplee-devcheck.log 2>&1 &
SERVER_PID=$!
cleanup() { kill "$SERVER_PID" 2>/dev/null; wait "$SERVER_PID" 2>/dev/null; rm -rf "$TMP_DATA"; }
trap cleanup EXIT

HEALTH=""
for _ in $(seq 1 30); do
  HEALTH="$(curl -s "http://127.0.0.1:$PORT/api/system/health" || true)"
  [ -n "$HEALTH" ] && break
  sleep 0.5
done

if echo "$HEALTH" | grep -q '"status"'; then
  echo "Health OK: $HEALTH"
  SMOKE_RC=0
else
  echo "Health check FAILED — server log tail:"
  tail -20 /tmp/openexplee-devcheck.log
  SMOKE_RC=1
fi

echo "==> dev_check: pytest rc=$PYTEST_RC, smoke rc=$SMOKE_RC"
[ "$PYTEST_RC" -eq 0 ] && [ "$SMOKE_RC" -eq 0 ]
