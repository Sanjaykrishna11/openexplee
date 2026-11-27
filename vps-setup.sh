#!/usr/bin/env bash
# OpenExplee - one-command VPS setup. Run from the extracted code folder:
#   PORT=8000 bash vps-setup.sh
# Checks first and SKIPS whatever is already installed/working.
set -u
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
echo "=== OpenExplee VPS setup (port $PORT) ==="

# --- Python 3.12+ (use whatever upper version exists) ---
PY=""
for c in python3.14 python3.13 python3.12 python3; do
  if command -v "$c" >/dev/null 2>&1; then
    if "$c" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)" 2>/dev/null; then PY="$c"; break; fi
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.12+ not found - installing..."
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update -y && apt-get install -y python3.12 python3.12-venv || \
    { apt-get install -y software-properties-common && add-apt-repository -y ppa:deadsnakes/ppa && apt-get update -y && apt-get install -y python3.12 python3.12-venv; }
    PY="python3.12"
  else
    echo "ERROR: install Python 3.12+ manually, then re-run."; exit 1
  fi
fi
echo "Python: $($PY --version) ($PY)"

# --- venv (skip if working) ---
if [ -x .venv/bin/python ] && .venv/bin/python -c "import sys" 2>/dev/null; then
  echo "venv already exists - skipping"
else
  "$PY" -m venv .venv || { apt-get install -y "$PY"-venv 2>/dev/null; "$PY" -m venv .venv; }
fi
VPY=.venv/bin/python

# --- requirements (skip if unchanged) ---
if [ -f .venv/.req-stamp ] && cmp -s requirements.txt .venv/.req-stamp; then
  echo "Requirements already installed - skipping"
else
  "$VPY" -m pip install --upgrade pip
  "$VPY" -m pip install -r requirements.txt || { echo "ERROR: pip install failed"; exit 1; }
  cp requirements.txt .venv/.req-stamp
fi

# --- .env (create once, never overwrite) ---
if [ ! -f .env ]; then
  SECRET="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  cat > .env << ENVEOF
OPENEXPLEE_SECRET_KEY=$SECRET
OPENEXPLEE_HOST=0.0.0.0
OPENEXPLEE_PORT=$PORT
ENVEOF
  echo ".env created (secret generated)"
else
  # make sure host/port match this run without touching other settings
  grep -q "^OPENEXPLEE_HOST=" .env && sed -i "s/^OPENEXPLEE_HOST=.*/OPENEXPLEE_HOST=0.0.0.0/" .env || echo "OPENEXPLEE_HOST=0.0.0.0" >> .env
  grep -q "^OPENEXPLEE_PORT=" .env && sed -i "s/^OPENEXPLEE_PORT=.*/OPENEXPLEE_PORT=$PORT/" .env || echo "OPENEXPLEE_PORT=$PORT" >> .env
  echo ".env already exists - kept (host/port updated)"
fi
mkdir -p data

# --- run it: systemd if available, else nohup ---
if [ -d /run/systemd/system ] && command -v systemctl >/dev/null 2>&1; then
  cat > /etc/systemd/system/openexplee.service << SVCEOF
[Unit]
Description=OpenExplee
After=network.target
[Service]
WorkingDirectory=$(pwd)
ExecStart=$(pwd)/.venv/bin/python run.py
Restart=on-failure
[Install]
WantedBy=multi-user.target
SVCEOF
  systemctl daemon-reload && systemctl enable --now openexplee
  echo "Started as systemd service: systemctl status openexplee"
else
  pkill -f "python run.py" 2>/dev/null; sleep 1
  nohup "$VPY" run.py > data/server.log 2>&1 &
  echo "Started in background (log: data/server.log)"
fi

# --- wait + report ---
for i in $(seq 1 30); do
  sleep 2
  if curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$PORT/api/system/health" 2>/dev/null | grep -q 200; then
    echo ""
    echo "============================================================"
    echo "  OpenExplee is LIVE on this server at port $PORT"
    echo "  Local check:  http://127.0.0.1:$PORT"
    echo "  Public link:  http://us-pdx01.tryaltare.ai:$PORT"
    echo "  (public link works if port $PORT is forwarded to this VPS)"
    echo "============================================================"
    exit 0
  fi
done
echo "WARNING: app did not answer health check in time - see data/server.log"
tail -20 data/server.log 2>/dev/null
exit 1
