# Research note: a dataplane restart that does not take the kernel's interfaces with it (routing stack, linux-cp, the agent)

- Date: 2026-12-18
- Author: Brandon with Claude
- Issue: osvbng #585 (the reporter's restart tests), then Brandon's
  instruction of 2026-12-18: every second between a dataplane restart
  and the path being back is accounted for by name, and none is
  answered with a timer (osvbng CLAUDE.md, rule 14)
- Spec corpus: `research/specs/` (rfc2328, rfc5036, rfc7552, rfc4271)

## Question

When VPP restarts on a user plane, why is the routed path back only 13
seconds to 3 minutes later when VPP itself is back in under 3, and
what has to be true for a restart to cost the network only the time
VPP is actually away?

## Sources read

- Measurements on bigboi, 2026-12-18, tests/25-l3vpn and tests/12-routing
  labs, main at osvbng #741: `ip -ts monitor all` in the member's
  dataplane namespace, FRR `log file` with millisecond timestamps and
  `debug ospf nsm|ism`, `debug mpls ldp event|discovery hello
  recv|messages`, `debug bgp neighbor-events` on the member, the P and
  the PE, the agent's own log, `ss -tnoi` on the P, and one capture
  with the host's tcpdump through `nsenter` (the lab images carry no
  tcpdump).
- VPP 26.06 with osvbng-vpp's queue at 0014: `src/plugins/tap/tap.c`
  (`tap_create_if`, `TAP_FLAG_PERSIST`, `TAP_FLAG_ATTACH`),
  `src/plugins/linux-cp/lcp_interface.c` (`lcp_itf_pair_create`, the
  tap arguments), `lcp_nl.c`.
- FRR 10.7.1: `ldpd/hello.c`, `ldpd/neighbor.c`; ospfd's `show ip ospf`.
- osvbng: `internal/agent/retry.go`, `internal/dataplane/vpp/launch.go`.
- `research/up-dataplane-restart.md` (ledger DPR, ADR 0049): the
  operator's restart action and its two-member procedure. It settles
  who restarts the dataplane and when; this note is about what the
  restart, asked for or not, does to the routing stack. ADR 0038 point
  10: FRR is kept across a dataplane restart.

## What happens today, second by second

A member of tests/25 (OSPF, LDP, iBGP VPNv4 to a PE through a P),
`pkill -9 vpp_main` at T0. Two kills, the same up to the LDP row.

| At | What | Whose |
| --- | --- | --- |
| T0+0.08 s | The kernel deletes the tap interfaces: they are VPP's, made without persistence, and go when its descriptors close. Every address on them and every route through them goes too. ospfd, ldpd and bgpd each see their interface deleted | the architecture |
| T0+0.21 s | The agent logs `vpp ended`: the launcher's wait on the process returned (`launch.go`) | - |
| T0+1.26 s to 2.9 s | Only now does the dataplane stream end (`vpp api not answering`), and `agent.Retry` then sleeps its backoff before relaunching: 1 s the first time in an agent's life, 2 s the second, doubling (`retry.go`). Nothing acts on `vpp ended` | the agent |
| +0.38 to 0.44 s | VPP launched, attached, every entity reprogrammed from the mirror, `lcp_kernel_resync` asked. Measured twice | the agent, VPP |
| = T0+2.65 s (first kill of a life), T0+5.3 s (second) | Taps exist again | - |
| +1.0 s | OSPF waits for the neighbour's next hello (hello interval 1 s in the lab), then Init to Full in 22 ms | rfc2328 |
| +5.0 s | The OSPF route is installed 5.01 s after Full. FRR's default `LSA minimum interval 5000 msecs` (rfc2328's MinLSInterval). Proven by experiment: with `timers throttle lsa all 0` on the three routers the route was back at T0+4.8 s instead of T0+8.7 s | FRR default |
| +4 s, or +3 min | LDP, below | ldpd, TCP |
| +1.3 s | bgpd imports the PE's VPN routes into the VRF once the labelled next hop resolves | follows LDP |

LDP. The member's ldpd closes its session 0.19 s after the kill
(`if_reset`, `adj_del`, `notification: Shutdown`, `session_close`,
`nbr_del`) and its Shutdown is written into a path that no longer
exists. The P is never told. It keeps the TCP connection `ESTAB` with
unacknowledged data and retransmits with exponential backoff
(`backoff:8 rto:52736` a minute in). The P is the active side of the
session (the higher transport address, rfc5036 2.5.2) and does not
connect again while it holds a session; the member is passive and
waits.

