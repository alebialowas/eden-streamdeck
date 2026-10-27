import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import prepare_from_installer as recovery
from prepare_profiles import prepare, write, PAGE
from package_installer import extract_profiles


class RecoveryTests(unittest.TestCase):
    def fixture(self, base, bad_integrity=False, extra_payload=False):
        source = base / 'source.sdProfile'
        write(source / 'manifest.json', {'Name': 'Eden', 'Version': '3.0', 'Device': {'Model': '20GBA9901', 'UUID': ''}, 'Pages': {'Default': 'root', 'Pages': ['root']}})
        write(source / 'Profiles/ROOT/manifest.json', {'Controllers': [{'Type': 'Keypad', 'Actions': {
            '0,0': {'UUID': 'com.elgato.streamdeck.system.text', 'States': [{'Title': 'Abdome'}], 'Settings': {'text': 'SYNTHETIC'}},
            '4,2': {'UUID': PAGE + 'previous', 'Settings': {}, 'States': []}}}]})
        prepared = base / 'input'
        prepare(source, prepared, backup=False)
        payload = base / 'zip/Install.app/Contents/Resources/Payload'
        payload.mkdir(parents=True)
        import shutil
        shutil.copytree(prepared / recovery.PLUGIN, payload / recovery.PLUGIN)
        rules = json.loads((prepared / 'rules.json').read_text())
        write(payload / 'Eden Deck.app/Contents/Resources/rules.json', rules)
        executable = payload / 'Eden Deck.app/Contents/MacOS/EdenDeck'
        executable.parent.mkdir(parents=True)
        executable.write_text('#!/bin/sh\nexit 99\n')
        executable.chmod(0o755)
        index = extract_profiles(payload / recovery.PLUGIN, payload / 'Profiles')
        write(payload / 'profile-index.json', index)
        write(payload / 'settings.json', {'version': 1, 'interval': 1.5, 'confirmations': 2, 'threshold': .86, 'rules': rules, 'deviceID': 'source', 'region': {'x': 1}})
        write(payload / 'initial-profile.json', {'profile': rules[0]['profile'], 'autoActivate': False, 'name': 'Abdome'})
        original = payload / 'OriginalProfiles/ORIGINAL.sdProfile'
        shutil.copytree(payload / 'Profiles' / next(iter(index.values())), original)
        metadata = json.loads((original / 'manifest.json').read_text())
        metadata['Name'] = 'Eden'
        write(original / 'manifest.json', metadata)
        write(payload / 'original-profile-index.json', {'profiles/eden-original': original.name})
        integrity = {p.relative_to(payload).as_posix(): recovery.sha256(p) for p in payload.rglob('*') if p.is_file()}
        if bad_integrity:
            integrity[next(iter(integrity))] = '0' * 64
        write(payload / 'integrity.json', integrity)
        if extra_payload:
            write(base / 'zip/Other/Payload/file.json', {})
        archive = base / 'installer.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            for path in (base / 'zip').rglob('*'):
                if path.is_file():
                    z.write(path, path.relative_to(base / 'zip'))
        return archive, prepared

    def test_verified_data_only_recovery_and_original_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive, original = self.fixture(base)
            output = base / 'output'
            self.assertEqual(recovery.recover(archive, output, recovery.sha256(archive)), 1)
            self.assertEqual((output / 'rules.json').read_bytes(), (original / 'rules.json').read_bytes())
            self.assertEqual((output / recovery.PLUGIN / 'profiles/abdome.streamDeckProfile').read_bytes(), (original / recovery.PLUGIN / 'profiles/abdome.streamDeckProfile').read_bytes())
            self.assertFalse(list(output.rglob('EdenDeck')))
            settings = json.loads((output / 'settings.json').read_text())
            self.assertNotIn('region', settings)
            self.assertEqual(settings['deviceID'], '')
            index = extract_profiles(output / 'original-profile', base / 'check-original')
            self.assertEqual(set(index), {'profiles/eden-original'})
            with self.assertRaises(ValueError):
                recovery.recover(archive, output, recovery.sha256(archive))
            self.assertEqual(output.stat().st_mode & 0o777, 0o700)

    def test_wrong_hash_integrity_or_duplicate_payload_rejected(self):
        for options in ({}, {'bad_integrity': True}, {'extra_payload': True}):
            with self.subTest(options=options), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                archive, _ = self.fixture(base, **options)
                expected = recovery.sha256(archive) if options else '0' * 64
                with self.assertRaises(ValueError):
                    recovery.recover(archive, base / 'output', expected)
                self.assertFalse((base / 'output').exists())

    def test_traversal_symlink_and_case_collision_rejected(self):
        for kind in ('traversal', 'symlink', 'collision'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                archive = base / 'bad.zip'
                with zipfile.ZipFile(archive, 'w') as z:
                    if kind == 'traversal':
                        z.writestr('../escaped', 'bad')
                    elif kind == 'symlink':
                        info = zipfile.ZipInfo('link'); info.external_attr = 0o120777 << 16
                        z.writestr(info, '../escaped')
                    else:
                        z.writestr('File', 'one'); z.writestr('file', 'two')
                with self.assertRaises(ValueError):
                    recovery.recover(archive, base / 'output', recovery.sha256(archive))
                self.assertFalse((base / 'escaped').exists())
                self.assertFalse((base / 'output').exists())


if __name__ == '__main__':
    unittest.main()
