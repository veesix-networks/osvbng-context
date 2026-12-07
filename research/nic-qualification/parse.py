"""Group testpmd 'set verbose 1' rx lines by the probe's source MAC."""
import re, sys, collections
NAMES = {1:"untagged v4 udp",2:"untagged v6 udp",3:"untagged v4 tcp",4:"1 tag 8100 v4 udp",5:"qinq 8100,8100 v4 udp",
 6:"qinq 88a8,8100 v4 udp",7:"qinq 8100,8100 v6 udp",8:"pppoe v4 untagged",9:"qinq 8100,8100 pppoe v4",10:"qinq 88a8,8100 pppoe v6",
 11:"1 tag 8100 v6 udp",12:"qinq 88a8,8100 v6 udp"}
txt = open(sys.argv[1], errors="replace").read()
rec = collections.defaultdict(dict); ptype = {}
parts = re.split(r"port \d+/queue (\d+): received \d+ packets", txt)
for i in range(1, len(parts), 2):
    q = int(parts[i])
    for m in re.finditer(r"src=02:00:([0-9A-Fa-f]{2}):([0-9A-Fa-f]{2}):([0-9A-Fa-f]{2}):00(.*?)(?=\n\s*src=|\Z)", parts[i+1], re.S):
        sh, rev, flow, rest = int(m[1],16), int(m[2],16), int(m[3],16), m[4]
        h = re.search(r"RSS hash=(0x[0-9a-fA-F]+)", rest)
        rec[sh][(rev, flow)] = (q, h[1] if h else None)
        p = re.search(r"hw ptype: ([^-\n]*)", rest)
        if p: ptype[sh] = p[1].strip()
print("| shape | rx fwd/rev | hashed | distinct hashes fwd | queues used fwd | fwd==rev hash | fwd==rev queue | hw ptype |")
for sh in sorted(rec):
    r = rec[sh]; fwd = {f:v for (d,f),v in r.items() if d==0}; rv = {f:v for (d,f),v in r.items() if d==1}
    hashed = sum(1 for v in fwd.values() if v[1]); dh = len({v[1] for v in fwd.values() if v[1]})
    qs = collections.Counter(v[0] for v in fwd.values())
    sym = sum(1 for f in fwd if f in rv and fwd[f][1] and fwd[f][1]==rv[f][1])
    symq = sum(1 for f in fwd if f in rv and fwd[f][0]==rv[f][0])
    both = sum(1 for f in fwd if f in rv)
    print(f"| {sh} {NAMES.get(sh,'?')} | {len(fwd)}/{len(rv)} | {hashed} | {dh} | {dict(sorted(qs.items()))} | {sym}/{both} | {symq}/{both} | {ptype.get(sh,'-')} |")
