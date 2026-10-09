#!/usr/bin/env python3
"""Install only the app and its plugin; back up previous installs and leave Eden intact."""
import argparse
import json
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME_DIR = Path.home()
APP_NAME = 'Eden Deck.app'
PLUGIN_NAME = 'com.alebialowas.edendeck.sdPlugin'


def running(identifier):
    result = subprocess.run(['pgrep', '-f', identifier], capture_output=True)
    return result.returncode == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--restart-stream-deck', action='store_true')
    parser.add_argument('--open', action='store_true')
    parser.add_argument('--app-only', action='store_true', help='Instalar apenas o aplicativo, sem alterar o plugin ou encerrar o Stream Deck.')
    args = parser.parse_args()
    app = ROOT / 'dist' / APP_NAME
    plugin = ROOT / 'dist' / PLUGIN_NAME
    for path in [app / 'Contents/MacOS/EdenDeck', plugin / 'EdenBridge', plugin / 'manifest.json']:
        if not path.is_file():
            raise SystemExit('Execute bash scripts/build.sh antes de instalar.')
    if running('/Eden Deck.app/Contents/MacOS/EdenDeck'):
        raise SystemExit('Encerre o Eden Deck antes de atualizar a instalação.')
    deck_running = not args.app_only and running('/Elgato Stream Deck.app/Contents/MacOS/Stream Deck')
    if deck_running and not args.restart_stream_deck:
        raise SystemExit('Encerre o Stream Deck ou use --restart-stream-deck para instalar o plugin.')
    if deck_running:
        result = subprocess.run(['osascript', '-e', 'tell application id "com.elgato.StreamDeck" to quit'])
        if result.returncode:
            raise SystemExit('O encerramento do Stream Deck foi cancelado. Feche-o pelo menu Sair e execute novamente. Nenhum arquivo foi instalado.')
        for _ in range(50):
            if not running('/Elgato Stream Deck.app/Contents/MacOS/Stream Deck'):
                break
            time.sleep(0.1)
        else:
            raise SystemExit('Stream Deck não encerrou. Nenhum arquivo instalado.')
    backup = ROOT / '.local' / 'install-backups' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True)
    destinations = [(app, HOME_DIR / 'Applications' / APP_NAME),
                    (plugin, HOME_DIR / 'Library/Application Support/com.elgato.StreamDeck/Plugins' / PLUGIN_NAME)]
    if args.app_only:
        destinations = destinations[:1]
    completed = []
    try:
        for source, dest in destinations:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                shutil.copytree(dest, backup / dest.name)
            stage = dest.with_name(dest.name + '.eden-installing')
            if stage.exists():
                raise RuntimeError(f'Instalação anterior incompleta: {stage}')
            shutil.copytree(source, stage)
            if dest.exists():
                shutil.rmtree(dest)
            completed.append(dest)
            stage.rename(dest)
    except Exception:
        for dest in reversed(completed):
            if dest.exists():
                shutil.rmtree(dest)
            prior = backup / dest.name
            if prior.exists():
                shutil.copytree(prior, dest)
        raise
    finally:
        if args.restart_stream_deck and not args.app_only:
            subprocess.run(['open', '-a', '/Applications/Elgato Stream Deck.app'], check=False)
    report = {'app': str(destinations[0][1]), 'plugin': str(destinations[1][1]) if not args.app_only else None, 'backup': str(backup)}
    (ROOT / '.local' / 'installation.json').write_text(json.dumps(report, indent=2) + '\n')
    if args.open:
        subprocess.run(['open', str(destinations[0][1])], check=True)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
