#!/usr/bin/env python3
"""Split Eden's immediate segment folders/pages without changing the source profile."""
import argparse
import copy
import hashlib
import json
import re
import shutil
import unicodedata
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

PLUGIN = 'com.alebialowas.edendeck'
OPEN = 'com.elgato.streamdeck.profile.openchild'
BACK = 'com.elgato.streamdeck.profile.backtoparent'
PAGE = 'com.elgato.streamdeck.page.'
NAMESPACE = uuid.UUID('3260b9c2-48fc-4893-b520-8cf1d1e982fa')
ALIASES = {
    'abdome': ['abdome', 'abdomen', 'abdome simples', 'abdome agudo'],
    'bacia': ['bacia', 'pelve', 'pelvis'],
    'antebraco': ['antebraço', 'radio e ulna'],
    'braco': ['braço', 'umero'],
    'calcaneo': ['calcâneo', 'calcaneos'],
    'clavicula': ['clavícula'],
    'costelas': ['costelas', 'arcos costais', 'grade costal'],
    'cotovelo': ['cotovelo'],
    'coxa': ['coxa', 'femur'],
    'escanometria': ['escanometria'],
    'idade-ossea': ['idade óssea', 'idade ossea mao', 'mão para idade óssea'],
    'joelho': ['joelho', 'joelhos'],
    'mao': ['mão', 'mãos'],
    'ombro': ['ombro', 'ombros'],
    'panoramica': ['panorâmica', 'panoramica membros inferiores'],
    'pe': ['pé', 'pés'],
    'perna': ['perna', 'tibia e fibula'],
    'punho': ['punho', 'punhos'],
    'quadril': ['quadril', 'quadris', 'coxofemoral'],
    'tornozelo': ['tornozelo', 'tornozelos', 'tibiotarsica'],
    'cavum': ['cavum', 'rinofaringe'],
    'cranio': ['crânio'],
    'coluna-cervical': ['coluna cervical', 'cervical'],
    'coluna-dorsal': ['coluna dorsal', 'coluna toracica', 'dorsal'],
    'coluna-lombar': ['coluna lombar', 'lombar'],
    'coluna-lombossacra': ['coluna lombossacra', 'lombossacra', 'lombo sacra'],
    'coluna-total': ['coluna total', 'coluna panoramica', 'panoramica da coluna'],
    'sacro-coccis': ['sacro coccis', 'sacro e coccix', 'sacrococcigea', 'coccix'],
    'seios-da-face': ['seios da face', 'seios paranasais'],
    'torax': ['tórax', 'torax pa', 'radiografia toracica'],
}
RENAMES = {'IDADE': 'Idade óssea', 'MAO': 'Mão', 'PE': 'Pé', 'TORNOZ': 'Tornozelo',
           'CRANIO': 'Crânio', 'TORAX': 'Tórax', 'SEIOS': 'Seios da face',
           'Cervical': 'Coluna cervical', 'Dorsal': 'Coluna dorsal',
           'Lombar': 'Coluna lombar', 'Lombossacra': 'Coluna lombossacra', 'TOTAL': 'Coluna total'}


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()).strip('-')


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def actions(page):
    return [a for c in page.get('Controllers', []) for a in (c.get('Actions') or {}).values()]


def title(action):
    return next((s['Title'].strip() for s in action.get('States', []) if s.get('Title', '').strip()), '')


def identify_segments(manifest, pages):
    segments = []
    roots = list(dict.fromkeys([manifest['Pages']['Default']] + manifest['Pages'].get('Pages', [])))
    for root in roots:
        root = root.lower()
        aa = actions(pages[root])
        folders = [a for a in aa if a.get('UUID') == OPEN]
        text = [a for a in aa if a.get('UUID') == 'com.elgato.streamdeck.system.text']
        if text:
            indicators = [title(a) for a in aa if a.get('UUID') == PAGE + 'indicator' and title(a)]
            name = indicators[0] if indicators else title(text[0])
            segments.append((RENAMES.get(name, name.capitalize()), root))
        else:
            for a in folders:
                name = title(a)
                if not name:
                    raise ValueError('Pasta sem título; atribua um título antes de preparar os perfis.')
                segments.append((RENAMES.get(name, name.capitalize()), a['Settings']['ProfileUUID'].lower()))
    if len({slug(n) for n, _ in segments}) != len(segments):
        raise ValueError('Nomes de segmentos duplicados. Resolva os títulos no perfil de origem.')
    if not segments:
        raise ValueError('Nenhum segmento encontrado no perfil.')
    return segments


def descendant_ids(root, pages):
    seen, pending = set(), [root]
    while pending:
        key = pending.pop().lower()
        if key in seen:
            continue
        if key not in pages:
            raise ValueError(f'Pasta referenciada não encontrada: {key}')
        seen.add(key)
        pending.extend(a['Settings']['ProfileUUID'].lower() for a in actions(pages[key]) if a.get('UUID') == OPEN)
    return seen


def stable(*parts):
    return str(uuid.uuid5(NAMESPACE, '/'.join(parts)))


def marker(segment):
    return {'ActionID': stable(segment, 'control'), 'LinkedTitle': True, 'Name': 'Eden Deck',
            'Plugin': {'Name': 'Eden Deck', 'UUID': PLUGIN, 'Version': '1.0.0.0'},
            'Resources': None, 'Settings': {'profile': segment}, 'State': 0,
            'States': [{'Title': 'Eden\nControle', 'FontSize': 10}], 'UUID': PLUGIN + '.control'}


