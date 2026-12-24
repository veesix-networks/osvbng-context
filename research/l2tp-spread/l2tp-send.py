#!/usr/bin/env python3
# Copyright 2026 The osvbng Authors
# Licensed under the GNU Affero General Public License v3.0 or later.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""L2TP data frames of ONE tunnel (one 5-tuple, one tunnel id), 256 calls
a kind, out of an interface. The frame's length is 200 + the call's
index and the source MAC's last octet is the kind, so a receiver that
prints length and queue shows where each call arrived.

    l2tp-send.py <ifname> <dst-mac> [kinds...] [--count N] [--sid-shift S]

The session id of call i is (0xA5 << 8 | i) by default: the low octet
is what a card is asked to read. --hi puts i in the high octet.
"""
import socket, struct, sys

# --dst2 sends to another address than the tunnel's, which no rule should steer
DST = 9 if "--dst2" in sys.argv else 1

def csum(b):
    s = sum(struct.unpack("!%dH" % (len(b) // 2), b))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF

def v4(payload, frag=0):
    h = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), 7, frag, 64, 17, 0,
                    bytes([192, 0, 2, 1]), bytes([198, 51, 100, DST]))
    return h[:10] + struct.pack("!H", csum(h)) + h[12:] + payload

def v6(payload):
    return struct.pack("!IHBB16s16s", 0x60000000, len(payload), 17, 64,
                       bytes.fromhex("20010db8000000000000000000000001"),
                       bytes.fromhex("20010db80000000000000000000000%02x" % (DST + 1))) + payload

def udp(payload, sport=1701, dport=1701):
    return struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload

def l2tp(tid, sid, lbit, sbit, obit, inner):
    flags = 0x0002 | (0x4000 if lbit else 0) | (0x0800 if sbit else 0) | (0x0200 if obit else 0)
    body = struct.pack("!HH", tid, sid)
    if sbit:
        body += struct.pack("!HH", sid & 0xff, 0)
    if obit:
        body += struct.pack("!H", 0)
    body += inner
    if lbit:
        return struct.pack("!HH", flags, 4 + len(body)) + body
    return struct.pack("!H", flags) + body

TAGS = {
    "u": b"", "t": struct.pack("!HH", 0x8100, 100),
    "q": struct.pack("!HHHH", 0x8100, 100, 0x8100, 200),
    "a": struct.pack("!HHHH", 0x88a8, 100, 0x8100, 200),
}
# kind: (id, tags, ipver, L, S, O)
KINDS = {
    "v4-u": (1, "u", 4, 0, 0, 0), "v4-u-L": (2, "u", 4, 1, 0, 0),
    "v4-u-S": (3, "u", 4, 0, 1, 0), "v4-u-LS": (4, "u", 4, 1, 1, 0),
    "v4-t": (5, "t", 4, 0, 0, 0), "v4-q": (6, "q", 4, 0, 0, 0),
    "v4-a": (7, "a", 4, 0, 0, 0), "v6-u": (8, "u", 6, 0, 0, 0),
    "v6-u-L": (9, "u", 6, 1, 0, 0), "v6-t": (10, "t", 6, 0, 0, 0),
    "v6-q": (11, "q", 6, 0, 0, 0), "v6-a": (12, "a", 6, 0, 0, 0),
    "v4-t-L": (13, "t", 4, 1, 0, 0), "v4-q-L": (14, "q", 4, 1, 0, 0),
    "v4-a-L": (15, "a", 4, 1, 0, 0), "v4-u-O": (16, "u", 4, 0, 0, 1),
}

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    hi = "--hi" in sys.argv
    code = "--code" in sys.argv
    top = "--top" in sys.argv
    tid = 0x1230 if code else (0x0234 if top else 0x1234)
    ifname, dst = args[0], bytes.fromhex(args[1].replace(":", ""))
    kinds = args[2:] or list(KINDS)
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
    s.bind((ifname, 0))
    n = 0
    times = next((int(a[8:]) for a in sys.argv if a.startswith("--times=")), 1)
    for k in kinds * times:
        kid, tags, ver, L, S, O = KINDS[k]
        src = bytes([0x02, 0, 0, 0, 0, kid])
        for i in range(256):
            sid = (i << 8 | 0xA5) if hi else (0xA5 << 8 | i)
            if code:
                # the low nibble names the worker, 1 to 8; zero is never a call's
                sid = (i << 4) | ((i % 8) + 1)
            if top:
                # the top nibble names the worker, 1 to 8; a tunnel id's is zero
                sid = (((i % 8) + 1) << 12) | (i * 13 & 0x0fff)
            # inner: PPP ff03 0021 and filler, sized so the frame is 200 + i
            hdr = l2tp(tid, sid, L, S, O, b"")
            fixed = 14 + len(TAGS[tags]) + (20 if ver == 4 else 40) + 8 + len(hdr)
            inner = (b"\xff\x03\x00\x21" + bytes(600))[: 200 + i - fixed]
            p = l2tp(tid, sid, L, S, O, inner)
            ipp = v4(udp(p)) if ver == 4 else v6(udp(p))
            et = struct.pack("!H", 0x0800 if ver == 4 else 0x86dd)
            s.send(dst + src + TAGS[tags] + et + ipp)
            n += 1
    if "--other" in sys.argv:
        for i in range(256):
            pay = bytes(200 + i - 14 - 20 - 8)
            ipp = v4(udp(pay, 1024 + i * 7, 5000))
            s.send(dst + bytes([2, 0, 0, 0, 0, 0x20]) + b"\x08\x00" + ipp); n += 1
    print("sent", n)

main()
