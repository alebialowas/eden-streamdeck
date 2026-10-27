#!/usr/bin/env python3
"""Recover private profile inputs from the verified 1.1.0 migration installer.

Reads ZIP/JSON only; never executes packaged binaries or changes an installation.
The downloaded release and regenerated profiles remain private, outside Git.
"""
import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from package_installer import extract_profiles
from snapshot_current import inspect

RELEASE_SHA256 = 'ebb3056ebe4b32fcc2c36c9e9cf951c7aab9e2005d4f809d279d68478eeb7a0c'
PLUGIN = 'com.alebialowas.edendeck.sdPlugin'
MAX_BYTES = 1024 * 1024 * 1024
MAX_FILES = 20000


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def safe_path(name):
    path = PurePosixPath(name)
    if (not name or '\\' in name or path.is_absolute() or '..' in path.parts
            or not path.parts or ':' in path.parts[0]):
        raise ValueError('Caminho inválido no pacote.')
    return path


def recover(archive_path, output, expected_sha=RELEASE_SHA256):
    archive_path, output = Path(archive_path), Path(output)
    if len(expected_sha) != 64 or any(c not in '0123456789abcdef' for c in expected_sha.lower()):
        raise ValueError('SHA-256 esperado inválido.')
    if sha256(archive_path) != expected_sha.lower():
        raise ValueError('SHA-256 não corresponde à release autorizada.')
    if output.exists() or output.is_symlink():
        raise ValueError('Use um destino novo; dados existentes são preservados.')
    active = Path.home() / 'Library/Application Support/com.elgato.StreamDeck'
    if output.resolve() == active.resolve() or active.resolve() in output.resolve().parents:
        raise ValueError('Destino não pode ser a instalação ativa.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.eden-recovery-', dir=output.parent) as temporary:
        stage = Path(temporary)
        unpacked = stage / 'unpacked'
        with zipfile.ZipFile(archive_path) as archive:
            items = archive.infolist()
            if len(items) > MAX_FILES or sum(i.file_size for i in items) > MAX_BYTES:
                raise ValueError('Pacote excede os limites de extração.')
            seen = set()
            for item in items:
                path = safe_path(item.filename)
                canonical = path.as_posix().casefold()
                if canonical in seen:
                    raise ValueError('Caminho duplicado no pacote.')
                seen.add(canonical)
                if (item.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Links simbólicos não são aceitos.')
            # Extract only after validating every path. Never execute these files.
            archive.extractall(unpacked)
        payloads = [p for p in unpacked.rglob('Payload') if p.is_dir()]
        if len(payloads) != 1:
            raise ValueError('Esperado exatamente um Payload no instalador.')
        payload = payloads[0]
        integrity = json.loads((payload / 'integrity.json').read_text())
        if not isinstance(integrity, dict) or not integrity:
            raise ValueError('Manifesto de integridade ausente ou inválido.')
        for name, digest in integrity.items():
            path = payload.joinpath(*safe_path(name).parts)
            if not isinstance(digest, str) or not path.is_file() or sha256(path) != digest:
                raise ValueError('Integridade do Payload inválida.')
        actual = {p.relative_to(payload).as_posix() for p in payload.rglob('*') if p.is_file() and p != payload / 'integrity.json'}
        if actual != set(integrity):
            raise ValueError('Payload contém arquivos não declarados.')
        manifest = json.loads((payload / PLUGIN / 'manifest.json').read_text())
        profiles = manifest.get('Profiles', [])
        names = [p['Name'] for p in profiles]
        if (manifest.get('UUID') != 'com.alebialowas.edendeck' or not names or
                len(names) != len(set(names)) or any(p.get('DeviceType') != 0 for p in profiles)):
            raise ValueError('O pacote deve conter o conjunto físico da migração 1.1.0.')
        rules = json.loads((payload / 'Eden Deck.app/Contents/Resources/rules.json').read_text())
        if {r['profile'] for r in rules} != set(names):
            raise ValueError('Regras e perfis não correspondem.')
        result = stage / 'prepared'
        target_plugin = result / PLUGIN
        target_plugin.mkdir(parents=True)
        shutil.copy2(payload / PLUGIN / 'manifest.json', target_plugin / 'manifest.json')
        for name in names:
            path = safe_path(name + '.streamDeckProfile')
            if len(path.parts) != 2 or path.parts[0] != 'profiles':
                raise ValueError('Nome de perfil inválido.')
            destination = target_plugin.joinpath(*path.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(payload / PLUGIN / Path(*path.parts), destination)
        # Validate internal profile roots and page/folder links before accepting.
        extract_profiles(target_plugin, stage / 'validated-profiles')
        shutil.copy2(payload / 'Eden Deck.app/Contents/Resources/rules.json', result / 'rules.json')
        settings_path = payload / 'settings.json'
        if settings_path.exists():
            settings = json.loads(settings_path.read_text())
            settings = {k: settings[k] for k in ('version', 'interval', 'confirmations', 'threshold', 'rules')}
            settings['deviceID'] = ''
            inspect(settings)
            if {r['profile'] for r in settings['rules']} != set(names):
                raise ValueError('Configuração não corresponde aos perfis.')
            (result / 'settings.json').write_text(json.dumps(settings, ensure_ascii=False, indent=2) + '\n')
        initial_path = payload / 'initial-profile.json'
        if initial_path.exists():
            initial = json.loads(initial_path.read_text())
            inspect(initial)
            if initial.get('autoActivate') is not False or initial.get('profile') not in [None, *names]:
                raise ValueError('Perfil inicial inválido.')
            shutil.copy2(initial_path, result / 'initial-profile.json')
        original_index = payload / 'original-profile-index.json'
        if original_index.exists():
            index = json.loads(original_index.read_text())
            if set(index) != {'profiles/eden-original'}:
                raise ValueError('Índice do perfil original inválido.')
            folder = safe_path(index['profiles/eden-original'])
            if len(folder.parts) != 1 or not folder.name.endswith('.sdProfile'):
                raise ValueError('Pasta do perfil original inválida.')
            original = payload / 'OriginalProfiles' / folder.name
            if not original.is_dir():
                raise ValueError('Perfil original ausente.')
            if json.loads((original / 'manifest.json').read_text()).get('Name') != 'Eden':
                raise ValueError('Perfil original não corresponde ao Eden.')
            original_target = result / 'original-profile'
            (original_target / 'profiles').mkdir(parents=True)
            with zipfile.ZipFile(original_target / 'profiles/eden-original.streamDeckProfile', 'w', zipfile.ZIP_DEFLATED) as archive:
                for path in sorted(original.rglob('*')):
                    if path.is_file():
                        archive.write(path, folder.name + '/' + path.relative_to(original).as_posix())
            (original_target / 'manifest.json').write_text(json.dumps({'Profiles': [{'Name': 'profiles/eden-original'}]}) + '\n')
            extract_profiles(original_target, stage / 'validated-original')
        for path in result.rglob('*'):
            path.chmod(0o700 if path.is_dir() else 0o600)
        result.chmod(0o700)
        result.rename(output)
    return len(names)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--output', type=Path, default=Path('.local/prepared'))
    parser.add_argument('--expected-sha', default=RELEASE_SHA256, help='SHA-256 de origem explicitamente aprovado; padrão: release 1.1.0.')
    args = parser.parse_args()
    try:
        count = recover(args.archive, args.output, args.expected_sha)
    except (ValueError, KeyError, OSError, TypeError, RuntimeError, NotImplementedError, zipfile.BadZipFile, json.JSONDecodeError):
        raise SystemExit('Preparação recusada: hash, integridade, estrutura ou destino inválido. Nenhum dado pessoal foi registrado.')
    print(f'{count} perfis físicos recuperados para preparação privada. Nenhum binário foi executado.')
