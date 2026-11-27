#!/usr/bin/env bash
# OpenExplee — one-click setup & start (Linux / macOS).
#
#   bash setup.sh [--with-clis] [--with-aider]
#
# Default (fast) flow — the app comes first:
#   1. Finds Python 3.12+ (clear error + download link if missing).
#   2. Creates .venv (once) and installs requirements.txt into it
#      (skipped on later runs while requirements.txt is unchanged).
#   3. Copies .env.example -> .env if .env is missing.
#   4. Starts the app, waits until http://localhost:8000 answers,
#      then opens your browser there and prints the link.
#   5. If OpenExplee is already running, it just opens the browser.
#
# Optional extras (only with these flags):
#   --with-clis   Also install the AI toolchain (best effort —
#                 failures never stop setup): Node.js LTS, Git, the
#                 npm CLI tools (Claude Code, Codex, OpenCode,
#                 Gemini CLI, Kilo Code, Qwen Code, Muse
#                 CLI, Continue CLI), Goose and Antigravity CLI.
#                 Kiro CLI is manual (https://kiro.dev); Amazon Q is
#                 skipped (replaced by Kiro). A summary table prints
#                 at the end.
#   --with-aider  Also install Aider — into an ISOLATED .venv-aider
#                 environment, never into the app .venv. (It can
#                 also be installed later from the app's Connect
#                 Accounts page.)
#
# Re-running is fast and safe (idempotent). Press Ctrl+C to stop the server.
set -uo pipefail

cd "$(dirname "$0")"
ROOT="$(pwd)"

WITH_CLIS=0
WITH_AIDER=0
for _arg in "$@"; do
  case "$_arg" in
    --with-clis)  WITH_CLIS=1 ;;
    --with-aider) WITH_AIDER=1 ;;
    *) printf 'Unknown option ignored: %s\n' "$_arg" ;;
  esac
done

say()  { printf '%s\n' "$*"; }
sayn() { printf '%s' "$*"; }
die()  { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# ------------------------------------------------------- toolchain summary
TC_LINES=""
tc_add()    { TC_LINES="${TC_LINES}$1
"; }
tc_ok()     { tc_add "[OK] $1"; }
tc_fail()   { tc_add "[FAILED] $1"; [ -n "${2:-}" ] && tc_add "       Fix: $2"; return 0; }
tc_manual() { tc_add "[MANUAL] $1"; [ -n "${2:-}" ] && tc_add "       Fix: $2"; return 0; }
tc_skip()   { tc_add "[SKIPPED] $1"; }

print_tc_summary() {
  say ""
  say "============================================================"
  say "  Toolchain summary — Installed OK / Failed"
  say "============================================================"
  printf '%s' "$TC_LINES"
  say "============================================================"
}

print_next_steps() {
  say ""
  say "============================================================"
  say "  NEXT STEPS"
  say "============================================================"
  say "  NEXT: In OpenExplee open Connect Accounts -> click Connect on"
  say "  Antigravity, Codex, Kilo Code and OpenCode -> sign in in the"
  say "  browser window that opens. Free models are selected"
  say "  automatically."
  say "============================================================"
}

# npm_cli <cmd> <package> <display name> — best effort, never fatal.
npm_cli() {
  local cmd="$1" pkg="$2" name="$3"
  if command -v "$cmd" >/dev/null 2>&1; then
    tc_ok "$name (already installed)"
    return 0
  fi
  if ! command -v npm >/dev/null 2>&1; then
    tc_fail "$name" "npm is missing — install Node.js LTS from https://nodejs.org then re-run setup.sh"
    return 0
  fi
  say "==> Installing $name…"
  npm install -g "$pkg" >/dev/null 2>&1 || true
  hash -r 2>/dev/null || true
  if command -v "$cmd" >/dev/null 2>&1; then
    tc_ok "$name"
  else
    tc_fail "$name" "Re-run in a terminal: npm install -g $pkg"
  fi
  return 0
}

say "============================================================"
say "  OpenExplee — one-click setup"
say "  Folder: $ROOT"
say "============================================================"

# ---------------------------------------------------------------- .env (once)
if [ ! -f .env ] && [ -f .env.example ]; then
  cp .env.example .env
  say "==> Created .env from .env.example (defaults work with zero keys)."
fi

# ---------------------------------------------------------------- port
# Priority: $OPENEXPLEE_PORT env > OPENEXPLEE_PORT in .env > 8000.
PORT="${OPENEXPLEE_PORT:-}"
if [ -z "$PORT" ] && [ -f .env ]; then
  PORT="$(grep -E '^[[:space:]]*OPENEXPLEE_PORT[[:space:]]*=' .env 2>/dev/null \
          | tail -n 1 | cut -d= -f2 | tr -d '[:space:]' || true)"
fi
case "$PORT" in ''|*[!0-9]*) PORT=8000 ;; esac
export OPENEXPLEE_PORT="$PORT"
URL="http://localhost:$PORT"
HEALTH="http://127.0.0.1:$PORT/api/system/health"

# ------------------------------------------------------------ http helpers
# http_code <url> -> prints HTTP status code, or 000 when unreachable.
# Only ever used for localhost URLs, so proxies are bypassed on purpose
# (a corporate/sandbox proxy must never answer for 127.0.0.1).
http_code() {
  local url="$1" code=""
  if command -v curl >/dev/null 2>&1; then
    code="$(curl --noproxy '*' -s -o /dev/null -w '%{http_code}' --max-time 2 "$url" 2>/dev/null)"
  elif command -v wget >/dev/null 2>&1; then
    # wget has no status-code mode; treat any response as "up".
    if wget -q -T 2 -O /dev/null "$url" 2>/dev/null; then code=200; else code=000; fi
  elif [ -n "${PY:-}" ] && command -v "$PY" >/dev/null 2>&1; then
    code="$("$PY" - "$url" <<'PYEOF' 2>/dev/null
import sys, urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with opener.open(sys.argv[1], timeout=2) as r:
        print(r.status)
except Exception:
    print("000")
PYEOF
)"
  fi
  case "$code" in ''|*[!0-9]*) code=000 ;; esac
  printf '%s' "$code"
}

