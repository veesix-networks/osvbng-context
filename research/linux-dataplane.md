# Research note: a native Linux dataplane (the kernel and eBPF, without VPP)

Written before implementation, per ADR 0024. A first pass: the
kernel's rules that decide the design are read and cited; the parts
marked "not read" block the design doc, not this note's direction.

- Issue: osvbng #943
- Phase 1 step or work package: none; a candidate, not scheduled
- Feeds ADRs: none yet; the licence of eBPF programs is the first

## Question

Could a UP forward subscribers with the Linux kernel and eBPF programs
in place of VPP, near enough to the VPP driver's feature set that the
existing lab suites measure it, and without a kernel device per
subscriber? It is wanted for two reasons. It is the cheapest second
real dataplane, so it is where the driver boundary gets proven
(research/second-dataplane.md). And it would let osvbng run where VPP
and DPDK fit poorly: a cloud instance, a small machine, a development
rig. Nobody is blocked today; without it the decision whether to build
any second southbound is made without evidence.

VPP stays the reference dataplane. This driver is held to rule 4 like
any other: its packet path is measured before it merges, and what it
cannot carry is said in figures.

## Sources read

Linux v6.12, excerpts in
research/specs/linux/kernel-bpf-for-a-dataplane-excerpts.md:

- `include/linux/license.h`, whole.
- `kernel/bpf/syscall.c` line 2794, `kernel/bpf/verifier.c` lines
  10453 to 10457: the licence read at load and enforced per helper.
- `net/core/filter.c` and `kernel/bpf/ringbuf.c`: the `gpl_only`
  member of fifteen helper protos.
- `Documentation/bpf/bpf_licensing.rst`, whole.
- `include/uapi/linux/bpf.h`: `bpf_skb_vlan_push`, `bpf_skb_vlan_pop`,
  `bpf_fib_lookup`.
- `Documentation/bpf/map_lpm_trie.rst`, `map_hash.rst`.
- `net/sched/sch_fq.c` lines 527 to 562.
- `Documentation/networking/ppp_generic.rst` lines 10 to 40.

osvbng: research/second-dataplane.md and what it read. RFC 826, 4861,
5227 and 1661 are in the corpus and are the slow path's sources, not
this note's.

Not read, each named where it matters below: how a tc program and an
XDP program see a frame whose tag the card stripped; whether a frame
sent on a packet socket passes a tc egress program; map pinning and
what survives the loading process; the kernel's PPPoE and L2TP data
paths beyond the unit being an interface; netfilter's NAT against
osvbng's NAT pools; the traffic control classes a hierarchy would
need; switchdev and tc offload into a switch chip; any measurement of
packets a second.

## What the kernel settles

**The licence.** A program declares a licence string when it is
loaded, and the kernel takes six strings as GPL compatible: "GPL",
"GPL v2", "GPL and additional rights", "Dual BSD/GPL", "Dual MIT/GPL",
"Dual MPL/GPL" (`license.h`). A helper marked `gpl_only` is refused to
any other program at verification. AGPL is not among the strings. The
kernel's own document says a program may be under another licence if
it calls no GPL-only helper, and that a GPL program and an application
under another licence in one package can coexist "because they are
separate executable processes".

Which helpers this dataplane would call are GPL only, read from the
source:

| Use | Helper | gpl_only |
| --- | --- | --- |
| Push and pop a tag | bpf_skb_vlan_push, bpf_skb_vlan_pop | false |
| Send out of another device | bpf_redirect, bpf_redirect_neigh | false |
| Grow or shrink headers (PPPoE) | bpf_skb_adjust_room, bpf_skb_change_head | false |
| Set a departure time | bpf_skb_set_tstamp | false |
| Hand a frame to user space | bpf_ringbuf_output | false |
| Hand a frame to user space | bpf_perf_event_output | true |
| Ask the kernel's FIB and neighbours | bpf_fib_lookup | true |

