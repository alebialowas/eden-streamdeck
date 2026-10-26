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

    def add_mobile(self, seed=True):
        # Synthetic model fixture, not a claim about Elgato's on-disk identifier.
        self.mobile_device = {'Model': 'synthetic-mobile-model', 'UUID': 'mobile-device'}
        manifest_path = self.plugin / 'manifest.json'
        manifest = json.loads(manifest_path.read_text())
        manifest['Profiles'] += [{'Name': 'profiles/mobile-abdome', 'DeviceType': 3},
                                 {'Name': 'profiles/mobile-bacia', 'DeviceType': 3}]
        manifest_path.write_text(json.dumps(manifest))
        if seed:
            target = self.destination / 'MOBILE-NATIVE.sdProfile'
            target.mkdir()
            (target / 'manifest.json').write_text(json.dumps({'Device': self.mobile_device,
                'InstalledByPluginUUID': install_profiles.PLUGIN_ID, 'PreconfiguredName': 'profiles/mobile-abdome'}))
        with zipfile.ZipFile(self.archive) as source, zipfile.ZipFile(self.plugin / 'profiles/mobile-bacia.streamDeckProfile', 'w') as out:
            for name in source.namelist():
                data = source.read(name)
                if name == 'NEW.sdProfile/manifest.json':
                    metadata = json.loads(data)
                    metadata['Device'] = {'Model': self.mobile_device['Model'], 'UUID': ''}
                    data = json.dumps(metadata).encode()
                out.writestr(name.replace('NEW.sdProfile/', 'MOBILE-NEW.sdProfile/'), data)

    def test_native_association_per_family(self):
        self.add_mobile()
        prepared = install_profiles.prepare_missing(self.plugin, self.destination)
        self.assertEqual(len(prepared), 2)
        devices = {name: json.loads(files[root + '/manifest.json'])['Device'] for root, name, files in prepared}
        self.assertEqual(devices['profiles/bacia'], self.device)
        self.assertEqual(devices['profiles/mobile-bacia'], self.mobile_device)
        self.assertEqual((self.destination / 'NATIVE.sdProfile/manifest.json').read_text(), self.original)

    def test_mobile_needs_its_own_native_import(self):
        self.add_mobile(seed=False)
        prepared = install_profiles.prepare_missing(self.plugin, self.destination)
        self.assertEqual([name for _, name, _ in prepared], ['profiles/bacia'])

    def test_mobile_only_does_not_fill_physical_family(self):
        self.add_mobile()
        (self.destination / 'NATIVE.sdProfile/manifest.json').unlink()
        prepared = install_profiles.prepare_missing(self.plugin, self.destination)
        self.assertEqual([name for _, name, _ in prepared], ['profiles/mobile-bacia'])

    def test_same_family_multiple_devices_rejected(self):
        self.add_mobile()
        extra = self.destination / 'MOBILE-OTHER.sdProfile'
        extra.mkdir()
        (extra / 'manifest.json').write_text(json.dumps({'Device': {**self.mobile_device, 'UUID': 'second-phone'},
            'InstalledByPluginUUID': install_profiles.PLUGIN_ID, 'PreconfiguredName': 'profiles/mobile-bacia'}))
        with self.assertRaisesRegex(ValueError, 'mesmo tipo'):
            install_profiles.prepare_missing(self.plugin, self.destination)

    def test_mobile_model_mismatch_rejected(self):
        self.add_mobile()
        native = self.destination / 'MOBILE-NATIVE.sdProfile/manifest.json'
        metadata = json.loads(native.read_text())
        metadata['Device']['Model'] = 'another-synthetic-model'
        native.write_text(json.dumps(metadata))
        with self.assertRaisesRegex(ValueError, 'modelo'):
            install_profiles.prepare_missing(self.plugin, self.destination)

    def test_mobile_generation_alias_uses_native_model(self):
        self.add_mobile()
        native = self.destination / 'MOBILE-NATIVE.sdProfile/manifest.json'
        metadata = json.loads(native.read_text())
        metadata['Device']['Model'] = 'VSD2/WiFi'
        native.write_text(json.dumps(metadata))
        archive = self.plugin / 'profiles/mobile-bacia.streamDeckProfile'
        with zipfile.ZipFile(archive) as z:
            files = {name: z.read(name) for name in z.namelist()}
        metadata = json.loads(files['MOBILE-NEW.sdProfile/manifest.json'])
        metadata['Device']['Model'] = 'VSD/WiFi'
        files['MOBILE-NEW.sdProfile/manifest.json'] = json.dumps(metadata).encode()
        with zipfile.ZipFile(archive, 'w') as z:
            for name, data in files.items():
                z.writestr(name, data)
        prepared = install_profiles.prepare_missing(self.plugin, self.destination)
        root, _, files = next(item for item in prepared if item[1] == 'profiles/mobile-bacia')
        self.assertEqual(json.loads(files[root + '/manifest.json'])['Device'],
                         {'Model': 'VSD2/WiFi', 'UUID': 'mobile-device'})


if __name__ == '__main__':
    unittest.main()