- First kill: a retransmission of the member's Shutdown reached the P
  at T0+10.3 s, the P closed and connected again at T0+12.7 s.
- Second kill: nothing arrived. The P's session ended only when its
  LDP keepalive hold time ran out, 180 s; the capture shows the P's
  `[FP.]`, the member's `[R]`, and a new `[S]` 2.6 s later. LDP was
  down 3 min 9 s.

So the path is back between 13 seconds and 3 minutes after a restart
that took the dataplane away for 2.65 s, and which of the two is
decided by which leftover TCP segment happens to get through.

Every row after the first exists because the interfaces were deleted.

## Two experiments

Both on a tests/12 member (OSPF and iBGP to a core), VPP killed the
same way. Nothing of the product was changed: the taps were altered
from outside, with the `tun` ioctls, after the user plane had made
them.

**1. The taps made persistent** (`TUNSETIFF` on the existing name with
`IFF_MULTI_QUEUE`, then `TUNSETPERSIST 1`, then the descriptor closed).

- With VPP dead the three interfaces are still there, with the same
  ifindex (2, 3, 4), their addresses, and their connected routes
  marked `linkdown`. Their state is `NO-CARRIER`.
- The new VPP's `lcp_itf_pair_create` takes each tap up again by name,
  with no flag asking it to: the ifindex is unchanged and `persist on`
  still set afterwards. No error in the agent's log.
- It is not enough. zebra reports the carrier loss as the interface
  going down and ospfd kills its neighbour 0.15 s after the kill
  (`NSM ... Full -> Deleted (KillNbr)`, `ISM ... (InterfaceDown)`),
  the OSPF and BGP routes are deleted, and bgpd's session, whose TCP
  connection did survive, ends 8 s later on its hold timer because the
  routes its keepalives need are gone.
- Seen on the way, not explained yet: a tap going administratively
  down for 5 ms as the new VPP's pair is made (`<BROADCAST,MULTICAST>`
  at 18:03:33.735 between two `UP` lines), and ospfd falling back from
  ExStart to Init once (`1-WayReceived`), which cost 1.5 s.

**2. The taps persistent, and one more queue held on each from outside
VPP, detached** (`TUNSETIFF` again, then `TUNSETQUEUE` with
`IFF_DETACH_QUEUE`, the descriptor kept open by a process that is not
VPP; `numqueues 1 numdisabled 1`).

- With VPP dead every interface is `UP,LOWER_UP`: the carrier holds.
  The kernel keeps its four OSPF and BGP routes. No `KillNbr`, no
  `InterfaceDown`: FRR is told nothing.
