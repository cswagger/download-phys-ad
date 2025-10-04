#!/usr/bin/env bash
set -euo pipefail

# Default paths (edit if needed)
SRC="/tmp2/b11902027/Phys-AD"
DEST="/tmp2/b11902027/Phys-AD-data"
PATTERN='Phys_AD_Data_part_*.zip'

# Resolve directory of this script and locate unzip_merge.py next to it
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$SCRIPT_DIR/unzip_merge.py"

if [[ ! -f "$PY" ]]; then
  echo "Error: unzip_merge.py not found at $PY" >&2
  exit 1
fi

mkdir -p "$DEST"

python "$PY"   --src "$SRC"   --dest "$DEST"   --pattern "$PATTERN"   --policy skip   --strip-single-root   --strip-leading-matching '^Phys_AD_Data_part_.*$'
