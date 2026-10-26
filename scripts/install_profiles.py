#!/usr/bin/env python3
"""Complete local V3 profile installation using metadata from one native plugin import.

Only missing plugin profiles are added. Existing profiles are never replaced.
Requires one profile per device family imported by Stream Deck itself to establish the device and
the native InstalledByPluginUUID / PreconfiguredName / ReadOnly association.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from install import PLUGIN_NAME, ROOT, running

PLUGIN_ID = 'com.alebialowas.edendeck'
SUPPORT = Path.home() / 'Library/Application Support/com.elgato.StreamDeck'
PROFILES = SUPPORT / 'ProfilesV3'


def prepare_missing(plugin, destination):
    manifest = json.loads((plugin / 'manifest.json').read_text())
    if manifest['UUID'] != PLUGIN_ID:
        raise ValueError('Plugin de origem inesperado.')
    installed = {}
    for path in destination.glob('*.sdProfile/manifest.json'):
        data = json.loads(path.read_text())
        if data.get('InstalledByPluginUUID') == PLUGIN_ID:
            key = data.get('PreconfiguredName')
            if key in installed:
                raise ValueError(f'Associação duplicada para {key}; revise no Stream Deck.')
            installed[key] = (path.parent, data)
    devices_by_type = {}
    for profile in manifest['Profiles']:
        kind = profile.get('DeviceType', 0)
        if kind not in (0, 3):
            raise ValueError('Tipo de dispositivo não suportado.')
        native = installed.get(profile['Name'])
        if native is None:
            continue
        device = native[1].get('Device', {})
        if not all(isinstance(device.get(key), str) and device[key] for key in ('Model', 'UUID')):
            raise ValueError('Importação nativa sem dispositivo válido.')
        if kind in devices_by_type and devices_by_type[kind] != device:
            raise ValueError('Há perfis do mesmo tipo em mais de um dispositivo; revise no Stream Deck.')
        devices_by_type[kind] = device
    if not devices_by_type:
        raise ValueError('Importe primeiro um perfil pelo botão Ativar perfil agora do Eden Deck e aceite a importação no Stream Deck. Repita separadamente no Mobile e no dispositivo físico.')
    prepared = []
    for profile in manifest['Profiles']:
        name = profile['Name']
        if name in installed:
            continue
        device = devices_by_type.get(profile.get('DeviceType', 0))
        if device is None:
            continue  # No native association for this family; do not infer one.
        relative = PurePosixPath(name + '.streamDeckProfile')
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Caminho de arquivo inválido no manifesto.')
        archive = plugin.joinpath(*relative.parts)
        with zipfile.ZipFile(archive) as z:
            files = {}
            roots = set()
            for member in z.infolist():
                path = PurePosixPath(member.filename)
                if path.is_absolute() or '..' in path.parts or not path.parts or not path.parts[0].endswith('.sdProfile'):
                    raise ValueError(f'Caminho inválido no perfil {name}.')
                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Links simbólicos não são aceitos.')
                roots.add(path.parts[0])
                if not member.is_dir():
                    files[str(path)] = z.read(member)
            if len(roots) != 1:
                raise ValueError(f'Esperado um único contêiner em {name}.')
            root = roots.pop()
            if (destination / root).exists():
                raise ValueError(f'O destino já existe sem a associação esperada: {root}')
            metadata_path = root + '/manifest.json'
            data = json.loads(files[metadata_path])
            # Official Elgato model map lists both Mobile generations.
            mobile_models = {'VSD/WiFi', 'VSD2/WiFi'}
            model_matches = data['Device']['Model'] == device['Model']
            mobile_alias = (profile.get('DeviceType', 0) == 3
                            and data['Device']['Model'] in mobile_models
                            and device['Model'] in mobile_models)
            if not (model_matches or mobile_alias):
                raise ValueError('O modelo do dispositivo não corresponde ao perfil.')
            pages = {PurePosixPath(p).parent.name.lower(): json.loads(content) for p, content in files.items()
                     if p.endswith('/manifest.json') and len(PurePosixPath(p).parts) == 4}
            referenced = [data['Pages']['Default'], data['Pages']['Current']] + data['Pages']['Pages']
            for page in pages.values():
                for controller in page.get('Controllers', []):
                    for action in (controller.get('Actions') or {}).values():
                        if action.get('UUID') == 'com.elgato.streamdeck.profile.openchild':
                            referenced.append(action['Settings']['ProfileUUID'])
            if any(key.lower() not in pages for key in referenced):
                raise ValueError(f'Referência de página quebrada em {name}.')
            data.update(Device=device, InstalledByPluginUUID=PLUGIN_ID, PreconfiguredName=name, ReadOnly=False)
            files[metadata_path] = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()
            prepared.append((root, name, files))
    return prepared


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--restart-stream-deck', action='store_true')
    args = parser.parse_args()
    plugin = SUPPORT / 'Plugins' / PLUGIN_NAME
    prepared = prepare_missing(plugin, PROFILES)
    if not prepared:
        print('Os perfis dos dispositivos já importados estão instalados. Para outro dispositivo, faça primeiro a importação nativa nele.'); return
    process = '/Elgato Stream Deck.app/Contents/MacOS/Stream Deck'
    if running(process):
        if not args.restart_stream_deck:
            raise SystemExit('Encerre o Stream Deck ou use --restart-stream-deck.')
        result = subprocess.run(['osascript', '-e', 'tell application id "com.elgato.StreamDeck" to quit'])
        if result.returncode:
            raise SystemExit('Encerramento cancelado; nenhum perfil foi alterado.')
        for _ in range(50):
            if not running(process): break
            time.sleep(0.1)
        else: raise SystemExit('Stream Deck ainda está aberto; nenhum perfil foi alterado.')
    # Re-read after the application has flushed its settings on exit.
    prepared = prepare_missing(plugin, PROFILES)
    backup = ROOT / '.local/profile-install-backups' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True)
    added = []
    try:
        shutil.copytree(PROFILES, backup / 'ProfilesV3')
        prefs = Path.home() / 'Library/Preferences/com.elgato.StreamDeck.plist'
        if prefs.exists(): shutil.copy2(prefs, backup / prefs.name)
        with tempfile.TemporaryDirectory(prefix='eden-profile-install-', dir=PROFILES.parent) as tmp:
            staging = Path(tmp)
            for root, name, files in prepared:
                for relative, content in files.items():
                    path = staging.joinpath(*PurePosixPath(relative).parts)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(content)
                target = PROFILES / root
                if target.exists(): raise RuntimeError(f'Destino criado simultaneamente: {target}')
                (staging / root).rename(target)
                added.append(target)
        report = {'added': [name for _, name, _ in prepared], 'backup': str(backup)}
        (ROOT / '.local/profile-installation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except Exception:
        # Roll back only the directories added by this invocation.
        for target in added: shutil.rmtree(target)
        raise
    finally:
        if args.restart_stream_deck:
            subprocess.run(['open', '-a', '/Applications/Elgato Stream Deck.app'], check=False)


if __name__ == '__main__':
    main()

