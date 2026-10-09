import importlib.util
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import install_profiles


class InstallProfilesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plugin = self.root / 'plugin'
        self.plugin.mkdir()
        (self.plugin / 'profiles').mkdir()
        self.destination = self.root / 'ProfilesV3'
        self.destination.mkdir()
        self.device = {'Model': '20GBA9901', 'UUID': 'fixture-device'}
        existing = self.destination / 'NATIVE.sdProfile'
        existing.mkdir()
        self.original = json.dumps({'Name': 'Eden · Abdome', 'Device': self.device,
                                    'InstalledByPluginUUID': install_profiles.PLUGIN_ID,
                                    'PreconfiguredName': 'profiles/abdome', 'ReadOnly': False})
        (existing / 'manifest.json').write_text(self.original)
        (self.plugin / 'manifest.json').write_text(json.dumps({'UUID': install_profiles.PLUGIN_ID,
            'Profiles': [{'Name': 'profiles/abdome'}, {'Name': 'profiles/bacia'}]}))
        self.archive = self.plugin / 'profiles/bacia.streamDeckProfile'
        with zipfile.ZipFile(self.archive, 'w') as z:
            z.writestr('NEW.sdProfile/manifest.json', json.dumps({'Device': {'Model': '20GBA9901', 'UUID': ''},
                'Name': 'Eden · Bacia', 'Version': '3.0', 'Pages': {'Default': 'default', 'Current': 'root', 'Pages': ['root']}}))
            for name in ['ROOT', 'DEFAULT']:
                z.writestr(f'NEW.sdProfile/Profiles/{name}/manifest.json', json.dumps({'Controllers': [{'Actions': {}}]}))

    def test_use_native_device_and_association_without_overwriting(self):
        prepared = install_profiles.prepare_missing(self.plugin, self.destination)
        self.assertEqual(len(prepared), 1)
        root, name, files = prepared[0]
        self.assertEqual(name, 'profiles/bacia')
        data = json.loads(files[root + '/manifest.json'])
        self.assertEqual(data['Device'], self.device)
        self.assertEqual(data['InstalledByPluginUUID'], install_profiles.PLUGIN_ID)
        self.assertEqual(data['PreconfiguredName'], name)
        self.assertFalse(data['ReadOnly'])
        self.assertEqual((self.destination / 'NATIVE.sdProfile/manifest.json').read_text(), self.original)
        self.assertFalse((self.destination / root).exists())

    def test_path_traversal_rejected(self):
        with zipfile.ZipFile(self.archive, 'a') as z:
            z.writestr('NEW.sdProfile/../../outside', 'unexpected')
        with self.assertRaisesRegex(ValueError, 'Caminho inválido'):
            install_profiles.prepare_missing(self.plugin, self.destination)

    def test_destination_collision_rejected(self):
        (self.destination / 'NEW.sdProfile').mkdir()
        with self.assertRaisesRegex(ValueError, 'destino já existe'):
            install_profiles.prepare_missing(self.plugin, self.destination)

    def test_native_import_required(self):
        empty = self.root / 'Empty'
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, 'Importe primeiro'):
            install_profiles.prepare_missing(self.plugin, empty)


if __name__ == '__main__':
    unittest.main()
