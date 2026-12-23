#!/usr/bin/env bash
# Build a Debian package that installs the overlay, launcher, and desktop entry.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")"
ARCH="${DEB_ARCH:-amd64}"
OUT_DIR="${1:-$ROOT/dist}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

PKG="poe2-price-overlay"
APP="$STAGE/usr/lib/poe2-price-overlay"

mkdir -p "$STAGE/DEBIAN" \
  "$APP" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/pixmaps" \
  "$OUT_DIR"

copy_tree() {
  local src="$1"
  local dest="$2"
  mkdir -p "$dest"
  find "$src" -type f ! -path '*/__pycache__/*' ! -name '*.pyc' -print0 |
    while IFS= read -r -d '' file; do
      rel="${file#$src/}"
      mkdir -p "$dest/$(dirname "$rel")"
      cp -a "$file" "$dest/$rel"
    done
}

cp -a "$ROOT/overlay.py" "$ROOT/overlay.pyw" "$ROOT/VERSION" "$ROOT/README.md" "$APP/"
copy_tree "$ROOT/poe2price" "$APP/poe2price"
copy_tree "$ROOT/assets" "$APP/assets"
copy_tree "$ROOT/samples" "$APP/samples"
chmod +x "$APP/overlay.py"

install -m 755 "$ROOT/packaging/linux/poe2-overlay" "$STAGE/usr/bin/poe2-overlay"
install -m 644 "$ROOT/packaging/linux/poe2-price-overlay.desktop" \
  "$STAGE/usr/share/applications/poe2-price-overlay.desktop"
install -m 644 "$ROOT/assets/tray-icon.png" "$STAGE/usr/share/pixmaps/poe2-price-overlay.png"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: games
Priority: optional
Architecture: $ARCH
Depends: python3, python3-tk
Recommends: python3-pil, xclip
Maintainer: PoE2 price overlay
Description: Path of Exile 2 price overlay
 Desktop overlay that shows the poe.ninja price of a Path of Exile 2 item.
EOF

find "$STAGE" -type d -exec chmod 755 {} +
find "$STAGE/usr" -type f -exec chmod a+r {} +
chmod 755 "$STAGE/usr/bin/poe2-overlay" "$APP/overlay.py"
chmod 644 "$STAGE/DEBIAN/control"

DEB="$OUT_DIR/${PKG}_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$DEB"
echo "Wrote $DEB"
