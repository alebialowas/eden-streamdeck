#!/usr/bin/env python3
"""Publish this project to a private repository using an explicitly selected gh account."""
import argparse
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(args, env=None, check=True):
    return subprocess.run(args, cwd=ROOT, env=env, text=True, capture_output=True, check=check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account', required=True)
    parser.add_argument('--name', default='eden-streamdeck')
    args = parser.parse_args()
    # gh reads its macOS keychain; credentials stay in memory and never enter a file or URL.
    token = run(['gh', 'auth', 'token', '--hostname', 'github.com', '--user', args.account]).stdout.strip()
    env = dict(os.environ, GH_TOKEN=token)
    user = json.loads(run(['gh', 'api', 'user'], env).stdout)
    if user['login'] != args.account:
        raise SystemExit('A identidade autenticada não corresponde à conta solicitada.')
    full = f'{args.account}/{args.name}'
    url = f'https://github.com/{full}.git'
    origin = run(['git', 'remote', 'get-url', 'origin'], check=False)
    if origin.returncode == 0 and origin.stdout.strip() != url:
        raise SystemExit('O checkout já possui outro origin; nenhuma alteração remota realizada.')
    existing = run(['gh', 'api', 'repos/' + full], env, check=False)
    if existing.returncode == 0:
        if origin.returncode != 0:
            raise SystemExit(f'{full} já existe e não está vinculado a este checkout. Use outro nome.')
        if not json.loads(existing.stdout).get('private'):
            raise SystemExit('O repositório existente não é privado. Nenhum envio realizado.')
    elif '404' not in existing.stderr:
        raise SystemExit('Não foi possível verificar o repositório: ' + existing.stderr)
    if not run(['git', 'config', '--get', 'user.name'], check=False).stdout.strip():
        run(['git', 'config', 'user.name', user.get('name') or args.account])
    if not run(['git', 'config', '--get', 'user.email'], check=False).stdout.strip():
        run(['git', 'config', 'user.email', f"{user['id']}+{args.account}@users.noreply.github.com"])
    if run(['git', 'rev-parse', '--verify', 'HEAD'], check=False).returncode != 0:
        run(['git', 'symbolic-ref', 'HEAD', 'refs/heads/codex/eden-deck'])
    run(['git', 'add', '--', '.gitignore', 'README.md', 'Sources', 'scripts', 'plugin', 'tests', 'docs'])
    run(['git', 'diff', '--cached', '--check'])
    staged = run(['git', 'diff', '--cached', '--name-only']).stdout.splitlines()
    allowed = ('.gitignore', 'README.md', 'Sources/', 'scripts/', 'plugin/', 'tests/', 'docs/')
    if any(not path.startswith(allowed) for path in staged):
        raise SystemExit('Há arquivos inesperados no stage. Revise antes de publicar.')
    if staged:
        result = run(['git', 'commit', '-m', 'Implement local Eden Stream Deck profiles and OCR automation'])
        print(result.stdout.strip())
    if existing.returncode != 0:
        print(run(['gh', 'repo', 'create', full, '--private', '--description',
                   'Automação local do Stream Deck Eden com perfis por segmento e OCR nativo do macOS'], env).stdout.strip())
    if origin.returncode != 0:
        run(['git', 'remote', 'add', 'origin', url])
    branch = run(['git', 'branch', '--show-current']).stdout.strip()
    result = run(['git', '-c', 'credential.helper=', '-c', 'credential.helper=!gh auth git-credential',
                  'push', '--set-upstream', 'origin', branch], env)
    print(result.stderr.strip())
    local = run(['git', 'rev-parse', 'HEAD']).stdout.strip()
    remote = run(['gh', 'api', f'repos/{full}/commits/{branch}', '--jq', '.sha'], env).stdout.strip()
    if local != remote:
        raise SystemExit('O SHA remoto não corresponde ao commit local.')
    print(json.dumps({'repository': f'https://github.com/{full}', 'commit': local, 'branch': branch, 'private': True}, indent=2))


if __name__ == '__main__':
    main()
