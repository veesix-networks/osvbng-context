#!/usr/bin/env python3
# Copyright 2026 The osvbng Authors
# Licensed under the GNU Affero General Public License v3.0 or later.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One L2TP tunnel's data at a rate, from TRex port 0, counted back on
port 1 (research/l2tp-one-tunnel-every-worker.md).

    l2tp_lns.py <dut-mac0> <first-id> <last-id> <frame-size> <mpps> <seconds>

Every frame is the same tunnel: 192.0.2.1 to 198.51.100.1, UDP 1701 to
1701, tunnel id 564. The session id rises a frame through the range and
the subscriber's address follows it (10.9.<high>.<low>), so the box's
session check passes and the inner packet is routed to port 1.
Prints one JSON line: frames sent, received, lost, and the rates.
"""
import json, struct, sys, time

sys.path.insert(0, "/opt/trex/automation/trex_control_plane/interactive")
from trex.stl.api import *

mac, first, last, size, mpps, secs = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3], 0), int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
inner = IP(src="10.9.16.0", dst="203.0.113.1") / UDP(sport=1025, dport=1025)
l2tp = struct.pack("!HHHHH", 0x0002, 564, first, 0xFF03, 0x0021)
import os
TAGS = [int(t) for t in os.environ.get("TAGS", "").split(",") if t]
eth = Ether(dst=mac)
for t in TAGS:
    eth = eth / Dot1Q(vlan=t)
T = 4 * len(TAGS)
base = eth / IP(src="192.0.2.1", dst="198.51.100.1") / UDP(sport=1701, dport=1701, chksum=0) / Raw(l2tp) / inner
pad = max(0, size - 4 - len(base))
pkt = base / Raw(b"x" * pad)
vm = STLScVmRaw([
    # Any session a frame, as calls are mixed on a wire. A fixed step
    # through the range meets the box's own arithmetic on the id.
    STLVmFlowVar(name="x", min_value=first, max_value=last, size=2, op="random"),
    STLVmWrFlowVar(fv_name="x", pkt_offset=46 + T),
    STLVmWrFlowVar(fv_name="x", pkt_offset=66 + T),
    STLVmFixIpv4(offset=52 + T),
])
c = STLClient()
c.connect()
try:
    c.reset(ports=[0, 1])
    c.set_port_attr(ports=[0, 1], promiscuous=True)
    c.add_streams(STLStream(packet=STLPktBuilder(pkt=pkt, vm=vm), mode=STLTXCont(pps=mpps * 1e6)), ports=[0])
    if len(sys.argv) > 7 and float(sys.argv[7]):
        # beside the tunnel, plain routed IP from 65,536 sources at the rate given: what the card hashes itself
        ip = Ether(dst=mac) / IP(src="100.64.0.0", dst="203.0.113.1") / UDP(sport=1025, dport=1025)
        ip = ip / Raw(b"y" * max(0, size - 4 - len(ip)))
        ipvm = STLScVmRaw([STLVmFlowVar(name="s", min_value=0, max_value=65535, size=2, op="inc", step=7919),
                           STLVmWrFlowVar(fv_name="s", pkt_offset=28), STLVmFixIpv4(offset=14)])
        c.add_streams(STLStream(packet=STLPktBuilder(pkt=ip, vm=ipvm), mode=STLTXCont(pps=float(sys.argv[7]) * 1e6)), ports=[0])
    if len(sys.argv) > 8:
        # one call grown to an elephant: <session id> at <mpps>, beside the others
        eid, erate = int(sys.argv[8], 0), float(sys.argv[9])
        b = bytearray(bytes(pkt)); b[46:48] = struct.pack("!H", eid); b[66:68] = struct.pack("!H", eid)
        ep = Ether(bytes(b)); del ep[IP].chksum
        inner_e = IP(src="10.9.%d.%d" % (eid >> 8, eid & 255), dst="203.0.113.1") / UDP(sport=1025, dport=1025)
        ep = Ether(dst=mac) / IP(src="192.0.2.1", dst="198.51.100.1") / UDP(sport=1701, dport=1701, chksum=0) / Raw(struct.pack("!HHHHH", 2, 564, eid, 0xFF03, 0x21)) / inner_e / Raw(b"x" * pad)
        c.add_streams(STLStream(packet=STLPktBuilder(pkt=ep), mode=STLTXCont(pps=erate * 1e6)), ports=[0])
    c.clear_stats()
    c.start(ports=[0], duration=secs, force=True)
    c.wait_on_traffic(ports=[0])
    time.sleep(1.5)
    s = c.get_stats()
    tx, rx = s[0]["opackets"], s[1]["ipackets"]
    print(json.dumps({"ids": "%#x-%#x" % (first, last), "frame": size, "asked_mpps": mpps, "seconds": secs,
                      "sent": tx, "received": rx, "lost": tx - rx,
                      "sent_mpps": round(tx / secs / 1e6, 3), "sent_gbps_l1": round(tx * (size + 20) * 8 / secs / 1e9, 2),
                      "gen_rx_missed": s[1].get("rx_discards", s[1].get("ierrors"))}))
finally:
    c.disconnect()
