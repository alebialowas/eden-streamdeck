import hashlib, importlib.util, json, pathlib, tempfile, unittest, zipfile
ROOT=pathlib.Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('windows_payload',ROOT/'Windows/prepare_payload.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
SOURCE=pathlib.Path('/Users/alexandrebialowas/Documents/Codex/2026-10-13/task-2/eden-streamdeck/dist/EdenDeck-Instalador-1.1.0.zip')
class PayloadTests(unittest.TestCase):
 def test_reject_shortcut(self):
  with self.assertRaises(ValueError):m.convert_hotkey({'VKeyCode':65})
 def test_checksum(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'bad.zip';p.write_bytes(b'bad')
   with self.assertRaises(ValueError):m.prepare(p,pathlib.Path(d)/'out')
 def test_zip_slip(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'bad.zip'
   with zipfile.ZipFile(p,'w') as z:z.writestr('../escape','bad')
   with zipfile.ZipFile(p) as z:
    with self.assertRaises(ValueError):m.safe_extract(z,pathlib.Path(d)/'out')
 @unittest.skipUnless(SOURCE.exists(),'Published payload not available locally')
 def test_actual_release_parity(self):
  with tempfile.TemporaryDirectory() as d:
   out=pathlib.Path(d)/'out';report=m.prepare(SOURCE,out)
   self.assertEqual((report['profiles'],report['pages'],report['actions'],report['images']),(31,108,862,103));self.assertEqual(len(report['unassignedHotkeys']),61)
   settings=json.loads((out/'settings.json').read_text());self.assertNotIn('region',settings);self.assertEqual(settings['deviceID'],'')
   with zipfile.ZipFile(SOURCE) as z:
    prefix='image/Instalar Eden Deck.app/Contents/Resources/Payload/'
    for base in ['Profiles','OriginalProfiles']:
     for f in (out/base).rglob('*'):
      if not f.is_file():continue
      original=z.read(prefix+f.relative_to(out).as_posix())
      if f.name=='manifest.json':self.assertEqual(json.loads(original),json.loads(f.read_bytes()))
      else:self.assertEqual(hashlib.sha256(original).hexdigest(),hashlib.sha256(f.read_bytes()).hexdigest())
if __name__=='__main__':unittest.main()
