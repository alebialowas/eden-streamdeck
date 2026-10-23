#!/usr/bin/env python3
"""Wrap generated PNGs in Apple's ICNS container, without iconutil services."""
import struct
import sys
from pathlib import Path

source, target = map(Path, sys.argv[1:])
chunks = []
for kind, size in [('icp4', 16), ('icp5', 32), ('ic07', 128), ('ic08', 256), ('ic09', 512), ('ic10', 1024)]:
    name = f'icon_{size}x{size}.png' if size != 1024 else 'icon_512x512@2x.png'
    data = (source / name).read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', data[16:24]) != (size, size):
        raise ValueError('PNG inválido para o ícone.')
    chunks.append(kind.encode() + struct.pack('>I', len(data) + 8) + data)
body = b''.join(chunks)
target.write_bytes(b'icns' + struct.pack('>I', len(body) + 8) + body)
