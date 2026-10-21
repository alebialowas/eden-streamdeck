#!/usr/bin/env python3
"""Convert only the checksum-pinned, previously published macOS migration payload.
Never reads the active user's Stream Deck installation or patient data.
"""
import argparse, collections, hashlib, json, pathlib, shutil, tempfile, zipfile
SOURCE_SHA256 = 'ebb3056ebe4b32fcc2c36c9e9cf951c7aab9e2005d4f809d279d68478eeb7a0c'
PLUGIN = 'com.alebialowas.edendeck.sdPlugin'
SUPPORTED = {'com.elgato.streamdeck.system.text', 'com.elgato.streamdeck.system.hotkey',
             'com.elgato.streamdeck.profile.backtoparent', 'com.elgato.streamdeck.profile.openchild',
             'com.elgato.streamdeck.page.previous', 'com.elgato.streamdeck.page.next',
             'com.elgato.streamdeck.page.indicator', 'com.alebialowas.edendeck.control'}

def read(p): return json.loads(p.read_text(encoding='utf-8'))
def write(p, obj): p.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
def safe_extract(archive, target):
    for item in archive.infolist():
        p = pathlib.PurePosixPath(item.filename)
        if p.is_absolute() or '..' in p.parts or '\\' in item.filename or ':' in item.filename or (item.external_attr >> 16) & 0o170000 == 0o120000:
            raise ValueError('Unsafe archive path')
    archive.extractall(target)

def convert_hotkey(h):
    # All current payload hotkeys are unassigned (-1), including 61 actions.
    # Never invent a clinical workflow shortcut. Refuse any future mapping that
    # has not been explicitly reviewed, rather than interpreting mac native codes.
    if h.get('VKeyCode', -1) != -1 or h.get('NativeCode', -1) != -1 or h.get('QTKeyCode',33554431)!=33554431:
        raise ValueError('Assigned macOS shortcut requires explicit Windows mapping')
    return dict(h)

def prepare(source, output):
    if hashlib.sha256(source.read_bytes()).hexdigest()!=SOURCE_SHA256: raise ValueError('macOS release checksum mismatch')
    if output.exists(): raise ValueError('Output already exists')
    counts=collections.Counter(); undefined=[]; images=0; pages=0; profiles=0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            with zipfile.ZipFile(source) as z: safe_extract(z,root)
            payload=root/'image/Instalar Eden Deck.app/Contents/Resources/Payload'
            # Recheck every hash recorded by the existing packager.
            integrity=read(payload/'integrity.json')
            entries=integrity.get('files', integrity)
            if not isinstance(entries,dict): raise ValueError('Unexpected integrity format')
            for relative,digest in entries.items():
                path=pathlib.PurePosixPath(relative)
                if path.is_absolute() or '..' in path.parts: raise ValueError('Unsafe integrity path')
                if hashlib.sha256((payload/path).read_bytes()).hexdigest()!=digest: raise ValueError('Payload integrity mismatch')
            output.mkdir(parents=True)
            for name in ['Profiles','OriginalProfiles', 'profile-index.json','original-profile-index.json','initial-profile.json']:
                src=payload/name
                if src.is_dir(): shutil.copytree(src,output/name)
                else: shutil.copy2(src,output/name)
            settings=read(payload/'settings.json'); settings.pop('region',None);settings['deviceID']='';write(output/'settings.json',settings)
            plugin=output/PLUGIN;plugin.mkdir();shutil.copytree(payload/PLUGIN/'images',plugin/'images')
            manifest=read(payload/PLUGIN/'manifest.json');manifest.update(CodePath='EdenBridge.exe',CodePathWin='EdenBridge.exe',Version='1.2.0.0',OS=[{'Platform':'windows','MinimumVersion':'10'}]);manifest.pop('CodePathMac',None)
            for profile in manifest['Profiles']:
                profile['AutoInstall']=profile['Name']=='profiles/cavum';profile['DontAutoSwitchWhenInstalled']=True
            write(plugin/'manifest.json',manifest)
            for base in ['Profiles','OriginalProfiles']:
                for folder in sorted((output/base).glob('*.sdProfile')):
                    profiles+=1
                    for p in folder.rglob('*'):
                        if p.is_file() and p.suffix.lower()=='.png':images+=1
                    for f in sorted(folder.rglob('manifest.json')):
                        data=read(f)
                        if 'Controllers' not in data: continue
                        pages+=1
                        for controller in data['Controllers']:
                            for pos,action in (controller.get('Actions') or {}).items():
                                uuid=action['UUID'];counts[uuid]+=1
                                if uuid not in SUPPORTED:raise ValueError('Unsupported action: '+uuid)
                                if uuid.endswith('.hotkey'):
                                    action['Settings']['Hotkeys']=[convert_hotkey(h) for h in action['Settings']['Hotkeys']]
                                    undefined.append({'profile':folder.name,'page':f.parent.name,'position':pos})
                                if uuid.endswith('.text'):
                                    action['Settings']['Hotkey']=convert_hotkey(action['Settings']['Hotkey'])
                        # Native Windows hotkeys are deliberately unchanged because all are undefined.
                        write(f,data)
            if (profiles,pages,sum(counts.values()),images)!=(31,108,862,103):raise ValueError(f'Unexpected parity counts {(profiles,pages,sum(counts.values()),images)}')
            # Rebuild plugin archives from the exact converted profile tree.
            index=read(output/'profile-index.json')
            for name,folder in index.items():
                archive=plugin/(name+'.streamDeckProfile');archive.parent.mkdir(parents=True,exist_ok=True)
                with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
                    for f in sorted((output/'Profiles'/folder).rglob('*')):
                        if f.is_file():z.write(f,f.relative_to(output/'Profiles').as_posix())
            report={'sourceRelease':'v1.1.0-migration','sourceSHA256':SOURCE_SHA256,'profiles':profiles,'pages':pages,'actions':sum(counts.values()),'images':images,'actionTypes':dict(counts),'unassignedHotkeys':undefined,'hardwareValidated':False}
            write(output/'parity-report.json',report)
        return report
    except Exception:
        if output.exists():shutil.rmtree(output)
        raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();r=prepare(a.source,a.output);print(json.dumps({k:v for k,v in r.items() if k not in ['unassignedHotkeys']},indent=2))