open_browser() {
  # Best effort only — failure here must never break setup.
  if [ -n "${BROWSER:-}" ]; then
    "$BROWSER" "$URL" >/dev/null 2>&1 &
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 &
  elif command -v open >/dev/null 2>&1; then
    open "$URL" >/dev/null 2>&1 &
  elif command -v gio >/dev/null 2>&1; then
    gio open "$URL" >/dev/null 2>&1 &
  else
    say "    (No browser opener found — just visit the link above manually.)"
    return 0
  fi
  return 0
}

print_link() {
  say ""
  say "============================================================"
  say "  OpenExplee is running — open this link in your browser:"
  say ""
  say "      $URL"
  say ""
  say "  First time? Register the first account on that page."
  say "============================================================"
}

# ------------------------------------------- already running? (fast path)
if [ "$(http_code "$HEALTH")" = "200" ]; then
  say "==> OpenExplee is already running on port $PORT — opening your browser."
  print_link
  open_browser
  exit 0
fi

# ---------------------------------------------------------------- python
PY=""
for cand in python3.12 python3.13 python3.14 python3 python; do
  if command -v "$cand" >/dev/null 2>&1 \
     && "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    PY="$cand"
    break
  fi
done
if [ -z "$PY" ]; then
  die "Python 3.12 or newer was not found on this machine.
  Download it from https://www.python.org/downloads/ and install it
  (on Linux you can also use your package manager, e.g. 'sudo apt install python3.12 python3.12-venv'),
  then run this script again."
fi
say "==> Using $("$PY" --version 2>&1) ($PY)"

# ------------------------------------------- toolchain (OPT-IN: --with-clis)
# Skipped entirely in the default fast flow — the app does not need
# any of it to run. With --with-clis it runs here, clearly separated
# from the app setup; every step is best effort: a failure is
# recorded in the summary and setup continues. Nothing in this
# section may abort the script.
if [ "$WITH_CLIS" != "1" ]; then
  say "==> Skipping the AI CLI toolchain (the app does not need it)."
  say "    To install Node.js, Git and the AI CLIs too, run:  bash setup.sh --with-clis"
  tc_skip "AI CLI toolchain — run bash setup.sh --with-clis to install it"
else
say "==> Toolchain: Node.js, Git and AI CLI tools (best effort)…"
export PATH="$HOME/.local/bin:$PATH"

