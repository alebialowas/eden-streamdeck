import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location('snapshot', Path(__file__).resolve().parents[1] / 'scripts/snapshot_current.py')
snapshot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snapshot)


class SnapshotTests(unittest.TestCase):
    def test_sensitive_and_external_values_fail_without_echoing(self):
        for value in [{'password': 'private'}, {'text': 'https://private.example'},
                      {'text': '/Users/private/file'}, {'text': 'person@example.com'}]:
            with self.assertRaises(ValueError) as error:
                snapshot.inspect(value)
            self.assertNotIn('private', str(error.exception))

    def test_current_profile_is_preserved_and_device_is_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'home'
            support = home / 'Library/Application Support/com.elgato.StreamDeck'
            plugin = support / 'Plugins' / (snapshot.PLUGIN + '.sdPlugin')
            profile = support / 'ProfilesV3/A.sdProfile'
            def write(path, value):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value))
            write(plugin / 'manifest.json', {'UUID': snapshot.PLUGIN, 'Profiles': [{'Name': 'profiles/a'}]})
            write(profile / 'manifest.json', {'Name': 'Eden', 'Version': '3.0', 'InstalledByPluginUUID': snapshot.PLUGIN,
                  'PreconfiguredName': 'profiles/a', 'Device': {'Model': '20GBA9901', 'UUID': 'private-device'},
                  'Pages': {'Default': 'page', 'Current': 'page', 'Pages': ['page']}})
            page = {'Controllers': [{'Actions': {'0,0': {'UUID': 'com.elgato.streamdeck.system.text',
                    'Settings': {'text': 'Current edited template'}, 'States': [{'Title': 'Title'}]}}}]}
            write(profile / 'Profiles/PAGE/manifest.json', page)
            write(home / 'Library/Application Support/EdenDeck/settings.json', {'version': 1, 'interval': .5,
                  'confirmations': 2, 'threshold': .86, 'region': {'displayID': 123}, 'deviceID': 'private-device',
                  'rules': [{'profile': 'profiles/a'}]})
            # A newer plugin may also provide independent Mobile variants.
            write(plugin / 'manifest.json', {'UUID': snapshot.PLUGIN, 'Profiles': [
                  {'Name': 'profiles/a', 'DeviceType': 0},
                  {'Name': 'profiles/mobile-a', 'DeviceType': 3}]})
            write(support / 'ProfilesV3/MOBILE.sdProfile/manifest.json', {
                  'Name': 'Eden · Mobile', 'InstalledByPluginUUID': snapshot.PLUGIN,
                  'PreconfiguredName': 'profiles/mobile-a', 'Device': {'Model': 'VSD/WiFi'}})
            before = (profile / 'manifest.json').read_bytes()
            output = Path(tmp) / 'out'
            report = snapshot.snapshot(home, output)
            self.assertEqual(report['profiles'][0]['textActions'], 1)
            self.assertEqual(json.loads((output / (snapshot.PLUGIN + '.sdPlugin') / 'manifest.json').read_text())['Profiles'], [{'Name': 'profiles/a', 'DeviceType': 0}])
            with zipfile.ZipFile(output / (snapshot.PLUGIN + '.sdPlugin') / 'profiles/a.streamDeckProfile') as z:
                self.assertEqual(json.loads(z.read('A.sdProfile/Profiles/PAGE/manifest.json')), page)
                self.assertEqual(json.loads(z.read('A.sdProfile/manifest.json'))['Device']['UUID'], '')
            self.assertEqual(before, (profile / 'manifest.json').read_bytes())
            settings = json.loads((output / 'settings.json').read_text())
            self.assertNotIn('region', settings)
            self.assertEqual(settings['deviceID'], '')
            with self.assertRaises(ValueError):
                snapshot.snapshot(home, output)
            original = support / 'ProfilesV3/ORIGINAL.sdProfile'
            write(original / 'manifest.json', {'Name': 'Eden', 'Version': '3.0',
                  'Device': {'Model': '20GBA9901', 'UUID': 'private-device'},
                  'Pages': {'Default': 'menu', 'Current': 'menu', 'Pages': ['menu']}})
            original_page = {'Controllers': [{'Type': 'Keypad', 'Actions': {'0,0': {
                'UUID': 'com.elgato.streamdeck.system.hotkey', 'Settings': {
                    'Hotkeys': [{'NativeCode': -1, 'VKeyCode': -1}], 'Coalesce': True}}}}]}
            write(original / 'Profiles/MENU/manifest.json', original_page)
            # An unrelated profile must never enter the migration.
            write(support / 'ProfilesV3/OTHER.sdProfile/manifest.json', {'Name': 'Other'})
            migrated = Path(tmp) / 'migration'
            report = snapshot.snapshot(home, migrated, include_original=True)
            self.assertEqual(len(report['profiles']), 2)
            self.assertEqual(sum(p['kind'] == 'original' for p in report['profiles']), 1)
            with zipfile.ZipFile(migrated / 'original-profile/profiles/eden-original.streamDeckProfile') as z:
                self.assertEqual(json.loads(z.read('ORIGINAL.sdProfile/Profiles/MENU/manifest.json')), original_page)
                self.assertEqual(json.loads(z.read('ORIGINAL.sdProfile/manifest.json'))['Device']['UUID'], '')
                self.assertFalse(any('OTHER' in p for p in z.namelist()))
            self.assertEqual(json.loads((migrated / 'initial-profile.json').read_text())['autoActivate'], False)


if __name__ == '__main__':
    unittest.main()