So a design that lets the kernel route and only handles tags around it
calls no GPL-only helper. A fast path that forwards from the program
itself needs `bpf_fib_lookup` and with it a GPL-compatible licence.
That is a decision for an ADR before the first program is written, not
a detail: the programs would be the one part of osvbng that is not
AGPL, or the fast path is given up.

**The subscriber as a map entry.** A longest-prefix-match map takes an
IPv4 or IPv6 prefix as its key and any value (`map_lpm_trie.rst`); a
hash map takes a composite key, and its per-CPU variant keeps "a
separate value slot per CPU" (`map_hash.rst`). An address, a framed
route and a delegated prefix can therefore all lead to one
subscriber's entry, and counters can be kept without a lock. No device
is involved.

**Tags.** `bpf_skb_vlan_push` pushes a tag of protocol 0x8100 or
0x88a8 and `bpf_skb_vlan_pop` removes one; each changes the packet
buffer. Two calls make or remove a QinQ pair.

**Routing from a program.** `bpf_fib_lookup` searches the kernel's
tables, optionally a named table (`BPF_FIB_LOOKUP_TBID`, a VRF's), and
then the neighbour table; on success it returns the egress device and
both MACs, and otherwise a code saying the packet "needs assist from
full stack". A program can therefore forward what is resolved and
leave the rest to the kernel, which resolves the neighbour. A packet
for an unresolved neighbour is not lost.

**Shaping without a queue per subscriber.** The fq qdisc sends a
packet at the time its `tstamp` names (`sch_fq.c` 547 to 559), and
`bpf_skb_set_tstamp` is how a program sets one. A rate held in the
subscriber's entry becomes a departure time for each packet.

**PPP in the kernel is a device per session.** The generic PPP layer's
unit is "the network interface unit (ppp0 etc.)". Using the kernel's
PPPoE therefore brings back the device per subscriber this note sets
out to avoid.

## Requirement ledger

What the kernel requires of this driver. The driver also owes every
row of research/second-dataplane.md's ledger.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| LNX-1 | A program that calls a GPL-only helper declares one of the six licence strings the kernel takes as GPL compatible | include/linux/license.h; verifier.c 10453-10457 | open | - |
| LNX-2 | A program checks its packet pointers again after a tag push, a tag pop or a header resize | include/uapi/linux/bpf.h 2169-2173 | open | - |
| LNX-3 | A longest-prefix-match map is created with BPF_F_NO_PREALLOC | Documentation/bpf/map_lpm_trie.rst | open | - |
| LNX-4 | A FIB lookup that returns a code above zero hands the packet to the kernel's stack; it is never dropped for that | include/uapi/linux/bpf.h 3411-3416 | open | - |
| LNX-5 | A departure time is honoured only under the fq qdisc, and one beyond fq's horizon is capped or dropped by its setting | net/sched/sch_fq.c 527-562 | open | - |
| LNX-6 | No kernel device is made per subscriber; PPPoE is not carried on the kernel's PPP units | rule 9; Documentation/networking/ppp_generic.rst | open | - |

## Options the sources leave open, and the choice proposed

**L1. Who routes.** Two shapes, and they are stages of one design, not
alternatives.

- The kernel routes. Downstream, the kernel's own route and neighbour
  bring the packet to the access port, and a tc program at its egress
  finds the subscriber by destination in the map and pushes the two
  tags. Upstream, a tc program at the access port's ingress finds the
  subscriber by port, tags and source address, pops the tags and
  passes the packet to the kernel. A miss is dropped and counted,
  which is the source filter. Routes, VRFs, MPLS, VXLAN and whatever
  FRR installs work as the kernel has them, with no mirror.
- The program forwards. The same map, read from XDP or tc, with
  `bpf_fib_lookup` and a redirect, and the kernel's stack only for
  what the lookup hands back.

Proposed: the first shape first. It calls no GPL-only helper, it is
the smaller program, and it is correct before it is fast. The second
is added where a measurement says the first is the limit.

**L2. How control packets reach the agent.** A ring buffer written by
the ingress program (`bpf_ringbuf_output`, not GPL only), carrying the
frame with its port and tags, metered in the program by `PuntPolicer`.
A packet socket with a filter is the alternative and is what the
spike's stand-in daemon used; it loses the arrival's outer tag to the
kernel unless auxiliary data is read. Proposed: the ring buffer.
Inject is a raw frame on a packet socket. Not read: whether that frame
passes the egress program, which must then leave a frame that already
carries its tags alone.

**L3. The key for downstream.** The destination address by longest
prefix, not the destination MAC. A framed route and a delegated prefix
find the subscriber, and two subscribers with one MAC on different
circuits do not collide.

**L4. PPPoE.** The same two programs add and remove the PPPoE and PPP
headers, keyed by port, tags, MAC and session id; discovery, LCP,
authentication and the NCPs are punted; LCP echo is answered by the
agent's slow path (research/second-dataplane.md, O3). The kernel's
PPPoE is not used (LNX-6). L2TP in both roles and CGNAT are not
designed here: each needs its own reading of the kernel before a
choice.

**L5. Resilience.** The group's state is a map the programs read:
on a backup member the ingress program passes nothing addressed to the
virtual MAC and the egress program sends nothing from it (SB-8). The
agent writes the state in the step that changes it. Whether the
kernel's own ARP and ND can be kept from answering for the gateway on
the access port without a device per group is not read, and is the
first thing to prove.

**L6. Shaping.** Departure times under fq for a subscriber's rate. A
hierarchy (`qos_hierarchy`) and class queues (`qos_scheduler`) are not
designed; the driver does not advertise them until they are.

**L7. What it is advertised as.** `Capabilities.dataplane` "linux",
and each capability only when its mechanism exists and a suite proves
it. `max_sessions` from the maps' sizes.

## v0 behaviour and audited defects

v0 had no dataplane but VPP. Nothing to carry over or avoid.

## Oracles and real equipment

Nothing is measured. The stand-in daemon of the spike
(`internal/dataplane/nosaic/wire` on branch `spike/nosaic-dataplane`)
carried one IPoE subscriber's DHCP and ARP over a kernel interface
with a packet socket, and showed only that the kernel hides the outer
tag from such a socket unless auxiliary data is asked for.

The oracles are the ones the VPP driver has: BNG Blaster over veth
pairs in the lab suites, which need no card. What a card does to a
double-tagged frame before a program sees it (tag stripping, the
receive hash) is known for VPP's drivers
(design/qualified-hardware.md) and not for the kernel's.

## No-lock-in and resilience answers

1. A second access protocol: PPPoE is L4, in the same programs and the
   same map. A protocol the programs do not know is refused at
   admission by its capability.
2. A second transport: VXLAN, MPLS and L3VPN are the kernel's and
   FRR's under L1's first shape. Not proven.
3. A non-VPP UP: this is one.
4. Hardcoded policy: none intended. Punt rates are `PuntPolicer`'s,
   rates are the session's.
5. Resilience: L5. The exit test is a group of one VPP member and one
   Linux member switched over both ways with no loss beyond what two
   VPP members lose.

## Exit

For this note: every "not read" above read from the kernel's source
into research/specs/linux/, the licence ADR written, L5 proven on a
veth pair before anything else is built.

For the driver, in stages, each closing with the suites named and
with the decision to go on taken after the third:

1. IPoE, IPv4 and IPv6, any-inner, in a resilience group with a VPP
   member: tests/81-any-inner-vlan and the switchover cases of the
   IPoE suites with the Linux driver as one member.
2. PPPoE with the agent's LCP echo: the PPPoE suites.
3. Accounting and a subscriber's rate: the accounting and policer
   cases.
4. Decide. L2TP, CGNAT, hierarchy and the acceptance suite
   (tests/60-acceptance) follow only if the answer is to go on.
