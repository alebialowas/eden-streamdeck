import plistlib
from pathlib import Path

info = {
    'CFBundleName': 'Eden Deck', 'CFBundleDisplayName': 'Eden Deck',
    'CFBundleIdentifier': 'com.alebialowas.edendeck.app',
    'CFBundleExecutable': 'EdenDeck', 'CFBundlePackageType': 'APPL',
    'CFBundleShortVersionString': '1.3.0', 'CFBundleVersion': '3',
    'LSMinimumSystemVersion': '15.2', 'NSHighResolutionCapable': True,
    'CFBundleIconFile': 'EdenDeck',
    'NSScreenCaptureUsageDescription': 'Lê somente a área escolhida para selecionar o perfil do Stream Deck correspondente ao exame.',
    'NSPrincipalClass': 'NSApplication',
}
Path('dist/Eden Deck.app/Contents/Info.plist').write_bytes(plistlib.dumps(info))

