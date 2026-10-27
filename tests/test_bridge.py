"""Exercise the native bridge against a minimal local Stream Deck WebSocket peer."""
import base64
import hashlib
import json
import os
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        shutil.copy2(ROOT / '.build/bridge-test', self.path / 'EdenBridge')
        (self.path / 'manifest.json').write_text(json.dumps({'Profiles': [{'Name': 'profiles/mao', 'DeviceType': 0}, {'Name': 'profiles/pe', 'DeviceType': 0}, {'Name': 'profiles/mobile-mao', 'DeviceType': 3}, {'Name': 'profiles/mobile-pe', 'DeviceType': 3}]}))
        self.server = socket.socket()
        self.server.bind(('127.0.0.1', 0)); self.server.listen(1); self.server.settimeout(5)
        self.addCleanup(self.server.close)
        info = {'application': {'version': '7.0.0'}, 'devices': [{'id': 'test-device', 'name': 'Test Deck', 'type': 0}, {'id': 'mobile-device', 'name': 'Phone', 'type': 3, 'size': {'columns': 5, 'rows': 3}}, {'id': 'unsupported', 'type': 2}]}
        self.process = subprocess.Popen([str(self.path / 'EdenBridge'), '-port', str(self.server.getsockname()[1]),
                                         '-pluginUUID', 'test-context', '-registerEvent', 'registerPlugin', '-info', json.dumps(info)],
                                        env={**os.environ, 'EDEN_DECK_DATA_DIR': str(self.path / 'data')}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(self.stop_process)
        self.conn, _ = self.server.accept(); self.conn.settimeout(5); self.addCleanup(self.conn.close)
        request = b''
        while b'\r\n\r\n' not in request:
            request += self.conn.recv(4096)
        headers = dict(line.split(': ', 1) for line in request.decode().split('\r\n')[1:] if ': ' in line)
        key = next(v for k, v in headers.items() if k.lower() == 'sec-websocket-key')
        accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        self.conn.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ' + accept + '\r\n\r\n').encode())
        self.assertEqual(self.receive(), {'event': 'registerPlugin', 'uuid': 'test-context'})
        self.wait_status(lambda d: d.get('connected'))

    def stop_process(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill(); self.process.wait()
        if self.process.stderr:
            self.process.stderr.close()

    def exact(self, count):
        data = b''
        while len(data) < count:
            chunk = self.conn.recv(count - len(data))
            if not chunk:
                raise AssertionError('WebSocket fechado')
            data += chunk
        return data

    def receive(self):
        first, second = self.exact(2)
        length = second & 127
        if length == 126:
            length = struct.unpack('!H', self.exact(2))[0]
        elif length == 127:
            length = struct.unpack('!Q', self.exact(8))[0]
        mask = self.exact(4) if second & 128 else None
        payload = self.exact(length)
        if mask:
            payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
        return json.loads(payload)

    def send(self, data):
        payload = json.dumps(data).encode()
        header = bytes([0x81, len(payload)]) if len(payload) < 126 else bytes([0x81, 126]) + struct.pack('!H', len(payload))
        self.conn.sendall(header + payload)

    def command(self, profile='profiles/mao', kind='switch', age=0, device='test-device'):
        command = {'id': str(uuid.uuid4()), 'profile': profile, 'kind': kind, 'device': device, 'createdAt': time.time() - age}
        data_dir = self.path / 'data'
        stage = data_dir / 'temp-command.json'
        stage.write_text(json.dumps(command)); stage.replace(data_dir / 'command.json')
        return command

    def wait_status(self, predicate, timeout=4):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            try:
                last = json.loads((self.path / 'data/bridge-status.json').read_text())
                if predicate(last):
                    return last
            except (OSError, json.JSONDecodeError):
                pass
            time.sleep(0.05)
        self.fail(f'Estado esperado não recebido: {last}')

    def test_switch_confirmation_and_cancel(self):
        command = self.command()
        self.assertEqual(self.receive(), {'event': 'switchToProfile', 'context': 'test-context', 'device': 'test-device', 'payload': {'profile': 'profiles/mao', 'page': 0}})
        self.wait_status(lambda s: s['commandState'] == 'sent')
        self.send({'event': 'willAppear', 'device': 'test-device', 'action': 'com.alebialowas.edendeck.control', 'payload': {'settings': {'profile': 'mao'}}})
        result = self.wait_status(lambda s: s['commandState'] == 'confirmed')
        self.assertEqual(result['commandID'], command['id'])
        self.assertEqual(result['activeProfiles']['test-device'], 'profiles/mao')
        same = self.command()
        self.wait_status(lambda s: s['commandID'] == same['id'] and s['commandState'] == 'confirmed')
        self.assertFalse(select.select([self.conn], [], [], 0.05)[0])
        self.send({'event': 'willDisappear', 'device': 'test-device', 'action': 'com.alebialowas.edendeck.control'})
        self.command(profile='profiles/pe')
        self.receive()
        cancel = self.command(kind='cancel', profile='')
        self.wait_status(lambda s: s['commandID'] == cancel['id'] and s['commandState'] == 'cancelled')
        self.command(profile='profiles/mao')
        self.assertEqual(self.receive()['payload']['profile'], 'profiles/mao')

    def test_mobile_switch_uses_variant_and_exact_device(self):
        status = self.wait_status(lambda s: len(s['devices']) == 2)
        self.assertEqual({d['type'] for d in status['devices']}, {0, 3})
        command = self.command(device='mobile-device')
        self.assertEqual(self.receive(), {'event': 'switchToProfile', 'context': 'test-context', 'device': 'mobile-device', 'payload': {'profile': 'profiles/mobile-mao', 'page': 0}})
        # Another device or the physical profile must not confirm the phone command.
        for device, key in [('test-device', 'mao'), ('mobile-device', 'mao')]:
            self.send({'event': 'willAppear', 'device': device, 'action': 'com.alebialowas.edendeck.control', 'payload': {'settings': {'profile': key}}})
        self.wait_status(lambda s: s['commandID'] == command['id'] and s['commandState'] == 'sent')
        self.send({'event': 'willAppear', 'device': 'mobile-device', 'action': 'com.alebialowas.edendeck.control', 'payload': {'settings': {'profile': 'mobile-mao'}}})
        result = self.wait_status(lambda s: s['commandState'] == 'confirmed')
        self.assertEqual(result['activeProfiles']['mobile-device'], 'profiles/mao')
        same = self.command(device='mobile-device')
        self.wait_status(lambda s: s['commandID'] == same['id'] and s['commandState'] == 'confirmed')
        self.assertFalse(select.select([self.conn], [], [], 0.05)[0])

    def test_mobile_disconnect_reconnect_and_change(self):
        self.command(device='mobile-device')
        self.receive()
        self.send({'event': 'deviceDidDisconnect', 'device': 'mobile-device'})
        self.wait_status(lambda s: s['commandState'] == 'error' and len(s['devices']) == 1)
        for event in ['deviceDidConnect', 'deviceDidChange']:
            self.send({'event': event, 'device': 'mobile-device', 'deviceInfo': {'name': 'Phone again', 'type': 3, 'size': {'columns': 5, 'rows': 3}}})
            status = self.wait_status(lambda s: len(s['devices']) == 2)
            self.assertEqual(sum(d['id'] == 'mobile-device' for d in status['devices']), 1)
        self.command(device='mobile-device', profile='profiles/pe')
        self.assertEqual(self.receive()['payload']['profile'], 'profiles/mobile-pe')

    def test_missing_mobile_layout_rejected(self):
        self.send({'event': 'deviceDidChange', 'device': 'mobile-device', 'deviceInfo': {'name': 'Unknown layout', 'type': 3}})
        self.wait_status(lambda s: any(d['id'] == 'mobile-device' and 'columns' not in d for d in s['devices']))
        command = self.command(device='mobile-device')
        self.wait_status(lambda s: s['commandID'] == command['id'] and s['commandState'] == 'error')
        self.assertFalse(select.select([self.conn], [], [], 0.05)[0])

    def test_layout_change_cancels_pending_mobile_switch(self):
        self.command(device='mobile-device')
        self.receive()
        self.send({'event': 'deviceDidChange', 'device': 'mobile-device', 'deviceInfo': {'name': 'Phone', 'type': 3, 'size': {'columns': 3, 'rows': 2}}})
        self.wait_status(lambda s: s['commandState'] == 'error')
        self.send({'event': 'willAppear', 'device': 'mobile-device', 'action': 'com.alebialowas.edendeck.control', 'payload': {'settings': {'profile': 'mobile-mao'}}})
        self.wait_status(lambda s: s['commandState'] == 'error' and 'mobile-device' not in s['activeProfiles'])

    def test_small_mobile_layout_rejected(self):
        self.send({'event': 'deviceDidChange', 'device': 'mobile-device', 'deviceInfo': {'name': 'Small phone', 'type': 3, 'size': {'columns': 3, 'rows': 2}}})
        self.wait_status(lambda s: any(d.get('columns') == 3 for d in s['devices']))
        command = self.command(device='mobile-device')
        self.wait_status(lambda s: s['commandID'] == command['id'] and s['commandState'] == 'error')
        self.assertFalse(select.select([self.conn], [], [], 0.05)[0])

    def test_reject_expired_unknown_and_disconnected(self):
        for args in [{'age': 30}, {'profile': 'profiles/not-allowed'}, {'device': 'missing-device'}]:
            command = self.command(**args)
            self.wait_status(lambda s: s['commandID'] == command['id'] and s['commandState'] == 'error')
            self.assertFalse(select.select([self.conn], [], [], 0.05)[0])
        self.send({'event': 'deviceDidDisconnect', 'device': 'test-device'})
        self.wait_status(lambda s: all(d['id'] != 'test-device' for d in s['devices']))


if __name__ == '__main__':
    unittest.main()

