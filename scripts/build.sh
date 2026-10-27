#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build/cache dist
if [ ! -f .local/prepared/rules.json ]; then
  echo "Prepare explicitamente os perfis com snapshot_current.py ou prepare_profiles.py." >&2
  exit 1
fi
APP='dist/Eden Deck.app'
PLUGIN='dist/com.alebialowas.edendeck.sdPlugin'
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$PLUGIN/images"
APP_BINARIES=()
BRIDGE_BINARIES=()
for arch in ${EDEN_ARCHS:-$(uname -m)}; do
  case "$arch" in arm64|x86_64) ;; *) echo "Arquitetura inválida: $arch" >&2; exit 1 ;; esac
  swiftc -swift-version 5 -O -target "$arch-apple-macosx15.2" -module-cache-path .build/cache \
    Sources/Shared/Models.swift Sources/Shared/Matcher.swift Sources/EdenDeck/*.swift \
    -o ".build/EdenDeck-$arch"
  swiftc -swift-version 5 -O -target "$arch-apple-macosx15.2" -module-cache-path .build/cache \
    Sources/Shared/Models.swift Sources/EdenBridge/main.swift -o ".build/EdenBridge-$arch"
  APP_BINARIES+=(".build/EdenDeck-$arch")
  BRIDGE_BINARIES+=(".build/EdenBridge-$arch")
done
lipo -create "${APP_BINARIES[@]}" -output "$APP/Contents/MacOS/EdenDeck"
lipo -create "${BRIDGE_BINARIES[@]}" -output "$PLUGIN/EdenBridge"
cp .local/prepared/rules.json "$APP/Contents/Resources/rules.json"
cp .local/prepared/com.alebialowas.edendeck.sdPlugin/manifest.json "$PLUGIN/manifest.json"
ditto .local/prepared/com.alebialowas.edendeck.sdPlugin/profiles "$PLUGIN/profiles"
python3 scripts/prepare_mobile_profiles.py "$PLUGIN"
python3 scripts/bundle_metadata.py
swiftc -swift-version 5 -module-cache-path .build/cache scripts/make_icons.swift -o .build/make-icons
.build/make-icons
python3 scripts/make_icns.py .build/EdenDeck.iconset "$APP/Contents/Resources/EdenDeck.icns"
codesign --force --sign - --identifier com.alebialowas.edendeck.bridge "$PLUGIN/EdenBridge"
codesign --force --sign - --identifier com.alebialowas.edendeck.app "$APP"
codesign --verify --deep --strict "$APP"
python3 scripts/package_plugin.py
printf 'Build concluído: dist/Eden Deck.app e plugin local.\n'

