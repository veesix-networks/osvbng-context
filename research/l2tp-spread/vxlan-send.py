#!/usr/bin/env python3
# Copyright 2026 The osvbng Authors
# Licensed under the GNU Affero General Public License v3.0 or later.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""vxlan-send.py <if> <dst-mac> <udp-port>: 256 VXLAN flows as a VTEP sends them, a source port a flow."""
import socket, struct, sys
def csum(b):
    s = sum(struct.unpack("!%dH" % (len(b) // 2), b))
    while s >> 16: s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF
def v4(src, dst, p):
    h = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(p), 0, 0, 64, 17, 0, src, dst)
    return h[:10] + struct.pack("!H", csum(h)) + h[12:] + p
def udp(s, d, p): return struct.pack("!HHHH", s, d, 8 + len(p), 0) + p
s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW); s.bind((sys.argv[1], 0))
dst = bytes.fromhex(sys.argv[2].replace(":", ""))
for i in range(256):
    inner = bytes([2, 0, 0, 1, 0, i]) + bytes([2, 0, 0, 2, 0, i]) + b"\x08\x00" + v4(bytes([10, 7, 0, i]), bytes([10, 7, 1, i]), udp(1000 + i, 2000, b"v" * 30))
    s.send(dst + bytes([2, 0, 0, 0, 0, 0x30]) + b"\x08\x00" + v4(bytes([192, 0, 2, 1]), bytes([198, 51, 100, 1]), udp(49152 + i * 37, int(sys.argv[3]), struct.pack("!II", 0x08000000, 77 << 8) + inner)))