# Node.js LTS
if command -v node >/dev/null 2>&1; then
  tc_ok "Node.js LTS (already installed)"
else
  say "==> Node.js not found — trying to install Node.js LTS…"
  if command -v apt-get >/dev/null 2>&1 && command -v curl >/dev/null 2>&1 && command -v sudo >/dev/null 2>&1; then
    # NodeSource LTS on apt-based systems only.
    curl -fsSL https://deb.nodesource.com/setup_lts.x 2>/dev/null | sudo -E bash - >/dev/null 2>&1 || true
    sudo apt-get install -y nodejs >/dev/null 2>&1 || true
    hash -r 2>/dev/null || true
  fi
  if command -v node >/dev/null 2>&1; then
    tc_ok "Node.js LTS"
  else
    tc_fail "Node.js LTS" "Install Node.js LTS manually from https://nodejs.org then re-run setup.sh"
  fi
fi

# Git (warning only on failure)
if command -v git >/dev/null 2>&1; then
  tc_ok "Git (already installed)"
else
  if command -v apt-get >/dev/null 2>&1 && command -v sudo >/dev/null 2>&1; then
    sudo apt-get install -y git >/dev/null 2>&1 || true
  elif command -v brew >/dev/null 2>&1; then
    brew install git >/dev/null 2>&1 || true
  fi
  hash -r 2>/dev/null || true
  if command -v git >/dev/null 2>&1; then
    tc_ok "Git"
  else
    tc_fail "Git" "Install Git manually (e.g. 'sudo apt install git' or https://git-scm.com/downloads) then re-run setup.sh"
  fi
fi

# CLI tools via npm (skipped fast when the command already exists)
npm_cli claude   "@anthropic-ai/claude-code" "Claude Code"
npm_cli codex    "@openai/codex"             "Codex"
npm_cli opencode "opencode-ai"               "OpenCode"
npm_cli gemini   "@google/gemini-cli"        "Gemini CLI"
npm_cli kilo     "@kilocode/cli"             "Kilo Code"
npm_cli qwen     "@qwen-code/qwen-code"      "Qwen Code"
npm_cli copilot  "@github/copilot"           "Muse CLI"
npm_cli cn       "@continuedev/cli"          "Continue CLI"

# Kiro CLI — not on npm; manual install.
if command -v kiro-cli >/dev/null 2>&1; then
  tc_ok "Kiro CLI (already installed)"
else
  tc_manual "Kiro CLI" "Kiro CLI: install from https://kiro.dev"
fi

# Amazon Q — legacy/deprecated, replaced by Kiro. Never installed.
tc_skip "Amazon Q — replaced by Kiro — skipped"

# Goose — official download_cli.sh, non-interactive (CONFIGURE=false).
if command -v goose >/dev/null 2>&1; then
  tc_ok "Goose (already installed)"
else
  say "==> Installing Goose…"
  GOOSE_SH="$(mktemp 2>/dev/null || echo /tmp/goose_download_cli.sh)"
  if command -v curl >/dev/null 2>&1 \
     && curl -fsSL https://raw.githubusercontent.com/aaif-goose/goose/main/download_cli.sh -o "$GOOSE_SH" 2>/dev/null; then
    CONFIGURE=false bash "$GOOSE_SH" >/dev/null 2>&1 || true
  fi
  rm -f "$GOOSE_SH" 2>/dev/null || true
  hash -r 2>/dev/null || true
  if command -v goose >/dev/null 2>&1; then
    tc_ok "Goose"
  else
    tc_fail "Goose" "See https://goose-docs.ai for the manual install"
  fi
fi

# Antigravity CLI — official install.sh, installs the `agy` command.
if command -v agy >/dev/null 2>&1; then
  tc_ok "Antigravity CLI (already installed)"
else
  say "==> Installing Antigravity CLI…"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL https://antigravity.google/cli/install.sh 2>/dev/null | bash >/dev/null 2>&1 || true
  fi
  hash -r 2>/dev/null || true
  if command -v agy >/dev/null 2>&1; then
    tc_ok "Antigravity CLI"
  else
    tc_fail "Antigravity CLI" "Install manually from https://antigravity.google"
  fi
fi
say "==> Toolchain phase done — continuing with OpenExplee setup."
fi

