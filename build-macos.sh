#!/usr/bin/env bash
# ./build-macos.sh              build build/macos/Diagramma.app and build/macos/Diagramma-<version>-<arch>.dmg
# ./build-macos.sh --install    also copy the app into /Applications (replacing an older copy)
# Needs: uv, npm, and the macOS tools qlmanage, sips, iconutil, hdiutil, codesign.
set -euo pipefail
cd "$(dirname "$0")"
[ "$(uname)" = "Darwin" ] || { echo "macOS only" >&2; exit 1; }

OUT="$PWD/build/macos"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' backend/pyproject.toml | head -1)"
ARCH="$(uname -m)"
DMG="$OUT/Diagramma-$VERSION-$ARCH.dmg"
rm -rf "$OUT" && mkdir -p "$OUT"

echo "==> frontend"
(cd frontend && { [ -d node_modules ] || npm ci; } && npm run build)

echo "==> icon"
ICONSET="$OUT/Diagramma.iconset"
mkdir "$ICONSET"
qlmanage -t -s 1024 -o "$OUT" frontend/public/favicon.svg >/dev/null 2>&1
for size in 16 32 128 256 512; do
  sips -z $size $size "$OUT/favicon.svg.png" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  sips -z $((size * 2)) $((size * 2)) "$OUT/favicon.svg.png" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o backend/packaging/Diagramma.icns

echo "==> app"
(cd backend && DIAGRAMMA_VERSION="$VERSION" uv run --group package pyinstaller packaging/diagramma.spec \
  --noconfirm --distpath "$OUT/dist" --workpath "$OUT/work")
APP="$OUT/dist/Diagramma.app"
codesign --force --deep --sign - "$APP"

echo "==> dmg"
STAGE="$OUT/dmg"
mkdir "$STAGE"
ditto "$APP" "$STAGE/Diagramma.app"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "Diagramma" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null

if [ "${1:-}" = "--install" ]; then
  echo "==> install to /Applications"
  rm -rf /Applications/Diagramma.app
  ditto "$APP" /Applications/Diagramma.app
fi
echo "App: $APP"
echo "DMG: $DMG"
