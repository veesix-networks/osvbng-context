# Research note: CGNAT at scale (the agent, the driver, the allocator and cgnat-in2out with 50,000 mapped subscribers)

Written before implementation, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08), its fourth item
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: none; it corrects how ADR 0101 was built and amends
  design/cgnat.md

## Question

What does a box do when every one of 50,000 subscribers holds a NAT
mapping: how fast are they installed, how fast released, and what is
left behind. tests/55-scale-mlx5 had never carried a NAT subscriber.
The handover named one suspect from the code, the per-session
`cgnat_mapping_counters` call inside every counter read. The work
started from a measurement instead, and the suspect was not what bound.

## Sources read

- osvbng at 1005c788: `internal/agent/agent.go` (`applyBatch`,
  `severally`, `applyRank`, `sweep`, `restore`),
  `internal/contract/session.go` (`SessionClass`),
  `internal/dataplane/vpp/nat.go` (`applyNatMapping`, `syncNatCircuit`,
  `natMappingsOnCircuit`, `natCounters`), `internal/cp/nat/allocator.go`
  (`firstFree`, `release`), `internal/cp/applyq.go`.
- osvbng-vpp at cfdcbb6: `plugins/cgnat/cgnat_in2out.c` (the order of
  the owner test, the handoff and the local-destination test),
  `cgnat_mapping.c` (an upsert is a command on the owner's ring, no
  barrier), `plugins/bng_qos/bng_qos.h` (`bng_qos_handoff_flush`: a
  full frame queue drops).
- research/up-apply-rate.md and ADR 0101; ADR 0062 and design/cgnat.md.
- No standard speaks of a rate. rfc2131 4.4.6 is why a lost
  DHCPRELEASE matters: it is sent once and never acknowledged.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VM 124), one wave of 50,000
dual-stack IPoE subscribers at `-v waves:50000 -v rate:5000 -v
outstanding:10000`, on a new circuit whose service profile names a
PBA pool (`cgn-scale`, a /23 outside, blocks of 256 ports, one block a
subscriber). The waves carry no traffic. Sessions and mappings in VPP
were read once a second from `show bng_ipoe sessions summary` and
`show cgnat pools`, both counts and neither a walk; the agent and the
CP under `perf`, the agent's block profile, bpftrace on the agent's
VPP client.

M1. **On main the wave did not hold.** bngblaster had 50,000 sessions
in 28 s, as without NAT (27 s). VPP held 16,627 mappings at that
instant and reached 50,000 at 129 s, installing 560 a second at the
start and 310 at the end. The release took 135 s against 21 s without
NAT.

M2. **The driver walked every mapping at every mapping's install and
delete.** `natMappingsOnCircuit` counts the mappings of a circuit by
walking all of them, to decide whether the circuit runs cgnat-in2out,
and `syncNatCircuit` asks at every install and every delete. With the
string compare and the map iteration under it, it was 94 percent of
the agent's CPU in the release and 31 percent ten seconds into the
ramp, growing with the count. With a count kept per circuit the
install rate no longer decays and a release of 50,000 is 26 to 34 s.

M3. **Since ADR 0101 a session was applied beside its own mapping.**
The contract's session class holds `nat_mapping` and `l2tp_tunnel`
beside the sessions (it is what R-173 and R-174 delete), and
`applyBatch` took "the trailing entities of the session class" as the
group it applies 32 at a time. So a mapping and its session, and a
tunnel and its sessions, were in the dataplane's hands together: a
session installed before its mapping forwards untranslated (the
defect `applyRank` exists to prevent, design/cgnat.md "As built"), and
an L2TP session offered before its tunnel is refused and left to the
retry. Found by a unit test written for something else; UAR-2's
evidence tested the order function, not the group. Deletions had the
mirror image. The driver's `NatEnabled` flag of a circuit was read
and written by those concurrent appliers with no lock.

M4. **The CP's allocator walked every held and resting block for each
allocation**, under its one lock. A fresh pool: 50,000 allocations in
2.3 s. The same 50,000 returning inside the 120 s rest of the blocks
they had just released: 18.6 s. In the lab that was the second of any
two back-to-back waves, 60 s to full against 27 to 33 s, in six of six
pairs. In production it is a mass reconnect.

