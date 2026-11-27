#!/usr/bin/env bash
# Restore an OpenExplee backup created by backup.sh.
# Usage: deploy/restore.sh backups/openexplee-backup-YYYYMMDD-HHMMSS.tar.gz
# WARNING: this REPLACES the current data dir. The app must be stopped first.
set -euo pipefail

cd "$(dirname "$0")/.."
ARCHIVE="${1:-}"
DATA_DIR="${OPENEXPLEE_DATA_DIR:-./data}"

if [ -z "$ARCHIVE" ] || [ ! -f "$ARCHIVE" ]; then
  echo "Usage: $0 <backup.tar.gz>" >&2
  exit 1
fi

echo "This will REPLACE the current data dir ($DATA_DIR) with the contents of:"
echo "  $ARCHIVE"
read -r -p "Type 'yes' to continue: " CONFIRM
if [ "$CONFIRM" != "yes" ]; then
  echo "Aborted — nothing changed."
  exit 0
fi

if [ -d "$DATA_DIR" ]; then
  SAFETY="./backups/pre-restore-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$SAFETY"
  cp -a "$DATA_DIR/." "$SAFETY/" 2>/dev/null || true
  echo "Current data copied to $SAFETY (safety net)."
  rm -rf "$DATA_DIR"
fi

mkdir -p "$(dirname "$DATA_DIR")"
tar -xzf "$ARCHIVE" -C "$(dirname "$DATA_DIR")"
echo "Restored. Start the app (python run.py / docker compose up -d) and log in."
