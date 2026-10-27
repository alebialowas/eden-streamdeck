"""Generate synthetic build inputs only; never reads the user's Stream Deck data."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from prepare_profiles import prepare, write, PAGE

with tempfile.TemporaryDirectory() as temp:
    source = Path(temp) / 'synthetic.sdProfile'
    write(source / 'manifest.json', {
        'Name': 'Eden', 'Version': '3.0', 'Device': {'Model': '20GBA9901', 'UUID': ''},
        'Pages': {'Default': 'root', 'Pages': ['root']}})
    write(source / 'Profiles/ROOT/manifest.json', {'Controllers': [{'Type': 'Keypad', 'Actions': {
        '0,0': {'UUID': 'com.elgato.streamdeck.system.text', 'States': [{'Title': 'Abdome'}], 'Settings': {'text': 'SYNTHETIC TEST ONLY'}},
        '4,2': {'UUID': PAGE + 'previous', 'Settings': {}, 'States': []}
    }}]})
    output = ROOT / '.local/prepared'
    if output.exists():
        raise SystemExit('Refusing to overwrite existing prepared profiles.')
    prepare(source, output, backup=False)
    # The optional real-profile test is specifically for the personal 30-profile set.
    (output / 'report.json').unlink()