M5. **cgnat-in2out handed a mapped subscriber's DHCP to another
worker.** The node tests the owner before it tests whether the packet
is for this node, so a unicast DHCPREQUEST or DHCPRELEASE of a mapped
subscriber that arrives on a worker other than its mapping's owner
crosses a frame queue to be passed there untranslated: over the
lab's first waves 38,927 frames were handed to the owner and 78,365
passed as this node's, on two workers. A full frame queue drops. In two of five waves whose stop arrived while the
agent was still installing, it dropped 48 and 31 DHCPRELEASEs
("dropped, the owner's frame queue is full": 79 in all) and exactly
48 and 31 sessions stayed established on the CP and in VPP until
their leases. No wave stopped after the install finished dropped one.

M6. **The counter read did not bind here.** A changing session's NAT
counters are one `cgnat_mapping_counters` call each: 67 to 782 calls
in five seconds of a ramp, 70 µs a call, 54 ms in the busiest five
seconds. A release of 50,000 in one burst passes the apply queue's
bound and is swept after a resync, which reads no counters. The call
per session is still there for an interim push of many sessions, and
is not measured by a wave without accounting.

M7. **What is left is the core the agent shares.** With M2 to M4
fixed the dataplane holds 50,000 NAT subscribers 35 to 46 s into the
wave, against 35 s without NAT, while bngblaster reports them
established at 27 to 46 s: a subscriber answered by the CP waits up
to ten seconds for forwarding in either wave. VPP's main thread is
asleep 65 percent of the ramp. The agent's 32 appliers are in a VPP
call half the time and spend 61 of 320 worker-seconds waiting for
mutexes whose holders do nothing but read a field: the holder is
descheduled, because every thread of the agent is at nice 19 on the
core of VPP's main thread (ADR 0050 point 8, ADR 0101). The agent used
0.36 of that core and the main thread 0.44; the agent also relays
every punted and injected frame of the ramp there (23 percent of its
CPU). A NAT subscriber is two entities and one more call.

