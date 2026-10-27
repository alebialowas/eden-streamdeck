#!/usr/bin/env python3
"""Build an offline, universal macOS installer with prepared personal profiles."""
import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
INSTALLER = 'Instalar Eden Deck.app'
PLUGIN = 'com.alebialowas.edendeck.sdPlugin'
INSTALLER_VERSION = '1.3.0'


def run(*args, **kwargs):
    subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def extract_profiles(plugin, destination):
    """Validate archive paths and internal page references before embedding profiles."""
    manifest = json.loads((plugin / 'manifest.json').read_text())
    if not manifest['Profiles']:
        raise ValueError('Prepare os perfis antes de criar o instalador.')
    index = {}
    for profile in manifest['Profiles']:
        name = profile['Name']
        relative = PurePosixPath(name + '.streamDeckProfile')
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Caminho de perfil inválido.')
        with zipfile.ZipFile(plugin.joinpath(*relative.parts)) as archive:
            roots = set()
            for member in archive.infolist():
                path = PurePosixPath(member.filename)
                if path.is_absolute() or '..' in path.parts or not path.parts or not path.parts[0].endswith('.sdProfile'):
                    raise ValueError('Caminho inválido dentro do perfil.')
                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Links simbólicos não são aceitos nos perfis.')
                roots.add(path.parts[0])
            if len(roots) != 1:
                raise ValueError('Esperado um único contêiner por perfil.')
            folder = roots.pop()
            if folder in index.values():
                raise ValueError('Identificador duplicado de perfil.')
            metadata = json.loads(archive.read(folder + '/manifest.json'))
            pages = {PurePosixPath(p).parent.name.lower(): json.loads(archive.read(p))
                     for p in archive.namelist() if p.endswith('/manifest.json') and len(PurePosixPath(p).parts) == 4}
            referenced = [metadata['Pages']['Default'], metadata['Pages']['Current']] + metadata['Pages']['Pages']
            for page in pages.values():
                for controller in page.get('Controllers', []):
                    for action in (controller.get('Actions') or {}).values():
                        if action.get('UUID') == 'com.elgato.streamdeck.profile.openchild':
                            referenced.append(action['Settings']['ProfileUUID'])
            if any(key.lower() not in pages for key in referenced):
                raise ValueError('Referência interna quebrada no perfil.')
            archive.extractall(destination)
            index[name] = folder
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings', type=Path, help='Configurações portáveis explícitas; nunca lê o home automaticamente.')
    parser.add_argument('--original-profile', type=Path, help='Captura explícita do perfil Eden original, sem associação ao plugin.')
    parser.add_argument('--initial-profile', type=Path, help='Referência portátil do perfil inicial; nunca ativa perfis automaticamente.')
    parser.add_argument('--format', choices=['zip', 'dmg'], default='zip')
    parser.add_argument('--skip-build', action='store_true', help='Reusar somente um build universal já validado.')
    args = parser.parse_args()
    if not args.skip_build:
        run('bash', 'scripts/build.sh', env={**os.environ, 'EDEN_ARCHS': 'arm64 x86_64'})
    for binary in [DIST / 'Eden Deck.app/Contents/MacOS/EdenDeck', DIST / PLUGIN / 'EdenBridge']:
        arches = subprocess.check_output(['lipo', '-archs', str(binary)], text=True).split()
        if not {'arm64', 'x86_64'}.issubset(arches):
            raise ValueError('O build precisa conter arm64 e x86_64.')
    run('codesign', '--verify', '--deep', '--strict', str(DIST / 'Eden Deck.app'))
    with tempfile.TemporaryDirectory(prefix='eden-installer-', dir=ROOT / '.build') as temporary:
        staging = Path(temporary)
        app = staging / INSTALLER
        contents = app / 'Contents'
        binaries = contents / 'MacOS'
        resources = contents / 'Resources'
        payload = resources / 'Payload'
        binaries.mkdir(parents=True)
        payload.mkdir(parents=True)
        for name in ['Eden Deck.app', PLUGIN]:
            shutil.copytree(DIST / name, payload / name)
        index = extract_profiles(payload / PLUGIN, payload / 'Profiles')
        (payload / 'profile-index.json').write_text(json.dumps(index, indent=2) + '\n')
        if args.original_profile:
            original_index = extract_profiles(args.original_profile, payload / 'OriginalProfiles')
            if set(original_index) != {'profiles/eden-original'}:
                raise ValueError('A migração adicional deve conter apenas o Eden original.')
            (payload / 'original-profile-index.json').write_text(json.dumps(original_index, indent=2) + '\n')
        if args.initial_profile:
            from snapshot_current import inspect
            initial = json.loads(args.initial_profile.read_text())
            inspect(initial)
            if initial.get('autoActivate') is not False or (initial.get('profile') is not None and initial['profile'] not in index):
                raise ValueError('Referência inicial de perfil inválida.')
            (payload / 'initial-profile.json').write_text(json.dumps(initial, ensure_ascii=False, indent=2) + '\n')
        if args.settings:
            from snapshot_current import inspect
            settings = json.loads(args.settings.read_text())
            settings = {key: settings[key] for key in ('version', 'interval', 'confirmations', 'threshold', 'rules')}
            settings['deviceID'] = ''
            inspect(settings)
            physical_names = {p['Name'] for p in json.loads((payload / PLUGIN / 'manifest.json').read_text())['Profiles'] if p.get('DeviceType') == 0}
            if {r['profile'] for r in settings['rules']} != physical_names:
                raise ValueError('Regras e perfis do pacote não correspondem.')
            (payload / 'settings.json').write_text(json.dumps(settings, ensure_ascii=False, indent=2) + '\n')
        hashes = {p.relative_to(payload).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in payload.rglob('*') if p.is_file()}
        (payload / 'integrity.json').write_text(json.dumps(hashes, sort_keys=True, indent=2) + '\n')
        shutil.copy2(DIST / 'Eden Deck.app/Contents/Resources/EdenDeck.icns', resources / 'EdenDeck.icns')
        info = dict(CFBundleName='Instalar Eden Deck', CFBundleDisplayName='Instalar Eden Deck',
                    CFBundleIdentifier='com.alebialowas.edendeck.installer', CFBundleExecutable='EdenInstaller',
                    CFBundlePackageType='APPL', CFBundleShortVersionString=INSTALLER_VERSION, CFBundleVersion='2',
                    LSMinimumSystemVersion='15.2', CFBundleIconFile='EdenDeck', NSHighResolutionCapable=True)
        (contents / 'Info.plist').write_bytes(plistlib.dumps(info))
        slices = []
        for arch in ('arm64', 'x86_64'):
            binary = staging / ('installer-' + arch)
            run('swiftc', '-swift-version', '5', '-O', '-target', arch + '-apple-macosx15.2',
                '-module-cache-path', '.build/cache', 'Sources/EdenInstaller/Installation.swift',
                'Sources/EdenInstaller/main.swift', '-o', str(binary))
            slices.append(str(binary))
        run('lipo', '-create', *slices, '-output', str(binaries / 'EdenInstaller'))
        run('codesign', '--force', '--sign', '-', '--identifier', info['CFBundleIdentifier'], str(app))
        run('codesign', '--verify', '--deep', '--strict', str(app))
        destination = DIST / INSTALLER
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(app, destination)
        image_root = staging / 'image'
        image_root.mkdir()
        shutil.copytree(app, image_root / INSTALLER)
        (image_root / 'LEIA-ME.txt').write_text(
            'EDEN DECK — INSTALAÇÃO EM OUTRO MAC\n\n'
            'Requisitos: macOS 15.2+, Elgato Stream Deck 6.6+ e dispositivo físico de 15 teclas; Mobile exige 7.0+ e layout 5 x 3.\n'
            'Abra Instalar Eden Deck e siga as quatro etapas da janela.\n'
            'Não é necessário Python, Codex, internet ou o perfil Eden de origem.\n'
            'O aplicativo fica em ~/Applications/Eden Deck.app.\n'
            'Backups ficam em ~/Library/Application Support/EdenDeck/Backups.\n'
            'Configurações existentes são preservadas. Em uma instalação nova, as regras e os tempos do Mac de origem são usados quando incluídos no pacote.\n'
            'Selecione o dispositivo e a área da tela novamente e autorize a gravação de tela.\n'
            'Quando incluído, o menu Eden original fica disponível sem ativação automática. Selecione o perfil inicial indicado na janela.\n'
            'Uma hotkey do original conserva códigos -1; revise sua configuração no Stream Deck. O instalador não inventa teclas.\n\n'
            'Este pacote tem assinatura local, sem notarização Apple. Se o macOS bloquear a abertura, tente abrir e depois use Ajustes do Sistema → Privacidade e Segurança → Abrir Mesmo Assim.\n'
            'O pacote contém seus perfis e modelos de laudo; compartilhe apenas com quem deve recebê-los.\n', encoding='utf-8')
        image = DIST / ('EdenDeck-Instalador-' + INSTALLER_VERSION + '.' + args.format)
        if args.format == 'dmg':
            run('hdiutil', 'create', '-ov', '-format', 'UDZO', '-volname', 'Instalar Eden Deck',
                '-srcfolder', str(image_root), str(image))
        else:
            if image.exists():
                image.unlink()
            run('ditto', '-c', '-k', '--norsrc', '--noextattr', '--noqtn', '--keepParent', str(image_root), str(image))
        checksum = hashlib.sha256(image.read_bytes()).hexdigest()
        source_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        release_manifest = {'version': INSTALLER_VERSION, 'sourceCommit': source_commit,
                            'artifact': image.name, 'sha256': checksum, 'operationalProfiles': len(index),
                            'originalProfiles': len(original_index) if args.original_profile else 0,
                            'architectures': ['arm64', 'x86_64'], 'minimumMacOS': '15.2',
                            'minimumStreamDeck': '6.6', 'minimumStreamDeckMobile': '7.0',
                            'deviceModels': ['20GBA9901', 'VSD/WiFi', 'VSD2/WiFi'], 'mobileLayout': {'columns': 5, 'rows': 3},
                            'automaticActivation': False, 'personalTemplatesIncluded': True}
        (DIST / ('EdenDeck-Instalador-' + INSTALLER_VERSION + '-manifest.json')).write_text(json.dumps(release_manifest, indent=2) + '\n')
        (DIST / ('EdenDeck-Instalador-' + INSTALLER_VERSION + '-SHA256SUMS.txt')).write_text(checksum + '  ' + image.name + '\n')
        print(f'Instalador universal: {image}\nPerfis operacionais: {len(index)}; originais: {len(original_index) if args.original_profile else 0}')


if __name__ == '__main__':
    main()

