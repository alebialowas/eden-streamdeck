import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('mobile', ROOT / 'scripts/prepare_mobile_profiles.py')
mobile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mobile)


class MobileProfileTests(unittest.TestCase):
    def fixture(self, plugin, slot='4,2', model='20GBA9901', marker=True):
        (plugin / 'profiles').mkdir(parents=True)
        manifest = {'UUID': mobile.PLUGIN, 'Profiles': [{'Name': 'profiles/abdome', 'DeviceType': 0,
                    'Readonly': False, 'AutoInstall': True, 'DontAutoSwitchWhenInstalled': True}]}
        (plugin / 'manifest.json').write_text(json.dumps(manifest))
        self.text = {'UUID': 'com.elgato.streamdeck.system.text', 'Settings': {'text': 'Modelo sintético'}, 'States': [{'Image': 'Images/a.png'}]}
        self.hotkey = {'UUID': 'com.elgato.streamdeck.system.hotkey', 'Settings': {'Hotkeys': [{'NativeCode': -1, 'VKeyCode': -1}]}}
        actions = {slot: self.text, '0,0': {'UUID': 'com.elgato.streamdeck.profile.openchild', 'Settings': {'ProfileUUID': 'CHILD'}}}
        if marker:
            actions['1,0'] = {'UUID': mobile.PLUGIN + '.control', 'Settings': {'profile': 'abdome'}}
        data = {'A.sdProfile/manifest.json': {'Name': 'Eden · Abdome', 'Version': '3.0', 'Device': {'Model': model, 'UUID': 'source-device'},
                    'Pages': {'Default': 'blank', 'Current': 'root', 'Pages': ['root']}},
                'A.sdProfile/Profiles/BLANK/manifest.json': {'Controllers': [{'Type': 'Keypad', 'Actions': None}]},
                'A.sdProfile/Profiles/ROOT/manifest.json': {'Controllers': [{'Type': 'Keypad', 'Actions': actions}]},
                'A.sdProfile/Profiles/CHILD/manifest.json': {'Controllers': [{'Type': 'Keypad', 'Actions': {'0,0': self.hotkey}}]}}
        with zipfile.ZipFile(plugin / 'profiles/abdome.streamDeckProfile', 'w') as archive:
            for path, value in data.items():
                archive.writestr(path, json.dumps(value))
            archive.writestr('A.sdProfile/Profiles/ROOT/Images/a.png', b'unchanged-image')
        return manifest

    def test_independent_names_ids_markers_and_content_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp)
            original_manifest = self.fixture(plugin)
            original = (plugin / 'profiles/abdome.streamDeckProfile').read_bytes()
            variants = mobile.add_mobile_profiles(plugin)
            self.assertEqual(variants[0]['Name'], 'profiles/mobile-abdome')
            self.assertEqual(variants[0]['DeviceType'], 3)
            self.assertFalse(variants[0]['AutoInstall'])
            self.assertEqual((plugin / 'profiles/abdome.streamDeckProfile').read_bytes(), original)
            self.assertEqual(json.loads((plugin / 'manifest.json').read_text())['Profiles'][0], original_manifest['Profiles'][0])
            path = plugin / 'profiles/mobile-abdome.streamDeckProfile'
            with zipfile.ZipFile(path) as archive:
                root = archive.namelist()[0].split('/')[0]
                self.assertNotEqual(root, 'A.sdProfile')
                metadata = json.loads(archive.read(root + '/manifest.json'))
                self.assertEqual(metadata['Device'], {'Model': 'VSD/WiFi', 'UUID': ''})
                pages = {Path(n).parent.name.lower(): json.loads(archive.read(n)) for n in archive.namelist() if n.count('/') == 3 and n.endswith('/manifest.json')}
                self.assertEqual(len(pages), 3)
                self.assertNotIn('root', pages)
                actions = pages[metadata['Pages']['Current']]['Controllers'][0]['Actions']
                self.assertEqual(actions['4,2'], self.text)
                self.assertEqual(actions['1,0']['Settings']['profile'], 'mobile-abdome')
                child = actions['0,0']['Settings']['ProfileUUID']
                self.assertEqual(pages[child]['Controllers'][0]['Actions']['0,0'], self.hotkey)
                self.assertEqual(archive.read(next(n for n in archive.namelist() if n.endswith('/a.png'))), b'unchanged-image')
            spec = importlib.util.spec_from_file_location('package_installer', ROOT / 'scripts/package_installer.py')
            package = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(package)
            index = package.extract_profiles(plugin, plugin / 'extracted')
            self.assertEqual(set(index), {'profiles/abdome', 'profiles/mobile-abdome'})
            self.assertEqual(len(set(index.values())), 2)
            first = path.read_bytes()
            mobile.add_mobile_profiles(plugin)
            self.assertEqual(first, path.read_bytes())
            self.assertEqual(len(json.loads((plugin / 'manifest.json').read_text())['Profiles']), 2)

    def test_invalid_layout_model_or_missing_marker_fails_before_writing(self):
        for kwargs in ({'slot': '5,2'}, {'model': 'wrong'}, {'marker': False}):
            with self.subTest(kwargs=kwargs), tempfile.TemporaryDirectory() as tmp:
                plugin = Path(tmp)
                self.fixture(plugin, **kwargs)
                before = (plugin / 'manifest.json').read_bytes()
                with self.assertRaises(ValueError):
                    mobile.add_mobile_profiles(plugin)
                self.assertEqual(before, (plugin / 'manifest.json').read_bytes())
                self.assertFalse((plugin / 'profiles/mobile-abdome.streamDeckProfile').exists())

    def test_traversal_and_duplicate_names_rejected(self):
        for name in ('../profile', 'profiles/../../bad', '/profiles/a', 'profiles/mobile-a'):
            with self.assertRaises(ValueError):
                mobile.mobile_name(name)
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp)
            manifest = self.fixture(plugin)
            manifest['Profiles'] *= 2
            (plugin / 'manifest.json').write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                mobile.add_mobile_profiles(plugin)


if __name__ == '__main__':
    unittest.main()
