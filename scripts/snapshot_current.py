#!/usr/bin/env python3
"""Explicit, private snapshot of the installed Eden profiles (never other profiles)."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

PLUGIN = 'com.alebialowas.edendeck'
SAFE_ACTIONS = {PLUGIN + '.control', 'com.elgato.streamdeck.system.text',
                'com.elgato.streamdeck.system.hotkey', 'com.elgato.streamdeck.profile.openchild',
                'com.elgato.streamdeck.profile.backtoparent', 'com.elgato.streamdeck.page.indicator',
                'com.elgato.streamdeck.page.previous', 'com.elgato.streamdeck.page.next'}


def inspect(value):
    """Fail closed on nonportable integrations; never include the offending value."""
    if isinstance(value, dict):
        for key, item in value.items():
            if re.search(r'password|secret|token|authorization|credential', key, re.I):
                raise ValueError('Campo potencialmente secreto; revise o perfil localmente.')
            inspect(item)
    elif isinstance(value, list):
        for item in value:
            inspect(item)
    elif isinstance(value, str) and re.search(r'://|/Users/|/Volumes/|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\bBearer\s', value, re.I):
        raise ValueError('URL, endereço pessoal ou caminho não portátil; revise localmente.')


def snapshot(home, output, include_original=False):
    support = home / 'Library/Application Support/com.elgato.StreamDeck'
    if output.resolve() == support.resolve() or support.resolve() in output.resolve().parents:
        raise ValueError('Destino não pode ficar dentro da instalação ativa.')
    live_plugin = support / 'Plugins' / (PLUGIN + '.sdPlugin')
    manifest = json.loads((live_plugin / 'manifest.json').read_text())
    if manifest.get('UUID') != PLUGIN:
        raise ValueError('Plugin inesperado.')
    # The migration source remains the physical 15-key Eden set. Mobile
    # variants are derived during macOS staging, not silently mixed into OCR
    # rules or back into the physical profile set.
    physical_profiles = [p for p in manifest['Profiles'] if p.get('DeviceType', 0) == 0]
    names = [p['Name'] for p in physical_profiles]
    mobile_names = {p['Name'] for p in manifest['Profiles'] if p.get('DeviceType') == 3}
    installed = {}
    originals = []
    for path in (support / 'ProfilesV3').glob('*.sdProfile/manifest.json'):
        data = json.loads(path.read_text())
        if data.get('Name', '').casefold() == 'eden' and data.get('InstalledByPluginUUID') != PLUGIN:
            originals.append((path.parent, data))
        if data.get('InstalledByPluginUUID') == PLUGIN:
            name = data.get('PreconfiguredName')
            if name in mobile_names:
                continue
            if name in installed:
                raise ValueError('Perfis Eden duplicados; revise localmente.')
            installed[name] = (path.parent, data)
    manifest['Profiles'] = physical_profiles
    if not names or set(names) != set(installed) or len(names) != len(set(names)):
        raise ValueError('Perfis instalados e manifesto do plugin não correspondem.')
    settings_path = home / 'Library/Application Support/EdenDeck/settings.json'
    raw = json.loads(settings_path.read_text())
    settings = {k: raw[k] for k in ('version', 'interval', 'confirmations', 'threshold', 'rules')}
    settings['deviceID'] = ''
    inspect(settings)
    if {r['profile'] for r in settings['rules']} != set(names):
        raise ValueError('Regras e perfis não correspondem.')
    if output.exists():
        raise ValueError('Use um destino novo; a captura anterior será preservada.')
    output.parent.mkdir(parents=True, exist_ok=True)
    if include_original and len(originals) != 1:
        raise ValueError('Esperado exatamente um perfil Eden original.')
    report = {'format': 2, 'personalContent': True, 'profiles': [], 'excluded':
              ['other profiles', 'Mobile variants and Mobile-only customizations', 'device UUID', 'capture region', 'preferences', 'bridge status', 'credentials']}
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.eden-snapshot-') as tmp:
        stage = Path(tmp)
        plugin = stage / (PLUGIN + '.sdPlugin')
        (plugin / 'profiles').mkdir(parents=True)
        selections = [(name, installed[name], False) for name in names]
        if include_original:
            selections.append(('profiles/eden-original', originals[0], True))
        else:
            report['excluded'].append('original Eden')
        for name, (source, metadata), is_original in selections:
            relative = PurePosixPath(name + '.streamDeckProfile')
            if relative.is_absolute() or '..' in relative.parts or len(relative.parts) != 2 or relative.parts[0] != 'profiles':
                raise ValueError('Nome de perfil inválido.')
            if source.is_symlink():
                raise ValueError('Link simbólico no perfil.')
            metadata = {k: metadata[k] for k in ('Device', 'Name', 'Version', 'Pages')}
            metadata['Device'] = {'Model': metadata['Device']['Model'], 'UUID': ''}
            if metadata['Device']['Model'] != '20GBA9901':
                raise ValueError('Captura suportada apenas para o modelo verificado 20GBA9901.')
            inspect(metadata)
            before = {f.relative_to(source): f.read_bytes() for f in source.rglob('*') if f.is_file() and not f.is_symlink()}
            if any(f.is_symlink() for f in source.rglob('*')):
                raise ValueError('Link simbólico no perfil.')
            files = {p: b for p, b in before.items() if p.name != 'manifest.json' and p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.gif', '.webp')}
            page_count = action_count = text_count = 0
            pages = {}
            for p, content in before.items():
                if len(p.parts) == 3 and p.parts[0] == 'Profiles' and p.name == 'manifest.json':
                    page = json.loads(content)
                    inspect(page)
                    pages[p.parent.name.lower()] = page
                    for controller in page.get('Controllers', []):
                        if controller.get('Type', 'Keypad') != 'Keypad':
                            raise ValueError('Controlador não compatível com o layout verificado.')
                        if any(not re.fullmatch(r'[0-4],[0-2]', slot) for slot in (controller.get('Actions') or {})):
                            raise ValueError('Posição fora do layout de 15 teclas.')
                        for action in (controller.get('Actions') or {}).values():
                            if action.get('UUID') not in SAFE_ACTIONS:
                                raise ValueError('Ação externa não aprovada; revise dependências localmente.')
                            action_count += 1
                            text_count += action['UUID'] == 'com.elgato.streamdeck.system.text'
                    files[p] = content
                    page_count += 1
            references = [metadata['Pages']['Default'], metadata['Pages']['Current']] + metadata['Pages']['Pages']
            for page in pages.values():
                for c in page.get('Controllers', []):
                    for a in (c.get('Actions') or {}).values():
                        if a['UUID'] == 'com.elgato.streamdeck.profile.openchild':
                            references.append(a['Settings']['ProfileUUID'])
                        for state in a.get('States', []):
                            icon = state.get('Image', '')
                            if icon and Path(icon) not in files and Path('Images') / icon not in files and not any(str(p).endswith('/' + icon) for p in files):
                                raise ValueError('Ícone referenciado não está incluído.')
            if any(r.lower() not in pages for r in references):
                raise ValueError('Referência de página quebrada.')
            files[Path('manifest.json')] = json.dumps(metadata, ensure_ascii=False).encode()
            archive_root = stage / 'original-profile' if is_original else plugin
            archive = archive_root.joinpath(*relative.parts)
            archive.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
                for p, content in sorted(files.items()):
                    z.writestr(source.name + '/' + p.as_posix(), content)
            after = {f.relative_to(source): f.read_bytes() for f in source.rglob('*') if f.is_file()}
            if before != after:
                raise ValueError('Perfil alterado durante a captura; feche o Stream Deck e repita.')
            report['profiles'].append({'profile': name, 'kind': 'original' if is_original else 'operational', 'model': metadata['Device']['Model'],
                                      'pages': page_count, 'actions': action_count, 'textActions': text_count,
                                      'assets': sum(p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.gif', '.webp') for p in files),
                                      'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()})
        if include_original:
            (stage / 'original-profile/manifest.json').write_text(json.dumps({'Profiles': [{'Name': 'profiles/eden-original'}]}) + '\n')
        status_path = home / 'Library/Application Support/EdenDeck/bridge-status.json'
        active = None
        if status_path.exists():
            status = json.loads(status_path.read_text())
            active = status.get('activeProfiles', {}).get(raw.get('deviceID'))
            if active not in names:
                values = list(status.get('activeProfiles', {}).values())
                active = values[0] if len(values) == 1 and values[0] in names else None
        initial = {'profile': active, 'autoActivate': False,
                   'name': next((r['name'] for r in settings['rules'] if r['profile'] == active), 'Abdome')}
        inspect(initial)
        (stage / 'initial-profile.json').write_text(json.dumps(initial, ensure_ascii=False, indent=2) + '\n')
        for file, data in [(plugin / 'manifest.json', manifest), (stage / 'settings.json', settings),
                           (stage / 'rules.json', settings['rules']), (stage / 'snapshot-report.json', report)]:
            file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
        # Private artifacts, including medical templates, must never enter Git.
        for file in stage.rglob('*'):
            file.chmod(0o700 if file.is_dir() else 0o600)
        stage.chmod(0o700)
        shutil.copytree(stage, output)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, default=Path.home())
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--include-original', action='store_true', help='Incluir também menu e páginas do perfil Eden original.')
    args = parser.parse_args()
    try:
        report = snapshot(args.home, args.output, include_original=args.include_original)
    except (ValueError, KeyError, OSError, json.JSONDecodeError):
        raise SystemExit('Captura recusada: estrutura inválida, conteúdo não portátil ou alteração simultânea. Revise localmente; nenhum valor pessoal foi registrado.')
    print(f"Captura privada: {len(report['profiles'])} perfis físicos (edições exclusivas do Mobile não incluídas). Revise textos e imagens antes de compartilhar.")

