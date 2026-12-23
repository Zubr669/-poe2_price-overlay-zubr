#!/usr/bin/env bash
# Cross-build the windowed Windows launcher. Requires MinGW-w64.
set -euo pipefail
cd "$(dirname "$0")"
compiler="${MINGW_CC:-x86_64-w64-mingw32-gcc}"
if ! command -v "$compiler" >/dev/null 2>&1; then
  echo "MinGW compiler not found: $compiler" >&2
  exit 1
fi
"$compiler" -O2 -municode -mwindows -o Poe2PriceOverlay.exe windows/launcher.c -lshell32 -luser32
echo "Wrote Poe2PriceOverlay.exe"