# Port busy with something that is not OpenExplee?
if [ "$(http_code "http://127.0.0.1:$PORT/")" != "000" ]; then
  die "Port $PORT is already in use by another program (it answers, but it is not OpenExplee).
  Stop that program, or pick another port, e.g.:  OPENEXPLEE_PORT=8001 bash setup.sh"
fi

# ---------------------------------------------------------------- venv
VPY=".venv/bin/python"
if [ ! -x "$VPY" ]; then
  if [ -d .venv ]; then
    say "==> Existing .venv looks incomplete — recreating it."
    rm -rf .venv
  fi
  say "==> Creating virtual environment (.venv) — first run only…"
  "$PY" -m venv .venv || die "Could not create .venv.
  On Debian/Ubuntu you may need:  sudo apt install python3.12-venv
  Then run this script again."
fi

# ---------------------------------------------------------------- deps
# Stamp = sha256 of requirements.txt; skip pip entirely while it matches.
REQ_HASH="$("$VPY" -c 'import hashlib,sys; print(hashlib.sha256(open("requirements.txt","rb").read()).hexdigest())' 2>/dev/null || echo unknown)"
STAMP=".venv/.openexplee-requirements.sha256"
if [ -f "$STAMP" ] && [ "$(cat "$STAMP" 2>/dev/null)" = "$REQ_HASH" ]; then
  say "==> Dependencies already installed — skipping (fast re-run)."
else
  say "==> Installing dependencies (this can take a minute on first run)…"
  "$VPY" -m pip install --upgrade pip >/dev/null 2>&1 || true
  "$VPY" -m pip install -r requirements.txt \
    || die "Dependency installation failed — scroll up for the pip error, check your internet connection, then re-run."
  printf '%s' "$REQ_HASH" > "$STAMP"
fi

# --------------------------------------- aider (OPT-IN: --with-aider)
# Aider is NEVER installed into the app .venv. Opt-in only, into its
# own isolated .venv-aider environment. Without --with-aider it is
# skipped here; it can also be installed later from the app's
# Connect Accounts page (Install button).
if [ "$WITH_AIDER" != "1" ]; then
  say "==> Skipping Aider (isolated install: bash setup.sh --with-aider, or the in-app Install button)."
  tc_skip "Aider — isolated .venv-aider install: bash setup.sh --with-aider or the in-app Install button"
else
  say "==> Installing Aider into its isolated .venv-aider environment (best effort)…"
  if [ -x ".venv-aider/bin/aider" ]; then
    tc_ok "Aider (.venv-aider, already installed)"
  else
    if [ ! -x ".venv-aider/bin/python" ]; then
      "$PY" -m venv .venv-aider >/dev/null 2>&1 || true
    fi
    if [ -x ".venv-aider/bin/python" ]; then
      ".venv-aider/bin/python" -m pip install aider-chat >/dev/null 2>&1 || true
    fi
    if [ -x ".venv-aider/bin/aider" ]; then
      tc_ok "Aider (.venv-aider)"
    else
      tc_fail "Aider (.venv-aider)" "Re-run in a terminal: .venv-aider/bin/python -m pip install aider-chat"
    fi
  fi
fi

# ---------------------------------------------------------------- start
mkdir -p data
LOG="data/setup-server.log"
say "==> Starting OpenExplee (log: $LOG)…"
nohup "$VPY" run.py >>"$LOG" 2>&1 &
SERVER_PID=$!
cleanup() {
  if kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup INT TERM

sayn "==> Waiting for the server to come up"
UP=0
for _ in $(seq 1 60); do
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    say ""
    say "---- last lines of $LOG ----"
    tail -n 20 "$LOG" 2>/dev/null || true
    die "The server exited while starting — see the log lines above (full log: $LOG)."
  fi
  if [ "$(http_code "$HEALTH")" = "200" ]; then UP=1; break; fi
  sayn "."
  sleep 1
done
say ""
[ "$UP" = "1" ] || { tail -n 20 "$LOG" 2>/dev/null || true; \
  die "The server did not answer within 60 seconds — see $LOG."; }

print_link
open_browser
print_tc_summary
print_next_steps
say ""
say "The server is running in this window (PID $SERVER_PID)."
say "Press Ctrl+C to stop it."

wait "$SERVER_PID" 2>/dev/null
say "==> OpenExplee stopped."