def snapshot(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = destination / (stamp + '-Eden.streamDeckProfile')
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for f in sorted(source.rglob('*')):
            if f.is_symlink():
                raise ValueError(f'Link simbólico inesperado: {f}')
            if f.is_file():
                archive.write(f, str(Path(source.name) / f.relative_to(source)))
    return target


def prepare(source, output, backup=True):
    source, output = source.resolve(), output.resolve()
    if source == output or source in output.parents or output in source.parents:
        raise ValueError('Destino deve ficar fora do perfil original.')
    manifest = read(source / 'manifest.json')
    dirs = {p.parent.name.lower(): p.parent for p in (source / 'Profiles').glob('*/manifest.json')}
    pages = {key: read(p / 'manifest.json') for key, p in dirs.items()}
    segments = identify_segments(manifest, pages)
    backup_path = snapshot(source, output.parent / 'backups') if backup else None
    plugin = output / (PLUGIN + '.sdPlugin')
    plugin.mkdir(parents=True, exist_ok=True)
    bundled, rules, report = [], [], []
    for name, root in segments:
        key = slug(name)
        profile_id = stable(source.name, key)
        ids = descendant_ids(root, pages)
        idmap = {old: stable(profile_id, old) for old in ids}
        # Preserve the V3 container's separate default page and visible page list.
        default_id = stable(profile_id, 'default')
        container = profile_id.upper() + '.sdProfile'
        archive_path = plugin / 'profiles' / (key + '.streamDeckProfile')
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        new_manifest = {'Device': {'Model': manifest['Device']['Model'], 'UUID': ''},
                        'Name': 'Eden · ' + name, 'Version': manifest.get('Version', '3.0'),
                        'Pages': {'Current': idmap[root], 'Default': default_id, 'Pages': [idmap[root]]}}
        preserved = 0
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as z:
            def put(path, data):
                z.writestr(container + '/' + path, json.dumps(data, ensure_ascii=False))
            put('manifest.json', new_manifest)
            put('Profiles/' + default_id.upper() + '/manifest.json', {'Controllers': [{'Actions': None, 'Type': 'Keypad'}], 'Icon': '', 'Name': ''})
            for old in sorted(ids):
                page = copy.deepcopy(pages[old])
                for c in page.get('Controllers', []):
                    aa = c.get('Actions') or {}
                    freed = []
                    for slot, a in list(aa.items()):
                        kind = a.get('UUID', '')
                        if old == root and (kind == BACK or kind.startswith(PAGE)):
                            freed.append(slot)
                            del aa[slot]
                            continue
                        if kind == OPEN:
                            a['Settings']['ProfileUUID'] = idmap[a['Settings']['ProfileUUID'].lower()]
                        # Other settings, text, hotkeys, titles and assets stay byte-for-byte equivalent.
                        preserved += 1
                    if old == root and c.get('Type') == 'Keypad':
                        free = freed or [f'{x},{y}' for y in range(3) for x in range(5) if f'{x},{y}' not in aa]
                        if not free:
                            raise ValueError(f'Sem tecla livre para controle no segmento {name}')
                        aa[free[0]] = marker(key)
                        c['Actions'] = aa
                dest = 'Profiles/' + idmap[old].upper() + '/'
                put(dest + 'manifest.json', page)
                for f in sorted(dirs[old].rglob('*')):
                    if f.is_symlink():
                        raise ValueError(f'Link simbólico inesperado: {f}')
                    if f.is_file() and f.name != 'manifest.json' and not f.name.endswith('.bak'):
                        z.write(f, container + '/' + dest + str(f.relative_to(dirs[old])))
            assets = source / 'Images'
            if assets.exists():
                for f in assets.rglob('*'):
                    if f.is_file():
                        z.write(f, container + '/Images/' + str(f.relative_to(assets)))
        bundled.append({'Name': 'profiles/' + key, 'DeviceType': 0, 'Readonly': False,
                        'AutoInstall': True, 'DontAutoSwitchWhenInstalled': True})
        rules.append({'id': key, 'name': name, 'profile': 'profiles/' + key,
                      'aliases': ALIASES.get(key, [name]), 'enabled': True})
        report.append({'segment': name, 'id': key, 'foldersPreserved': len(ids) - 1, 'actionsPreserved': preserved,
                       'archiveSHA256': hashlib.sha256(archive_path.read_bytes()).hexdigest()})
    base = read(Path(__file__).resolve().parents[1] / 'plugin' / 'manifest.json')
    base['Profiles'] = bundled
    write(plugin / 'manifest.json', base)
    write(output / 'rules.json', rules)
    write(output / 'report.json', {'source': str(source), 'backup': str(backup_path) if backup_path else None, 'segments': report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--output', type=Path, default=Path('.local/prepared'))
    args = parser.parse_args()
    source = args.source
    if source is None:
        base = Path.home() / 'Library/Application Support/com.elgato.StreamDeck/ProfilesV3'
        found = [p.parent for p in base.glob('*.sdProfile/manifest.json') if read(p).get('Name', '').casefold() == 'eden']
        if len(found) != 1:
            parser.error('Indique --source: não foi encontrado exatamente um perfil Eden.')
        source = found[0]
    report = prepare(source, args.output)
    print(f'{len(report)} perfis preparados. Backup e relatório em {args.output.parent}.')
    for r in report:
        print(f"  {r['segment']}: {r['actionsPreserved']} ações, {r['foldersPreserved']} subpastas")


if __name__ == '__main__':
    main()
