import collections
import hashlib
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('prepare_profiles', ROOT / 'scripts/prepare_profiles.py')
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


def action(kind, title='', settings=None):
    return {'UUID': kind, 'States': [{'Title': title}], 'Settings': settings or {}}


def page(actions):
    return {'Controllers': [{'Type': 'Keypad', 'Actions': actions}], 'Name': '', 'Icon': ''}


def archive_pages(path):
    with zipfile.ZipFile(path) as z:
        data = {name: json.loads(z.read(name)) for name in z.namelist() if name.endswith('/manifest.json')}
    root = next(v for k, v in data.items() if k.count('/') == 1)
    pages = {Path(k).parent.name.lower(): v for k, v in data.items() if k.count('/') == 3}
    return root, pages


class ProfileTests(unittest.TestCase):
    def test_nested_folders_and_source_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'source.sdProfile'
            data = {
                'blank': page(None),
                'menu': page({'0,0': action(profiles.OPEN, 'IDADE', {'ProfileUUID': 'age'})}),
                'age': page({'0,0': action(profiles.BACK), '1,0': action(profiles.OPEN, 'Feminino', {'ProfileUUID': 'female'})}),
                'female': page({'0,0': action(profiles.BACK), '1,0': action('com.elgato.streamdeck.system.text', 'Exemplo', {'text': 'Conteúdo original'}), '2,0': action(profiles.OPEN, 'Mais', {'ProfileUUID': 'more'})}),
                'more': page({'0,0': action(profiles.BACK), '1,0': action('com.elgato.streamdeck.system.hotkey', 'Fn', {'KeyModifiers': 12})}),
                'chest': page({'0,0': action('com.elgato.streamdeck.system.text', 'TORAX', {'text': 'Cabeçalho'}), '1,0': action(profiles.OPEN, 'OPACIDADES', {'ProfileUUID': 'opacities'}), '4,2': action(profiles.PAGE + 'previous')}),
                'opacities': page({'0,0': action(profiles.BACK), '1,0': action('com.elgato.streamdeck.system.text', 'Modelo', {'text': 'Modelo de teste'})}),
            }
            profiles.write(source / 'manifest.json', {'Name': 'Eden', 'Version': '3.0', 'Device': {'Model': '20GBA9901', 'UUID': 'test'}, 'Pages': {'Default': 'blank', 'Pages': ['menu', 'chest']}})
            for key, value in data.items():
                profiles.write(source / 'Profiles' / key.upper() / 'manifest.json', value)
            asset = source / 'Profiles/FEMALE/Images/test.png'
            asset.parent.mkdir(); asset.write_bytes(b'unchanged-image')
            before = {str(p): p.read_bytes() for p in source.rglob('*') if p.is_file()}
            report = profiles.prepare(source, Path(tmp) / 'output', backup=False)
            self.assertEqual([r['segment'] for r in report], ['Idade óssea', 'Tórax'])
            self.assertEqual(report[0]['foldersPreserved'], 2)
            self.assertEqual(report[1]['foldersPreserved'], 1)
            self.assertEqual(before, {str(p): p.read_bytes() for p in source.rglob('*') if p.is_file()})
            for file in (Path(tmp) / 'output').rglob('*.streamDeckProfile'):
                root, result = archive_pages(file)
                for pg in result.values():
                    for a in profiles.actions(pg):
                        if a['UUID'] == profiles.OPEN:
                            self.assertIn(a['Settings']['ProfileUUID'], result)
                aa = profiles.actions(result[root['Pages']['Current']])
                self.assertEqual(sum(a['UUID'] == profiles.PLUGIN + '.control' for a in aa), 1)
                self.assertFalse(any(a['UUID'] == profiles.BACK for a in aa))
            out = Path(tmp) / 'output' / (profiles.PLUGIN + '.sdPlugin') / 'profiles/idade-ossea.streamDeckProfile'
            with zipfile.ZipFile(out) as z:
                image = next(n for n in z.namelist() if n.endswith('/test.png'))
                self.assertEqual(z.read(image), b'unchanged-image')
            # Stable container and descendant IDs permit reproducible regeneration.
            a = archive_pages(out)
            profiles.prepare(source, Path(tmp) / 'output', backup=False)
            self.assertEqual(a, archive_pages(out))

    def test_missing_child_rejected(self):
        with self.assertRaises(ValueError):
            profiles.descendant_ids('root', {'root': page({'0,0': action(profiles.OPEN, 'Missing', {'ProfileUUID': 'missing'})})})

    def test_duplicate_segment_names_rejected(self):
        pages = {'menu': page({'0,0': action(profiles.OPEN, 'MAO', {'ProfileUUID': 'one'}), '1,0': action(profiles.OPEN, 'MAO', {'ProfileUUID': 'two'})})}
        with self.assertRaises(ValueError):
            profiles.identify_segments({'Pages': {'Default': 'menu'}}, pages)

    def test_real_prepared_profiles(self):
        report_path = ROOT / '.local/prepared/report.json'
        if not report_path.exists():
            self.skipTest('Perfis pessoais não disponíveis neste checkout.')
        report = profiles.read(report_path)
        backup = Path(report['backup'])
        if not backup.exists():
            self.skipTest('Backup de origem não disponível neste checkout.')
        # Stream Deck can rewrite action IDs after preparation. Compare against
        # the exact source snapshot used by the generator, not the live profile.
        _, snapshot_pages = archive_pages(backup)
        source_pages = list(snapshot_pages.values())
        def text_counter(pages):
            return collections.Counter(json.dumps(a, sort_keys=True) for pg in pages for a in profiles.actions(pg) if a.get('UUID') == 'com.elgato.streamdeck.system.text')
        generated = []
        for f in (ROOT / '.local/prepared').rglob('*.streamDeckProfile'):
            root, pp = archive_pages(f)
            self.assertEqual(len(root['Pages']['Pages']), 1)
            generated.extend(pp.values())
            for pg in pp.values():
                for a in profiles.actions(pg):
                    if a.get('UUID') == profiles.OPEN:
                        self.assertIn(a['Settings']['ProfileUUID'], pp)
        self.assertEqual(text_counter(source_pages), text_counter(generated))
        self.assertEqual(len(report['segments']), 30)
        for segment in report['segments']:
            archive = ROOT / '.local/prepared' / (profiles.PLUGIN + '.sdPlugin') / 'profiles' / (segment['id'] + '.streamDeckProfile')
            self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), segment['archiveSHA256'])


if __name__ == '__main__':
    unittest.main()
