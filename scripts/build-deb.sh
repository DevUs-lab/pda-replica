#!/bin/sh
# Build a Debian/Ubuntu .deb package for LinkBridge.
#
# Run on Debian/Ubuntu (needs dpkg-deb):
#   bash scripts/build-deb.sh
#
# Output: dist/linkbridge_<version>_all.deb

set -eu

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT"

VERSION="$(sed -n 's/^version = "\([^"]*\)"/\1/p' pyproject.toml | head -n 1)"
[ -n "$VERSION" ] || { echo "error: cannot read version from pyproject.toml" >&2; exit 1; }

command -v dpkg-deb >/dev/null 2>&1 || {
    echo "error: dpkg-deb is required (sudo apt install dpkg-dev)" >&2
    exit 1
}

PKG="linkbridge"
BUILD="build/deb"
STAGE="$BUILD/${PKG}_${VERSION}_all"
DOCS="$STAGE/usr/share/doc/$PKG"

rm -rf "$BUILD"
mkdir -p \
    "$STAGE/DEBIAN" \
    "$STAGE/usr/bin" \
    "$STAGE/usr/lib/$PKG" \
    "$STAGE/usr/share/applications" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps" \
    "$DOCS"

# Python package and assets.
cp -R "$ROOT/linkbridge" "$STAGE/usr/lib/$PKG/linkbridge"
find "$STAGE/usr/lib/$PKG" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true

# Launcher.
cat > "$STAGE/usr/bin/linkbridge" <<'EOF'
#!/usr/bin/python3
# LinkBridge launcher
import sys

sys.path.insert(0, "/usr/lib/linkbridge")
from linkbridge.cli import main

raise SystemExit(main())
EOF
chmod 755 "$STAGE/usr/bin/linkbridge"

# Desktop entry and icons.
install -m 644 "$ROOT/packaging/linkbridge.desktop" \
    "$STAGE/usr/share/applications/linkbridge.desktop"
install -m 644 "$ROOT/packaging/linkbridge.svg" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps/linkbridge.svg"

for size in 16 24 32 48 64 128 256 512; do
    icon="$ROOT/linkbridge/assets/linkbridge-${size}.png"
    [ -f "$icon" ] || continue
    mkdir -p "$STAGE/usr/share/icons/hicolor/${size}x${size}/apps"
    install -m 644 "$icon" \
        "$STAGE/usr/share/icons/hicolor/${size}x${size}/apps/linkbridge.png"
done

# Documentation.
install -m 644 "$ROOT/README.md" "$DOCS/README.md"
install -m 644 "$ROOT/LICENSE" "$DOCS/LICENSE"
install -m 644 "$ROOT/THIRD_PARTY_NOTICES.md" "$DOCS/THIRD_PARTY_NOTICES.md"

{
    echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
    echo "Upstream-Name: linkbridge"
    echo "Source: https://github.com/DevUs-lab/pda-replica"
    echo ""
    echo "Files: *"
    echo "Copyright: 2026 DevUsPK (Umair Saeed)"
    echo "License: MIT"
    sed 's/^/ /' "$ROOT/LICENSE"
} > "$DOCS/copyright"

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
exit 0
EOF

cat > "$STAGE/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"

INSTALLED_SIZE="$(du -sk "$STAGE" | cut -f1)"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-tk
Recommends: adb
Installed-Size: $INSTALLED_SIZE
Maintainer: DevUsPK <umairdevus@gmail.com>
Homepage: https://github.com/DevUs-lab/pda-replica
Description: Share your phone's internet with your Linux computer
 LinkBridge connects to the tethering proxy exposed by a compatible
 Android phone app over USB (adb) or Wi-Fi. It provides local HTTP and
 SOCKS proxies for browsers and command-line tools.
 .
 This package contains the graphical and command-line applications.
EOF

mkdir -p dist
OUTPUT="dist/${PKG}_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$OUTPUT"
echo "Built $OUTPUT"
