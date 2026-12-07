"""NIC qualification probe sender (session tool, vbng #506).
send.py <ifname> <dst-mac> [shapes...]
Each shape sends 32 flows (src ip and src port vary) forward, then the same flows
reversed (addresses and ports swapped). The source MAC encodes 02:00:<shape>:<dir>:<flow>:00
so the receiver's per-packet log can be grouped; MACs are not RSS input.
"""
import socket, struct, sys, time

def csum(b):
    if len(b) % 2: b += b"\0"
    s = sum(struct.unpack("!%dH" % (len(b)//2), b))
    while s >> 16: s = (s & 0xffff) + (s >> 16)
    return (~s) & 0xffff

def ip4(src, dst, proto, payload):
    h = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20+len(payload), 0, 0, 64, proto, 0, src, dst)
    h = h[:10] + struct.pack("!H", csum(h)) + h[12:]
    return h + payload

def ip6(src, dst, proto, payload):
    return struct.pack("!IHBB16s16s", 0x60000000, len(payload), proto, 64, src, dst) + payload

def udp(sp, dp): 
    d = b"osvbng-nicq".ljust(26, b"\0")
    return struct.pack("!HHHH", sp, dp, 8+len(d), 0) + d

def tcp(sp, dp):
    return struct.pack("!HHIIBBHHH", sp, dp, 1, 0, 0x50, 0x02, 8192, 0, 0) + b"\0"*14

def l3(kind, flow, rev):
    sp, dp = 10000 + flow*7, 443
    if kind.startswith("v4"):
        a = bytes([10, 1, flow, 2 + flow]); b = bytes([192, 0, 2, 1])
        proto, l4 = (6, tcp) if kind.endswith("tcp") else (17, udp)
        if rev: a, b, sp, dp = b, a, dp, sp
        return 0x0800, 0x0021, ip4(a, b, proto, l4(sp, dp))
    a = bytes.fromhex("20010db8000100000000000000000000")[:14] + bytes([flow, 2+flow])
    b = bytes.fromhex("20010db8ffff00000000000000000001")
    if rev: a, b, sp, dp = b, a, dp, sp
    return 0x86dd, 0x0057, ip6(a, b, 17, udp(sp, dp))

SHAPES = {  # id: (tags, pppoe, l3 kind)
  1: ([], False, "v4udp"), 2: ([], False, "v6udp"), 3: ([], False, "v4tcp"),
  4: ([(0x8100, 101)], False, "v4udp"),
  5: ([(0x8100, 101), (0x8100, 5)], False, "v4udp"),
  6: ([(0x88a8, 101), (0x8100, 5)], False, "v4udp"),
  7: ([(0x8100, 101), (0x8100, 5)], False, "v6udp"),
  8: ([], True, "v4udp"),
  9: ([(0x8100, 101), (0x8100, 5)], True, "v4udp"),
  10: ([(0x88a8, 101), (0x8100, 5)], True, "v6udp"),
  11: ([(0x8100, 101)], False, "v6udp"),
  12: ([(0x88a8, 101), (0x8100, 5)], False, "v6udp"),
}

def main():
    ifname, dst = sys.argv[1], bytes.fromhex(sys.argv[2].replace(":", ""))
    shapes = [int(x) for x in sys.argv[3:]] or sorted(SHAPES)
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW); s.bind((ifname, 0))
    for sh in shapes:
        tags, pppoe, kind = SHAPES[sh]
        for rev in (0, 1):
            for flow in range(32):
                et, ppp, pkt = l3(kind, flow, rev)
                f = dst + bytes([2, 0, sh, rev, flow, 0])
                for tpid, vid in tags: f += struct.pack("!HH", tpid, vid)
                if pppoe:
                    f += struct.pack("!HBBHHH", 0x8864, 0x11, 0, 1 + flow, len(pkt) + 2, ppp) + pkt
                else:
                    f += struct.pack("!H", et) + pkt
                s.send(f); time.sleep(0.002)
main()
