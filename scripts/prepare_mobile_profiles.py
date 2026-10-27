#!/usr/bin/env python3
"""Add independent Mobile 5 x 3 variants to a staged macOS plugin.

Never use an installed plugin. Physical archives and OCR rules are preserved.
The SDK device ID/DeviceType selects the target; archive model names follow
Elgato's marketplace-connect-for-obs mapping (VSD/WiFi and VSD2/WiFi):
https://github.com/elgatosf/marketplace-connect-for-obs/blob/
d24b50e54800a70629caf5f080f96ad6e7559840/src/elgato-stream-deck-widgets.cpp#L45-L46
Archive import must still be validated in the native Stream Deck app.
"""
import argparse
import copy
import json
import re
import uuid
import zipfile
from pathlib import Path, PurePosixPath

PLUGIN = 'com.alebialowas.edendeck'
NAMESPACE = uuid.UUID('f70714f4-4ca5-4876-8f5e-91821b1df53c')
MOBILE_MODEL = 'VSD/WiFi'


def mobile_name(name):
    if not re.fullmatch(r'profiles/(?!mobile-)[a-z0-9-]+', name):
        raise ValueError('Nome de perfil físico inválido para variante Mobile.')
    return 'profiles/mobile-' + name.split('/')[1]


def convert_archive(source, name):
    target_name = mobile_name(name)
    with zipfile.ZipFile(source) as archive:
        entries = {}
        for item in archive.infolist():
            path = PurePosixPath(item.filename)
            if (path.is_absolute() or '..' in path.parts or not path.parts or
                    not path.parts[0].endswith('.sdProfile') or
                    (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError('Arquivo de perfil inválido.')
            if not item.is_dir():
                if item.filename in entries:
                    raise ValueError('Arquivo duplicado no perfil.')
                entries[item.filename] = archive.read(item)
    roots = {PurePosixPath(path).parts[0] for path in entries}
    if len(roots) != 1:
        raise ValueError('Esperado um único contêiner de perfil.')
    root = roots.pop()
    metadata = json.loads(entries[root + '/manifest.json'])
    if metadata.get('Device', {}).get('Model') != '20GBA9901':
        raise ValueError('Variantes Mobile exigem a origem validada de 15 teclas.')
    pages = {PurePosixPath(p).parts[2].lower(): json.loads(b) for p, b in entries.items()
             if len(PurePosixPath(p).parts) == 4 and p.endswith('/manifest.json')
             and PurePosixPath(p).parts[1] == 'Profiles'}
    ids = {old: str(uuid.uuid5(NAMESPACE, name + '/' + old)) for old in pages}
    def mapped(value):
        if not isinstance(value, str) or value.lower() not in ids:
            raise ValueError('Referência de página inválida.')
        return ids[value.lower()]
    for field in ('Current', 'Default'):
        metadata['Pages'][field] = mapped(metadata['Pages'][field])
    metadata['Pages']['Pages'] = [mapped(p) for p in metadata['Pages']['Pages']]
    metadata['Device'] = {'Model': MOBILE_MODEL, 'UUID': ''}
    metadata['Name'] += ' · Mobile'
    for field in ('InstalledByPluginUUID', 'PreconfiguredName'):
        metadata.pop(field, None)
    for page in pages.values():
        for controller in page.get('Controllers', []):
            if controller.get('Type', 'Keypad') != 'Keypad':
                raise ValueError('Controlador incompatível com Mobile 5 x 3.')
            for slot, action in (controller.get('Actions') or {}).items():
                if not re.fullmatch(r'[0-4],[0-2]', slot):
                    raise ValueError('Ação fora do layout de 15 teclas.')
                if action.get('UUID') == 'com.elgato.streamdeck.profile.openchild':
                    action['Settings']['ProfileUUID'] = mapped(action['Settings']['ProfileUUID'])
                elif action.get('UUID') == PLUGIN + '.control':
                    if action.get('Settings', {}).get('profile') != name.split('/')[1]:
                        raise ValueError('Marcador não corresponde ao perfil.')
                    action['Settings']['profile'] = target_name.split('/')[1]
    current = next(k for k, v in ids.items() if v == metadata['Pages']['Current'])
    if not any(a.get('UUID') == PLUGIN + '.control' for c in pages[current].get('Controllers', []) for a in (c.get('Actions') or {}).values()):
        raise ValueError('Perfil sem marcador na página inicial.')
    new_root = str(uuid.uuid5(NAMESPACE, name)).upper() + '.sdProfile'
    result = {}
    for path, content in entries.items():
        parts = list(PurePosixPath(path).parts)
        parts[0] = new_root
        if len(parts) >= 3 and parts[1] == 'Profiles':
            old = parts[2].lower()
            if old not in ids:
                raise ValueError('Recurso em página desconhecida.')
            parts[2] = ids[old].upper()
            if len(parts) == 4 and parts[3] == 'manifest.json':
                content = json.dumps(pages[old], ensure_ascii=False).encode()
        elif len(parts) == 2 and parts[1] == 'manifest.json':
            content = json.dumps(metadata, ensure_ascii=False).encode()
        result['/'.join(parts)] = content
    return result


def add_mobile_profiles(plugin):
    manifest_path = plugin / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    profiles = manifest['Profiles']
    physical = [p for p in profiles if p.get('DeviceType') == 0]
    if not physical or len({p['Name'] for p in profiles}) != len(profiles):
        raise ValueError('Manifesto físico vazio ou com nomes duplicados.')
    variants, converted = [], []
    known = {p['Name']: p for p in profiles}
    # Validate all inputs before writing any staged output.
    for profile in physical:
        name = mobile_name(profile['Name'])
        if name in known and known[name].get('DeviceType') != 3:
            raise ValueError('Colisão de nome da variante Mobile.')
        converted.append((name, convert_archive(plugin / (profile['Name'] + '.streamDeckProfile'), profile['Name'])))
        variant = copy.deepcopy(profile)
        variant.update(Name=name, DeviceType=3, AutoInstall=False, DontAutoSwitchWhenInstalled=True)
        variants.append(variant)
    for name, entries in converted:
        output = plugin / (name + '.streamDeckProfile')
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
            for path, content in sorted(entries.items()):
                info = zipfile.ZipInfo(path, date_time=(2020, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o600 << 16
                archive.writestr(info, content)
    names = {p['Name'] for p in variants}
    manifest['Profiles'] = [p for p in profiles if p['Name'] not in names] + variants
    manifest['Version'] = '1.3.0.0'
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    return variants


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plugin', type=Path, help='Staging, nunca instalação ativa.')
    args = parser.parse_args()
    active = Path.home() / 'Library/Application Support/com.elgato.StreamDeck'
    if args.plugin.resolve() == active.resolve() or active.resolve() in args.plugin.resolve().parents:
        parser.error('Use uma cópia de staging fora da instalação ativa.')
    print(f'{len(add_mobile_profiles(args.plugin))} variantes Mobile preparadas; originais preservados.')
