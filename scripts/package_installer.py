#!/usr/bin/env python3
"""Build an offline, universal macOS installer with prepared personal profiles."""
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
    run('bash', 'scripts/build.sh', env={**os.environ, 'EDEN_ARCHS': 'arm64 x86_64'})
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
        current = Path.home() / 'Library/Application Support/EdenDeck/settings.json'
        if current.exists():
            settings = json.loads(current.read_text())
            # Carry matching rules and timing; screen and hardware belong to the new Mac.
            settings = {key: settings[key] for key in ('version', 'interval', 'confirmations', 'threshold', 'rules') if key in settings}
            settings['deviceID'] = ''
            (payload / 'settings.json').write_text(json.dumps(settings, ensure_ascii=False, indent=2) + '\n')
        shutil.copy2(DIST / 'Eden Deck.app/Contents/Resources/EdenDeck.icns', resources / 'EdenDeck.icns')
        info = dict(CFBundleName='Instalar Eden Deck', CFBundleDisplayName='Instalar Eden Deck',
                    CFBundleIdentifier='com.alebialowas.edendeck.installer', CFBundleExecutable='EdenInstaller',
                    CFBundlePackageType='APPL', CFBundleShortVersionString='1.0.0', CFBundleVersion='1',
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
            'Requisitos: macOS 15.2+, Elgato Stream Deck 6.6+ e dispositivo de 15 teclas.\n'
            'Abra Instalar Eden Deck e siga as quatro etapas da janela.\n'
            'Não é necessário Python, Codex, internet ou o perfil Eden de origem.\n'
            'O aplicativo fica em ~/Applications/Eden Deck.app.\n'
            'Backups ficam em ~/Library/Application Support/EdenDeck/Backups.\n'
            'Configurações existentes são preservadas. Em uma instalação nova, as regras e os tempos do Mac de origem são usados quando incluídos no pacote.\n'
            'Selecione o dispositivo e a área da tela novamente e autorize a gravação de tela.\n\n'
            'Este pacote tem assinatura local, sem notarização Apple. Se o macOS bloquear a abertura, tente abrir e depois use Ajustes do Sistema → Privacidade e Segurança → Abrir Mesmo Assim.\n'
            'O pacote contém seus perfis e modelos de laudo; compartilhe apenas com quem deve recebê-los.\n', encoding='utf-8')
        image = DIST / 'EdenDeck-Instalador.dmg'
        run('hdiutil', 'create', '-ov', '-format', 'UDZO', '-volname', 'Instalar Eden Deck',
            '-srcfolder', str(image_root), str(image))
        print(f'Instalador universal: {image}\nPerfis incluídos: {len(index)}')


if __name__ == '__main__':
    main()