M8. **With accounting on, the counter read is a call and a barrier a
subscriber, and one call a read as built** (2026-12-10, osvbng
b35bf377). 50,000 NAT subscribers under RADIUS (`-v aaa:radius`), held
for 200 s at the default 60 s `stats-interval`, the agent's VPP calls
counted by method (bpftrace on `govppClient`). Each session reports 60
s after it was set up, so a wave set up over 30 s reports over 30 s of
every minute. Before: 350,917 `cgnat_mapping_counters` calls in the
run beside 35,969 session reads, up to 3,300 a second, each a round
trip and a barrier on the workers; the agent at up to 13 percent of
its CPU. With `cgnat_mapping_counters_dump` (cgnat 1.4) naming every
mapping of a read: 33,490 calls beside 34,043 session reads, one for
one, and the agent at up to 7 percent. Nothing was late or lost in
either. A read here names about six sessions because their report
times are spread; a release or a resync names hundreds at once and is
where the call a mapping cost most (16,591 calls in 5 s at the stop).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| CAS-1 | Whether a circuit or an instance runs the NAT feature is answered without a walk of the mappings | M2 | done | TestNatMappingsOnACircuitAreCounted; TestApplyNatMappingIsOneUpsert (the feature leaves with the last mapping) |
| CAS-2 | What a session names (its NatMapping, an L2TP session's tunnel) is in the dataplane before the session is offered, and leaves after it | M3; design/cgnat.md "As built"; UAR-2 | done | TestBatchAppliesItsMappingsTogetherBeforeItsSessions; TestBatchAppliesATunnelBeforeItsSessions; TestBatchDeletesItsMappingsAfterItsSessions; TestRestoreAndSweepFollowTheOrder |
| CAS-3 | Two mappings that name one inside address are applied in the order sent, the second refused by name | M3; nat.go (one mapping per table and address) | done | TestBatchAppliesTheMappingsOfOneAddressInOrder |
| CAS-4 | An allocation does not search an address that a search found without a free block until one of its blocks can be free | M4 | done | TestAllocatorFindsABlockReleasedAfterASearchFoundNone; TestAllocatorRestsAReleasedBlock |
| CAS-5 | A packet this node delivers to itself is passed on the worker it arrived on, whatever it carries | M5; rfc2131 4.4.6 | done | osvbng-vpp #48 (cgnat-in2out); tests/55-scale-mlx5, every wave holds only with no packet handed between workers (`nat_handoffs`), three consecutive runs, 8 of 8; tests/36-cgnat-ipoe, tests/37-cgnat-pppoe, tests/39-cgnat-vrf-bypass and tests/40-cgnat-icmp green on the same images |
| CAS-6 | One wave of 50,000 NAT subscribers holds: the dataplane has every session and mapping, and none after the release | M1 | done | tests/55-scale-mlx5 "IPoE Subscribers With A NAT Mapping Ramp Until A Wave Does Not Hold", three consecutive runs of the whole suite, 8 of 8 each: installed in 31, 33 and 38 s, released in 32, 27 and 24 s, no session or mapping left (main: 129 s, 135 s) |
| CAS-7 | Every wave of tests/55 waits for the dataplane to hold it before it is stopped, and records the time | M1, M7 | done | tests/55-scale-mlx5 (`seconds_to_installed`), the same three runs: IPoE 31, 32, 30 s (full in 25, 26, 23); PPPoE 51, 52, 46 s (46, 49, 39); 100,000 of both 92, 81, 83 s (66, 66, 67) |
| CAS-8 | The NAT counters of the sessions of one read are read in one call per chunk of mappings, each session carrying its own mapping's; a session without a mapping names none, and one the plugin does not answer for carries none | M8; ADR 0097 | done | TestNatCountersOfManySessionsAreOneCallPerChunk; TestSessionCountersCarryNat; TestGovppClientCgnat |

## Options the spec leaves open, and the choice

No standard speaks here; the options are ours.

(a) **A count per circuit and per table in the driver's registry**
(CAS-1), kept where a mapping is indexed and unindexed. Chosen; the
alternative was to ask the plugin, a call where a map read does.

(b) **Two groups by rank in the agent** (CAS-2): `nat_mapping` and
`l2tp_tunnel` are a rank of their own, applied several at a time and
whole before the sessions, and deleted after them. Chosen over taking
them out of the several-at-a-time path, which is one call at a time
again for 50,000 mappings, and over leaving the contract's session
class to mean both things. A group of mappings is ordered by inside
address, not by entity id, so CAS-3 holds.

(c) **An instant per outside address before which it has no free
block** (CAS-4), set by a search that found none and moved by a
release. Chosen for being exact and one field: the first free block
is still the lowest. A free list per pool would reorder nothing either
but is a second structure to keep true across a pool's reshape.

(d) **The local-destination test before the handoff in cgnat-in2out**
(CAS-5). A FIB lookup for each packet that would be handed off cost
the senders about 20 clocks a packet paced (300 to 321 before, 329 to
337 with it). Brandon chose (2026-12-10, through the question tool)
the table's own interface addresses first, kept from ip4's address
callbacks, with the FIB only to confirm a match: 317 to 320. The owner's own
test moves ahead of the classification for what is not a flow, so a
packet's fate does not depend on the worker it arrived on. The other
ways were a set of this node's addresses kept beside the FIB, which is
a second copy of the FIB's answer, and a larger frame queue, which
moves the drop.

(e) **The counter read in one call for many mappings**, as ADR 0097
did for the sessions. Not built: M6. It is the first thing to measure
with accounting on.

(f) **The agent's core** (M7) is not this note's to choose: a core of
its own for the agent, or the main thread's, is ADR 0050's and an
operator's box. Put to Brandon.

## v0 behavior and audited defects

Not applicable: v0 had no per-subscriber mapping entity and was never
measured at this count with NAT.

## Oracles and real equipment

bngblaster 0.9.30 sends a DHCPRELEASE once (`release-retry` 1 in the
suite's configuration) and stops every session of a group in one
burst. Its "established" is the CP's answer, not the dataplane's
state, which is why CAS-7 exists.

## No-lock-in and resilience answers

Nothing here is protocol specific: the agent orders by rank and the
count is the driver's. A second access protocol and a non-VPP
dataplane are untouched (the mock dataplane proves the order). A
backup member is offered the same batches and applies them in the same
order. The allocator's instant is memory rebuilt by the first search
after a CP restart.

## Exit

The tests named in the ledger; tests/55-scale-mlx5 whole, three
consecutive runs on the mlx5 host; tests/36-cgnat-ipoe,
tests/37-cgnat-pppoe, tests/47-l2tp-radius and tests/11-ipoe-radius
there for the regrouped apply.

M8 as built (osvbng-vpp #51, cgnat 1.4, and the driver that names
every mapping of a read): tests/55 whole at the defaults, three
consecutive runs, 12 of 12 each; the NAT wave of 50,000 installed in
23, 24 and 28 s and released in 19, 25 and 27 s. tests/36-cgnat-ipoe
18 of 18, tests/37-cgnat-pppoe 13 of 13, tests/39-cgnat-vrf-bypass 10
of 10, tests/40-cgnat-icmp 15 of 15 on the same images.
