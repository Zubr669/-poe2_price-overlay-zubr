#!/usr/bin/env bash
# Build the Windows setup exe. Requires NSIS and a Windows Python runtime to bundle.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")"
OUT_DIR="${1:-$ROOT/dist}"
RUNTIME="${PYTHON_RUNTIME:-}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

if [[ -z "$RUNTIME" ]]; then
  echo "Set PYTHON_RUNTIME to a Windows Python folder that contains pythonw.exe." >&2
  exit 1
fi
if [[ ! -f "$RUNTIME/pythonw.exe" ]]; then
  echo "pythonw.exe was not found in $RUNTIME" >&2
  exit 1
fi
if ! command -v makensis >/dev/null 2>&1; then
  echo "makensis was not found. Install NSIS to build the Windows setup." >&2
  exit 1
fi

mkdir -p "$STAGE/runtime" "$STAGE/assets" "$STAGE/samples" "$STAGE/poe2price" "$OUT_DIR"
cp -a "$ROOT/overlay.py" "$ROOT/overlay.pyw" "$ROOT/VERSION" "$ROOT/README.md" "$STAGE/"
cp -a "$ROOT/assets/." "$STAGE/assets/"
cp -a "$ROOT/samples/." "$STAGE/samples/"
find "$ROOT/poe2price" -type f ! -path '*/__pycache__/*' ! -name '*.pyc' -print0 |
  while IFS= read -r -d '' file; do
    rel="${file#$ROOT/poe2price/}"
    mkdir -p "$STAGE/poe2price/$(dirname "$rel")"
    cp -a "$file" "$STAGE/poe2price/$rel"
  done

# Bundle the runtime, skipping caches and debug symbols.
find "$RUNTIME" -type f ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pdb' -print0 |
  while IFS= read -r -d '' file; do
    rel="${file#$RUNTIME/}"
    mkdir -p "$STAGE/runtime/$(dirname "$rel")"
    cp -a "$file" "$STAGE/runtime/$rel"
  done

OUTFILE="$OUT_DIR/Poe2PriceOverlay-${VERSION}-Setup.exe"
makensis -V2 \
  -DOUTFILE="$OUTFILE" \
  -DPAYLOAD="$STAGE" \
  -DVERSION="$VERSION" \
  "$ROOT/packaging/windows/overlay-setup.nsi"
echo "Wrote $OUTFILE"
