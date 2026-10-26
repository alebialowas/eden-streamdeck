#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build/cache
swiftc -swift-version 5 -module-cache-path .build/cache Sources/EdenInstaller/Installation.swift tests/InstallerTests.swift -o .build/installer-tests
.build/installer-tests
python3 -m unittest discover -s tests -p 'test_snapshot.py' -v
python3 -m unittest discover -s tests -p 'test_prepare_from_installer.py' -v
python3 -m unittest discover -s tests -p 'test_profiles.py' -v
python3 -m unittest discover -s tests -p 'test_mobile_profiles.py' -v
python3 -m unittest discover -s tests -p 'test_install_profiles.py' -v
swiftc -swift-version 5 -module-cache-path .build/cache Sources/Shared/Models.swift Sources/Shared/Matcher.swift tests/MatcherTests.swift -o .build/matcher-tests
.build/matcher-tests
swiftc -swift-version 5 -target "$(uname -m)-apple-macosx15.2" -module-cache-path .build/cache Sources/Shared/Models.swift Sources/Shared/Matcher.swift Sources/EdenDeck/ScreenReader.swift tests/OCRTests.swift -o .build/ocr-tests
.build/ocr-tests
swiftc -D TESTING -swift-version 5 -module-cache-path .build/cache Sources/Shared/Models.swift Sources/EdenBridge/main.swift -o .build/bridge-test
python3 -m unittest discover -s tests -p 'test_bridge.py' -v

