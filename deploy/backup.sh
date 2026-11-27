#!/usr/bin/env bash
# Back up the OpenExplee data dir (SQLite DB + secret key + attachments)
# into a timestamped tarball under ./backups/.
set -euo pipefail

cd "$(dirname "$0")/.."
DATA_DIR="${OPENEXPLEE_DATA_DIR:-./data}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_DIR="./backups"
OUT="$OUT_DIR/openexplee-backup-$STAMP.tar.gz"

if [ ! -d "$DATA_DIR" ]; then
  echo "ERROR: data dir '$DATA_DIR' not found — nothing to back up." >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
tar -czf "$OUT" -C "$(dirname "$DATA_DIR")" "$(basename "$DATA_DIR")"
echo "Backup written: $OUT"
