"""One-time publication of the user-approved, already validated Mac artifact."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

REPO = 'alebialowas/eden-streamdeck'
SOURCE = 'd29b36d66b95aa6c6bf7947777b563d6e9b6d07f'
TAG = 'v1.3.0-macos-mobile'
SHA = '07892e4f532b31167fb211b19d6c39edf8a79781b2cdeb50f88e72d80853a63a'
MESSAGE = 'Publish approved Mac 1.3.0 artifact once'
NAMES = ['EdenDeck-Instalador-1.3.0.zip', 'EdenDeck-Instalador-1.3.0-manifest.json', 'EdenDeck-Instalador-1.3.0-SHA256SUMS.txt']
BODY = '''Eden Deck 1.3.0 para macOS: instalador universal Intel e Apple Silicon, com Stream Deck Mobile e atualização sem desinstalar.

## Baixar e atualizar
Baixe EdenDeck-Instalador-1.3.0.zip em Assets, confira SHA-256, descompacte e abra Instalar Eden Deck. Se já instalado, clique em Atualizar, sem desinstalar antes. Configurações e perfis personalizados são preservados, com backup do app/plugin. A leitura continua com início manual.

## Mobile
Requer macOS 15.2+, Stream Deck 7.0+ no Mac e layout no celular de pelo menos 5 colunas × 3 linhas. Selecione o celular no Eden Deck, ative um perfil e aceite a importação nativa; conclua os perfis no instalador. A importação inicial é separada para Mobile e dispositivo físico. O conjunto de seis teclas não comporta estes perfis.

Inclui 30 perfis físicos, 30 variantes Mobile e o Eden original (61). Conteúdo pessoal autorizado apenas neste repositório privado. Não inclui credenciais, região de tela ou identificação do dispositivo de origem. O original permanece físico. Atualização do app não substitui personalizações já instaladas.

## Verificação e limites
Compilação/testes aprovados em Intel e Apple Silicon: OCR Apple Vision sintético, matcher, bridge WebSocket simulada, instalador e preservação. App, plugin e instalador universais arm64/x86_64 com assinatura local conferida. Payload real de 61 perfis testado em home temporário, preservando páginas/imagens, instalação repetida e configurações. CI: https://github.com/alebialowas/eden-streamdeck/actions/runs/40417864868

Importação e funcionamento com Stream Deck Mobile real ainda precisam de teste. Assinatura ad hoc, sem notarização Apple; use apenas os controles normais do macOS, sem desativar proteções. A opção Ver atualizações abre o GitHub; não há instalação automática silenciosa.

Commit de origem: d29b36d66b95aa6c6bf7947777b563d6e9b6d07f.
SHA-256 do instalador: 07892e4f532b31167fb211b19d6c39edf8a79781b2cdeb50f88e72d80853a63a.

Publicação separada para Mac; a release Windows e a marca Latest permanecem inalteradas.
'''

def run(args, **kw):
    result = subprocess.run(args, capture_output=True, **kw)
    if result.returncode:
        raise RuntimeError(result.stderr.decode())
    return result.stdout

def api(path, payload=None, method=None):
    args = ['gh', 'api', ('repos/' + REPO + '/' + path).rstrip('/')]
    if payload is not None:
        args += ['--method', method or 'POST', '--input', '-']
        return json.loads(run(args, input=json.dumps(payload).encode()))
    return json.loads(run(args))

def optional(path):
    result = subprocess.run(['gh', 'api', ('repos/' + REPO + '/' + path).rstrip('/')], capture_output=True)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if b'HTTP 404' in result.stderr:
        return None
    raise RuntimeError('GitHub read failed; no retry or publication attempted: ' + result.stderr.decode())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    # Only the unique direct-child publication revision may execute this script.
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    head = event['pull_request']['head']
    assert event['number'] == 4 and event['action'] == 'synchronize'
    assert head['repo']['full_name'] == REPO and head['ref'] == 'codex/macos-mobile-update'
    current = api('commits/' + head['sha'])
    assert [p['sha'] for p in current['parents']] == ['969d361a71def20afafdaffcac332ee02d0e23aa']
    assert current['commit']['message'] == MESSAGE
    assert run(['git', 'rev-parse', 'HEAD']).decode().strip() == head['sha']
    assert api('')['private'] is True
    latest = api('releases/latest')
    assert latest['tag_name'] == 'v1.2.0-windows-preview.a9d93ed'
    artifact = api('actions/artifacts/12697090326')
    assert artifact['workflow_run']['head_sha'] == SOURCE and not artifact['expired']
    assert api('actions/runs/40417864868')['conclusion'] == 'success'
    files = Path('.local/release-input')
    assert set(p.name for p in files.iterdir()) == set(NAMES)
    manifest = json.loads((files / NAMES[1]).read_text())
    assert manifest['sourceCommit'] == SOURCE and manifest['sha256'] == SHA
    assert manifest['version'] == '1.3.0' and manifest['operationalProfiles'] == 60 and manifest['originalProfiles'] == 1
    assert digest(files / NAMES[0]) == SHA
    assert (files / NAMES[2]).read_text().split() == [SHA, NAMES[0]]
    tag = optional('git/ref/tags/' + TAG)
    if tag:
        assert tag['object']['type'] == 'commit' and tag['object']['sha'] == SOURCE
    release = optional('releases/tags/' + TAG)
    if release:
        assert release['target_commitish'] == SOURCE and release['body'] == BODY
        assert set(a['name'] for a in release['assets']).issubset(NAMES)
    else:
        # A draft is not published until every uploaded asset is downloaded and verified.
        release = api('releases', {'tag_name': TAG, 'target_commitish': SOURCE,
            'name': 'Eden Deck macOS 1.3.0 — Mobile e atualização', 'body': BODY,
            'draft': True, 'prerelease': True, 'make_latest': 'false'})
    existing = {a['name'] for a in release['assets']}
    missing = [str(files / name) for name in NAMES if name not in existing]
    if missing:
        assert release['draft'], 'Never modify assets of an already published release'
        run(['gh', 'release', 'upload', TAG, *missing, '--repo', REPO])
    with tempfile.TemporaryDirectory() as tmp:
        run(['gh', 'release', 'download', TAG, '--repo', REPO, '--dir', tmp])
        assert set(p.name for p in Path(tmp).iterdir()) == set(NAMES)
        for name in NAMES:
            assert digest(Path(tmp) / name) == digest(files / name)
    if release['draft']:
        release = api('releases/' + str(release['id']), {'draft': False, 'make_latest': 'false'}, 'PATCH')
    final = api('releases/tags/' + TAG)
    assert final['draft'] is False and final['target_commitish'] == SOURCE
    assert api('git/ref/tags/' + TAG)['object']['sha'] == SOURCE
    assert api('releases/latest')['id'] == latest['id']
    assert set(a['name'] for a in final['assets']) == set(NAMES)
    print(json.dumps({'url': final['html_url'], 'tag': TAG, 'commit': SOURCE,
        'sha256': SHA, 'draft': final['draft'], 'latestPreserved': True,
        'assets': [a['browser_download_url'] for a in final['assets']]}, indent=2))

if __name__ == '__main__':
    main()
