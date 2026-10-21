#!/usr/bin/env python3
"""Publish only a successful, matching Windows CI artifact to the private repo.
Uses an existing owner gh credential in memory; never creates credentials or
changes repository access. Refuses to overwrite an existing release.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPO = 'alebialowas/eden-streamdeck'
EXPECTED = {'EdenDeck-Windows-Setup-1.2.0-preview.exe', 'EdenDeck-Windows-manifest.json', 'SHA256SUMS.txt', 'self-test-result.txt', 'parity-report.json'}

def publish(run_id):
    auth = subprocess.run(['gh','auth','token','--hostname','github.com','--user','alebialowas'],capture_output=True,text=True)
    if auth.returncode: raise SystemExit('Existing owner credential unavailable. No publication.')
    env = dict(os.environ, GH_TOKEN=auth.stdout.strip())
    def run(args, check=True):
        p = subprocess.run(args,cwd=ROOT,env=env,capture_output=True,text=True)
        if check and p.returncode: raise RuntimeError(p.stderr[:1500])
        return p
    def api(path): return json.loads(run(['gh','api',path]).stdout)
    if api('user')['login'] != 'alebialowas': raise SystemExit('Owner identity mismatch')
    repo = api('repos/'+REPO)
    if not repo['private'] or repo['full_name'] != REPO: raise SystemExit('Private destination mismatch')
    sha = run(['git','rev-parse','HEAD']).stdout.strip()
    if run(['git','status','--porcelain']).stdout.strip(): raise SystemExit('Working tree must be clean')
    ci = json.loads(run(['gh','run','view',str(run_id),'--repo',REPO,'--json','headSha,conclusion,status,url']).stdout)
    if ci['headSha'] != sha or ci['conclusion'] != 'success' or ci['status'] != 'completed': raise SystemExit('CI must succeed for this exact commit')
    remote = api('repos/'+REPO+'/commits/codex/windows-port')
    if remote['sha'] != sha: raise SystemExit('Remote branch mismatch')
    tag = 'v1.2.0-windows-preview.'+sha[:7]
    existing = run(['gh','api','repos/'+REPO+'/releases/tags/'+tag],check=False)
    if existing.returncode == 0: raise SystemExit('Release already exists; inspect before any retry')
    if '404' not in existing.stderr: raise SystemExit('Unable to verify release absence')
    with tempfile.TemporaryDirectory(prefix='eden-windows-release-') as directory:
        folder = Path(directory)
        run(['gh','run','download',str(run_id),'--repo',REPO,'--name','EdenDeck-Windows-'+sha,'--dir',str(folder)])
        if {p.name for p in folder.iterdir()} != EXPECTED: raise SystemExit('Unexpected artifact contents')
        manifest = json.loads((folder/'EdenDeck-Windows-manifest.json').read_text(encoding='utf-8-sig'))
        installer = folder/'EdenDeck-Windows-Setup-1.2.0-preview.exe'
        digest = hashlib.sha256(installer.read_bytes()).hexdigest()
        if manifest['sourceCommit'] != sha or manifest['installerSHA256'] != digest: raise SystemExit('Artifact commit/checksum mismatch')
        if not (folder/'SHA256SUMS.txt').read_text().startswith(digest+'  '+installer.name): raise SystemExit('SHA256SUMS mismatch')
        if tuple(manifest[k] for k in ('profiles','pages','actions','images')) != (31,108,862,103): raise SystemExit('Parity inventory mismatch')
        if manifest['hardwareValidated'] or manifest['nativeStreamDeckImportValidated']: raise SystemExit('Unsupported hardware claim')
        result = (folder/'self-test-result.txt').read_text()
        if not result.startswith('PASS:'): raise SystemExit('Windows self-test did not pass')
        run(['gh','release','create',tag,'--repo',REPO,'--target',sha,'--prerelease','--latest=false','--title','Eden Deck Windows 1.2.0 preview','--notes-file',str(ROOT/'Windows/RELEASE.md'),*[str(folder/name) for name in sorted(EXPECTED)]])
        release = api('repos/'+REPO+'/releases/tags/'+tag)
        ref = api('repos/'+REPO+'/git/ref/tags/'+tag)
        if release['draft'] or not release['prerelease'] or ref['object']['sha'] != sha: raise SystemExit('Published release metadata mismatch')
        if {a['name'] for a in release['assets']} != EXPECTED: raise SystemExit('Published asset mismatch')
        # Download all published assets again rather than trusting upload success.
        verify = folder/'verify';verify.mkdir()
        run(['gh','release','download',tag,'--repo',REPO,'--dir',str(verify)])
        for name in EXPECTED:
            if hashlib.sha256((folder/name).read_bytes()).digest()!=hashlib.sha256((verify/name).read_bytes()).digest(): raise SystemExit('Published asset download differs: '+name)
        evidence = ROOT/'dist/windows-release-verification.json';evidence.parent.mkdir(exist_ok=True)
        report = {'release':release['html_url'],'commit':sha,'ci':ci['url'],'private':True,'installerSHA256':digest,'assets':{a['name']:{'size':a['size'],'digest':a.get('digest')} for a in release['assets']},'downloadVerified':True,'selfTest':result,'hardwareValidated':False}
        evidence.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2))

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run-id',type=int,required=True);publish(parser.parse_args().run_id)
