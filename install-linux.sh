#!/usr/bin/env bash
# Install the overlay and a launcher for the current user, or under --prefix.
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix)
      PREFIX="$2"
      shift 2
      ;;
    --prefix=*)
      PREFIX="${1#--prefix=}"
      shift
      ;;
    -h|--help)
      echo "Usage: ./install-linux.sh [--prefix DIR]"
      echo "Installs the overlay under DIR/share/poe2-price-overlay and a launcher at DIR/bin/poe2-overlay."
      echo "DIR defaults to \$HOME/.local."
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

APP="$PREFIX/share/poe2-price-overlay"
BIN="$PREFIX/bin"
DESKTOP_DIR="$PREFIX/share/applications"
LAUNCHER="$BIN/poe2-overlay"
DESKTOP="$DESKTOP_DIR/poe2-price-overlay.desktop"

mkdir -p "$APP" "$BIN" "$DESKTOP_DIR"

copy_file() {
  local name="$1"
  if [[ -f "$SRC/$name" ]]; then
    cp -a "$SRC/$name" "$APP/$name"
  fi
}

copy_file overlay.py
copy_file overlay.pyw
copy_file VERSION
copy_file README.md
copy_file start.sh
copy_file start.bat
copy_file install-linux.sh
copy_file Poe2PriceOverlay.exe
copy_file build-windows-exe.sh

if [[ -d "$SRC/assets" ]]; then
  mkdir -p "$APP/assets"
  cp -a "$SRC/assets/." "$APP/assets/"
fi
if [[ -d "$SRC/samples" ]]; then
  mkdir -p "$APP/samples"
  cp -a "$SRC/samples/." "$APP/samples/"
fi
if [[ -d "$SRC/poe2price" ]]; then
  mkdir -p "$APP/poe2price"
  find "$SRC/poe2price" -type f ! -path '*/__pycache__/*' ! -name '*.pyc' -print0 |
    while IFS= read -r -d '' file; do
      rel="${file#$SRC/}"
      mkdir -p "$APP/$(dirname "$rel")"
      cp -a "$file" "$APP/$rel"
    done
fi
if [[ -d "$SRC/windows" ]]; then
  mkdir -p "$APP/windows"
  cp -a "$SRC/windows/." "$APP/windows/"
fi

chmod +x "$APP/overlay.py" "$APP/start.sh" "$APP/install-linux.sh" 2>/dev/null || true

cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
set -euo pipefail
cd "$APP"
exec python3 "$APP/overlay.py" "\$@"
EOF
chmod +x "$LAUNCHER"

ICON="$APP/assets/tray-icon.png"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=PoE2 price overlay
Comment=Show the poe.ninja price of a Path of Exile 2 item
Exec=$LAUNCHER
Icon=$ICON
Terminal=false
Categories=Game;
EOF

version="unknown"
if [[ -f "$APP/VERSION" ]]; then
  version="$(tr -d '[:space:]' < "$APP/VERSION")"
fi

echo "Installed overlay $version"
echo "Files: $APP"
echo "Launcher: $LAUNCHER"
echo "Desktop entry: $DESKTOP"
