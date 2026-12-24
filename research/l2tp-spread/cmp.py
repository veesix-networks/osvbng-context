#!/usr/bin/env python3
# Copyright 2026 The osvbng Authors
# Licensed under the GNU Affero General Public License v3.0 or later.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""cmp.py show <log> | cmp.py same <logA> <logB>
A frame is (source MAC, destination MAC, length, RSS hash); where it
arrived is its queue. show prints, a kind a line (the source MAC's
first octets), frames a queue. same says whether every frame that is
not L2TP of the coded tunnel (source 02:00:00:00:00:xx) arrived on the
same queue in both runs."""
import re, sys, collections
def load(p):
    out = collections.Counter()
    for line in open(p, errors="replace"):
        m = re.search(r"src=([0-9A-F:]{17}) - dst=([0-9A-F:]{17}) .*? length=(\d+) ", line)
        q = re.search(r"Receive queue=0x([0-9a-f]+)", line)
        if not m or not q: continue
        if not m.group(1).startswith("02:"): continue
        h = re.search(r"RSS hash=(0x[0-9a-f]+)", line)
        out[(m.group(1), m.group(2), int(m.group(3)), int(q.group(1), 16))] += 1
    return out
def kind(src):
    return src[:8] if src.startswith("02:5A") else "l2tp " + src[-2:]
if sys.argv[1] == "show":
    by = collections.defaultdict(collections.Counter); bad = collections.Counter()
    for (s, d, l, q), n in load(sys.argv[2]).items():
        by[kind(s)][q] += n
        if s.startswith("02:00:00:00:00:") and int(s[-2:], 16) < 0x20 and (l - 200) % 8 != q: bad[kind(s)] += n
    for k in sorted(by):
        c = by[k]; nq = 8
        print("%-12s %4d frames  %s  %s" % (k, sum(c.values()), " ".join("%3d" % c[i] for i in range(nq)),
              ("off its worker: %d" % bad[k]) if k.startswith("l2tp") else ""))
else:
    a, b = load(sys.argv[2]), load(sys.argv[3])
    fa = {k: v for k, v in a.items() if k[0].startswith("02:5A")}
    fb = {k: v for k, v in b.items() if k[0].startswith("02:5A")}
    moved = [k for k in set(fa) | set(fb) if fa.get(k) != fb.get(k)]
    print("frames compared: %d and %d; frames whose queue differs: %d" % (sum(fa.values()), sum(fb.values()), len(moved)))
    for k in sorted(moved)[:10]: print("  ", k, fa.get(k), fb.get(k))