- The adjacency was still lost in this run, by its own timer: the
  dataplane was away 5.3 s (the agent's second backoff) and the lab's
  OSPF dead interval is 4 s (`Full -> Deleted (InactivityTimer)` at
  T0+3.0 s on the core). bgpd's hold timer followed at T0+6.9 s.
- After the dataplane was back, OSPF was Full again in 0.77 s.

What the two show together: the interfaces can outlive VPP, the new
VPP picks them up without help, and with the carrier held FRR sees
nothing at all. What decides the outcome then is only how long VPP is
away against the protocols' own liveness timers, which is the
operator's choice of timers and the agent's speed.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| DRI-1 | A dataplane restart deletes no kernel interface of the user plane: every mirror keeps its name, its ifindex, its addresses and the routes through it | this note, experiment 1 | done | TestADeviceIsRemovedWithItsMirror, TestSweepRemovesTheDevicesOfNoInterface; observed: tests/25 `A VPP Restart On The Active Member Is No Event To The Routing Stack` (nothing deleted in the kernel across the kill) |
| DRI-2 | While the dataplane is away the mirrors keep their carrier, so the routing stack is told of no interface event | this note, experiment 2 | done | TestAMirrorTapsCarrierIsHeld; observed: the same case (no carrier loss) |
| DRI-3 | The agent relaunches the dataplane when its process exits, at once: no probe has to time out first and no backoff is slept for a first failure | this note, the agent's rows | done | TestAVPPThatDiesEndsTheAttachmentAtOnce, TestProcessGoneClosesWhenTheProcessEnds, TestFileAppearsClosesWhenTheFileIsMade, TestRetryBacksOffDoublesAndResetsAfterAHealthyRun; observed on tests/25-l3vpn: `vpp launched` 0.4 ms after `vpp ended`, 3.73 s before (design/dataplane-restart.md) |
| DRI-4 | A new dataplane life resolves every handle it programs from names, never from a value of the life before: a sw_if_index, a pool or vec index, a tap's VPP-side index and a fib index are all new, and only the kernel's ifindex is the same | osvbng rule 5; Brandon, 2026-12-18 | open | - |
| DRI-5 | No subscriber or session is programmed in the new life before the interface, circuit and table it names exist there; an entity whose dependency is missing waits and is not applied against a guess | osvbng rule 5; Brandon, 2026-12-18 | open | - |
| DRI-6 | The kernel's routes are read by the new dataplane only once every mirror pair and table is back (osvbng-vpp patch 0011), so a route that names a surviving ifindex resolves to the pair of this life | osvbng #736; this note | open | - |
| DRI-7 | No prefix is attracted to a dataplane that cannot forward it for longer than the dataplane is away: what the routing stack keeps advertising through the restart is said and bounded, per kind of prefix (a pool, a session's own route, a VPN label) | this note, "What survival changes" | open | - |
| DRI-8 | Where the operator's liveness timers are shorter than the restart, the protocols fail as configured and the member is left by its group as today; survival is never bought by lengthening a timer | osvbng rule 14 | open | - |
| DRI-9 | An LSR's hello carries the same capability from its first to its last (rfc7552 6.1.1); a session is never left half-open by the member's own action | rfc7552 sec 6.1.1; rfc5036 sec 2.5 | open | - |
| DRI-10 | Every second of a restart is measured by a lab case that fails when one appears that nobody put there | osvbng rule 14 | done | Observed: tests/25 `A VPP Restart On The Active Member Is No Event To The Routing Stack`, which reads the kernel's events, both ends of the LDP and BGP sessions and the KEEPALIVE counters across a kill |
| DRI-11 | The product puts no timer of its own on a failover or a recovery path: every step is started by the event that makes it possible (a process exit, an interface or pair existing, a restore ending), and the only timers in play are the protocol timers the operator configured | Brandon, 2026-12-18; osvbng rule 14 | open | - |

## Options, and what each costs

1. **The mirrors persist and keep their carrier across a dataplane
   life.** linux-cp asks the tap driver for a persistent tap
   (`TAP_FLAG_PERSIST`; today `lcp_itf_pair_create` passes `TAP_FLAG_TUN`
   or nothing) and something that outlives VPP holds a detached queue
   on each. The agent is the natural holder: it already outlives VPP
   and owns the mirrors' intent. Costs: a patch in osvbng-vpp's queue
   for the flag; the holder in the agent; taps that now outlive their
   owner have to be removed on purpose (a mirror deleted, a UP
   stopped), where today the kernel removes them.
2. **The agent relaunches on the process exit.** Independent of 1 and
   worth it alone: 4.9 of the 5.3 s of the second kill were the agent
   waiting. `launch.go` already learns of the exit.
3. **Leave the interfaces as they are and repair each protocol.**
   LSA throttle to zero, an LDP session hold time of seconds, TCP user
   timeouts in ldpd. Rejected as the answer: each is a timer set
   against a symptom of the same cause, the half-open LDP session
   stays possible, and none of it is ours to set on the operator's P.
   The LSA interval remains worth exposing as an operator's leaf on
   its own merits.

1 and 2 together are the proposal. Neither alters a timer.

## The product's own timers on this path today

Timers are the operator's decision; failover and the subscriber
dataplane are never timed by ours (Brandon, 2026-12-18; DRI-11). What
the measurements found against that:

- `agent.Retry`'s backoff before a relaunch: 1 s, then 2 s, doubling,
  slept after an exit the launcher reported 0.21 s after the kill.
- linux-cp's `sync_attempt_delay_ms`, 2 s, which osvbng-vpp patch 0011
  put on the restart path by starting the resync through the
  socket-error event: every restart now waits 2 s for the routes the
  kernel kept. The request has to start the dumps at once.
- The dataplane stream learning of VPP's death from a probe that has
  to fail, 1.3 to 2.7 s, instead of from the exit.
- tests/69 as pushed (`test/l3vpn-l2tp`): a 15 s settle sleep and a
  30 s echo tolerance at the LAC, written before the cause was known.

## What survival changes, and must be decided before code

These are the ways it can go wrong. Each is a design question, not a
detail.

- **The stack keeps advertising while VPP cannot forward.** Today the
  withdrawal is a side effect of the interfaces dying. With the
  interfaces kept, the pools, the VPN labels and the subscriber routes
  stay advertised through the gap and traffic is attracted to a
  dataplane that drops it for as long as VPP is away. For one box
  there is no better path and this is right. For a pair it is wrong
  the moment the gap is longer than a switchover: the group should
  leave. What triggers that, when FRR no longer notices, is the
  agent's own knowledge that VPP died (DRI-7, DRI-8).
- **Stale kernel state against a new VPP.** The kernel keeps routes and
  neighbours that name ifindexes; the new VPP's pairs get new
  sw_if_indexes and new tap indexes for the same ifindex. linux-cp maps
  by the pair, so a route is right only if it is read after its pair
  exists (DRI-6). A notification that arrives between a pair's
  creation and the end of the restore is handled against whatever
  exists at that instant; the resync after the restore is what makes
  the end state right, and it has to be shown that nothing read
  earlier is left wrong.
- **Sessions and their dependencies** (Brandon, 2026-12-18). A session
  is programmed against its circuit's interface and its table. In a
  new life every one of those indexes is different. The restore
  applies in dependency order and the driver resolves names at its
  own edge (rule 5), and tests/20 proves sessions come back; what is
  new is that the kernel side no longer resets with VPP, so any value
  the agent or the driver kept from the old life and would previously
  have had invalidated by the interface churn has to be found by
  audit: every cache keyed by or holding a VPP index, and every place
  the kernel's ifindex is compared with a VPP one (DRI-4, DRI-5).
- **linux-cp writing back into the kernel.** `lcp-sync` copies VPP's
  admin state, MTU and addresses to the tap. A new VPP creates its
  interface down and brings it up; the 5 ms administrative down seen
  in experiment 1 is likely that, and an administrative down makes the
  kernel drop IPv6 addresses and routes, which would undo the point.
  The order in which a pair is made and its interface brought up has
  to be such that the kernel never sees a down it did not have.
- **Who removes a persistent tap.** A mirror the configuration no
  longer has, a user plane stopped, a crash of the agent while VPP is
  also down, a name reused by a different interface.
- **MAC addresses.** A tap taken up again keeps the kernel's MAC; a new
  VPP derives the interface's. They must agree, or the neighbours'
  caches and OSPF's source are wrong.

## v0 behavior and audited defects

v0 recreated every interface with VPP and reprogrammed FRR's world
from its operational database afterwards; a VPP restart was a routing
restart. Brandon's account of v0 is that routes repeatedly failed to
come back after one. Not audited further for this note.

## Oracles and real equipment

- VyOS's VPP queue has no persistence for linux-cp's taps either; its
  restart path is the netlink resync (their patches 0009, 0010, and
  T9481 for what goes wrong when pairs are made during one).
- Not yet read: how a router with a separate forwarding process
  (a line card restart, a `fwdd` or `fib` process restart on a
  disaggregated NOS) keeps its IGP adjacencies, and whether any of
  them hold the kernel's interfaces the way experiment 2 does.

## No-lock-in and resilience answers

- A second access protocol or transport: untouched, this is below
  them.
- A non-VPP user plane: the requirement (DRI-1, DRI-2) is on what the
  routing stack sees, not on taps; a hardware dataplane whose
  interfaces are the kernel's own already meets it.
- Policy: whether a group leaves a member whose dataplane is away is
  the operator's (the existing promote leaves), driven by an event the
  agent has, not by a constant in code (rule 8a).
- Resilience (rule 10): the answers above for a pair and for one box
  differ, and the design has to give both.

## Exit

Reviewed with Brandon, then: the ADR for options 1 and 2 with the
decisions of "What survival changes", the design section with the
ledger mapped to code and to a lab case that measures the seconds
(DRI-10), and only then code. The audit of DRI-4 and DRI-5 comes
before the tap change, not after it.

Reviewed 2026-12-18. The decisions are ADR 0120 and the design is
design/dataplane-restart.md, which carries the audit and the order of
work.
