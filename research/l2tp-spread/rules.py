#!/usr/bin/env python3
# Copyright 2026 The osvbng Authors
# Licensed under the GNU Affero General Public License v3.0 or later.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""testpmd rules that give a card one L2TP tunnel's calls a queue each,
as measured in research/l2tp-one-tunnel-every-worker.md.

    rules.py i40e <queues> [qinq]
    rules.py mlx5 <queues>

A session id's top four bits are its bucket, 1 to 15, and a tunnel id's
are zero. A bucket's queue is (bucket - 1) % queues. The i40e rules
read four bits at both places the session id can be (rfc2661 3.1: the
length field moves it); with "qinq", also behind 0x8100, 0x8100 over
IPv4, through the layer 2 payload. The mlx5 rules read the header as a
VXLAN one, which needs UDP port 1701 registered with the firmware as a
VXLAN port (a kernel vxlan device with dstport 1701).
"""
import sys


def i40e(q, qinq):
    for ip in ("ipv4", "ipv6"):
        for c in range(1, 16):
            for x in range(16):
                yield "flow create 0 ingress pattern eth / %s / udp dst is 1701 / raw relative is 1 offset is 4 pattern_hex spec %x000%x000 pattern_hex mask f000f000 / end actions queue index %d / end" % (ip, c, x, (c - 1) % q)
            yield "flow create 0 ingress pattern eth / %s / udp dst is 1701 / raw relative is 1 offset is 4 pattern_hex spec 0000%x000 pattern_hex mask f000f000 / end actions queue index %d / end" % (ip, c, (c - 1) % q)
    if not qinq:
        return
    # Payload is counted from the inner TCI: ethertype at 2, the UDP
    # destination port at 26, the ids at 36.
    rule = "flow create 0 ingress pattern eth / raw relative is 1 offset is 2 pattern_hex spec 0800 pattern_hex mask ffff / raw relative is 1 offset is 22 pattern_hex spec 06a5 pattern_hex mask ffff / raw relative is 1 offset is 8 pattern_hex spec %s pattern_hex mask f000f000 / end actions queue index %d / end"
    for c in range(1, 16):
        for x in range(16):
            yield rule % ("%x000%x000" % (c, x), (c - 1) % q)
        yield rule % ("0000%x000" % c, (c - 1) % q)


def mlx5(q):
    qs = " ".join(map(str, range(q)))
    for n, ip in enumerate(("ipv4", "ipv6")):
        a, b = 30 + 2 * n, 31 + 2 * n
        for v in range(256):
            c = v >> 4
            if c:
                yield "flow create 0 ingress group %d pattern eth / %s / udp dst is 1701 / vxlan vni spec %d vni mask %d / end actions queue index %d / end" % (a, ip, v << 16, 0xFF0000, (c - 1) % q)
                yield "flow create 0 ingress group %d pattern eth / %s / udp dst is 1701 / vxlan vni spec %d vni mask %d / end actions queue index %d / end" % (b, ip, v, 0xFF, (c - 1) % q)
            else:
                yield "flow create 0 ingress group %d pattern eth / %s / udp dst is 1701 / vxlan vni spec %d vni mask %d / end actions jump group %d / end" % (a, ip, v << 16, 0xFF0000, b)
        for g in (a, b):
            yield "flow create 0 ingress group %d priority 1 pattern eth / %s / end actions rss types %s %s-udp end queues %s end / end" % (g, ip, ip, ip, qs)
        yield "flow create 0 ingress pattern eth / %s / udp dst is 1701 / end actions jump group %d / end" % (ip, a)


if __name__ == "__main__":
    q = int(sys.argv[2])
    print("\n".join(i40e(q, "qinq" in sys.argv) if sys.argv[1] == "i40e" else mlx5(q)))
