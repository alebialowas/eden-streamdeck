#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build/cache dist
if [ ! -f .local/prepared/rules.json ]; then
  python3 scripts/prepare_profiles.py
fi
APP='dist/Eden Deck.app'
PLUGIN='dist/com.alebialowas.edendeck.sdPlugin'
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$PLUGIN/images"
swiftc -swift-version 5 -O -target "$(uname -m)-apple-macosx15.2" -module-cache-path .build/cache \
  Sources/Shared/Models.swift Sources/Shared/Matcher.swift Sources/EdenDeck/*.swift \
  -o "$APP/Contents/MacOS/EdenDeck"
swiftc -swift-version 5 -O -target "$(uname -m)-apple-macosx15.2" -module-cache-path .build/cache \
  Sources/Shared/Models.swift Sources/EdenBridge/main.swift -o "$PLUGIN/EdenBridge"
cp .local/prepared/rules.json "$APP/Contents/Resources/rules.json"
cp .local/prepared/com.alebialowas.edendeck.sdPlugin/manifest.json "$PLUGIN/manifest.json"
ditto .local/prepared/com.alebialowas.edendeck.sdPlugin/profiles "$PLUGIN/profiles"
python3 scripts/bundle_metadata.py
swiftc -swift-version 5 -module-cache-path .build/cache scripts/make_icons.swift -o .build/make-icons
.build/make-icons
iconutil -c icns .build/EdenDeck.iconset -o "$APP/Contents/Resources/EdenDeck.icns"
codesign --force --sign - --identifier com.alebialowas.edendeck.bridge "$PLUGIN/EdenBridge"
codesign --force --sign - --identifier com.alebialowas.edendeck.app "$APP"
codesign --verify --deep --strict "$APP"
python3 scripts/package_plugin.py
printf 'Build concluído: dist/Eden Deck.app e plugin local.\n'
