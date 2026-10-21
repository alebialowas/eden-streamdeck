"""Verify the packaged Windows bridge against a real loopback WebSocket peer."""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('wire_assertions', ROOT/'tests/test_bridge.py')
wire = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wire)

@unittest.skipUnless(sys.platform == 'win32' and os.environ.get('EDEN_WINDOWS_BRIDGE_BINARY'), 'Windows packaged bridge required')
class WindowsBridgeTests(wire.BridgeTests):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        binary = self.path/'EdenBridge.exe'
        shutil.copy2(os.environ['EDEN_WINDOWS_BRIDGE_BINARY'], binary)
        (self.path/'manifest.json').write_text(json.dumps({'Profiles': [{'Name': 'profiles/mao'}, {'Name': 'profiles/pe'}]}))
        self.server = socket.socket()
        self.server.bind(('127.0.0.1', 0)); self.server.listen(1); self.server.settimeout(15)
        self.addCleanup(self.server.close)
        info = {'devices': [{'id': 'test-device', 'name': 'Synthetic Deck', 'type': 0}]}
        self.process = subprocess.Popen([str(binary), '-port', str(self.server.getsockname()[1]),
            '-pluginUUID', 'test-context', '-registerEvent', 'registerPlugin', '-info', json.dumps(info)],
            env={**os.environ, 'EDEN_DECK_DATA_DIR': str(self.path/'data')}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(self.stop_process)
        self.conn, _ = self.server.accept(); self.conn.settimeout(10); self.addCleanup(self.conn.close)
        request = b''
        while b'\r\n\r\n' not in request:
            chunk = self.conn.recv(4096)
            if not chunk: raise AssertionError('Bridge closed before WebSocket handshake')
            request += chunk
        headers = dict(line.split(': ', 1) for line in request.decode().split('\r\n')[1:] if ': ' in line)
        key = next(v for k,v in headers.items() if k.lower() == 'sec-websocket-key')
        accept = base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        self.conn.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+'\r\n\r\n').encode())
        self.assertEqual(self.receive(), {'event':'registerPlugin', 'uuid':'test-context'})
        self.wait_status(lambda d: d.get('connected'))

if __name__ == '__main__': unittest.main()
