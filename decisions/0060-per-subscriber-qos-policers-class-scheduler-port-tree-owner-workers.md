# ADR 0060 - Per-subscriber QoS: VPP policer objects inside the session nodes, a plugin-chosen owner worker per subscriber, a class scheduler and a port tree owned by one worker, the qos module with rates in bps and two kbps Veesix rate VSAs in the CoA-mutable set

- Status: Accepted (2026-11-17, Brandon, grilled in four rounds of
  twenty questions on research/qos.md options 1 to 11; every
  recommendation taken); point 5's impact class amended below
  (2026-11-18, vbng #440: a tree appearing or leaving a port with
  sessions is hitless)
- Date: 2026-11-17
- Deciders: Brandon
- Issue: vbng #425
- Amends: ADR 0045 point 8 (the CoA-mutable set gains two rate
  attributes)
- Amended by: ADR 0062 point 5 (the owner seed is a hash of the
  session's IPv4 address and network instance when it has one, so a
  NAT subscriber's policer and mapping share one upstream owner; the
  index seed stays for a session without one)

## Context

A subscriber on osvbng forwards at line rate. The service profile
carries no rate, the contract's `QosPolicy` and `SchedulerProfile`
have had nothing behind them since 2026-10-23, and the `qos_scheduler`
capability bit is read by no code. TR-459 R-24 requires the SCi to
set and modify QoS policy per session, TR-178 7.1 requires per
subscriber policing, per EFP shaping with class queues and a policy
change by CoA without teardown, and TR-101 5.2 requires three levels
of hierarchical scheduling rooted at the physical port with S-VID
groups in the middle (research/qos.md, QOS-1 to QOS-42).

Three facts fix the shape more than the standards do. osvbng has no
interface per session (ADR 0034, ADR 0036), so VPP's per-interface
policer binding, which is how v0 policed, cannot apply, and no
feature arc exists between the encap DPO and the wire downstream.
VPP 26.06 has no software scheduler at all: `vnet/tm` is a hardware
offload framework the octeon driver alone implements, `vnet/qos`
records and marks, the DPDK HQoS is gone. And one policer has one
writer (`vnet_police_packet` writes its buckets with plain stores),
while a subscriber's flows span workers in both directions under
RSS, so ownership has to be chosen, as the performance doctrine
demands of every piece of dataplane state.

v0 got the policy delivery wrong in ways the note lists: rates were
applied at session creation only and a CoA stored attributes without
touching the dataplane, re-apply was a silent no-op, the upload rate
input was never read, AAA rates in bps were handed to a kbps API for
months, and the port and S-VLAN tiers of its CAKE scheduler were made
lockless by a CAS per packet on shared cache lines, the one place v0
chose atomics over ownership, with the fairness defects recorded in
its own comments (49.9/0.12 splits, children starved for 30 s). Two
readers also found an external author in v0's QoS files whom no
provenance record named.

## Decision

**Policing runs inside the session plugins' own nodes on VPP
`policer_t` objects that a bng_qos library owns, every subscriber's
QoS state has one owner worker the plugin chooses in the port's
NUMA-local worker set with off-owner handoff, downstream shaping is a
fresh class scheduler per subscriber under a port tree that one
worker owns, the rates live in a `qos` module and the service
profile's `qos` container in bits per second, two Veesix rate VSAs in
kbps override them per session and are CoA-mutable, and the resolved
policers ride the session entity inline.**

1. **The policer types.** A policer profile is ONE_RATE_TWO_COLOR
   (cir, bc) or TWO_RATE_THREE_COLOR (cir, pir, bc, be), OpenConfig's
   identities and units (bps as uint64, bytes), default two-rate,
   color-blind, with a conform, exceed and violate action of
   TRANSMIT, DROP or MARK_DSCP with the value (QOS-18's rfc2698 half,
   QOS-29 to QOS-33 color-blind). bc is mandatory, be mandatory on a
   two-rate profile, and the verifier refuses a burst below the port
   MTU (rfc2697 and rfc2698 section 2's recommendation); no burst is
   derived (rule 8a). rfc2697's 1R3C is not offered while VPP's
   implementation deviates from it (`policer.rst` 124 to 133), and
   rfc4115 is not offered because VPP stores it as rfc2698 code
   (QOS-34). The algorithm is VPP's: `vnet_police_packet` on objects
   we own, configured through `xlate.c`'s conversion.
2. **Where policing runs.** The session entry of bng_ipoe and
   bng_pppoe carries a policer index per direction into pools a
   bng_qos library owns; `bng-ipoe-input` and `bng-pppoe-input` police
   upstream after the session lookup, the encap nodes police
   downstream before the rewrite, the actions applied in place,
   counters per thread per session per color (TR-459 Table 5's "Apply
   QoS" on the data rule, QOS-2). No binding message of the policer
   plugin is used, so its `policer_input_v2` reply-id defect never
   matters. The QoS parameters ride the session add of both plugins
   (`replace`-capable since ADR 0047): a session is one call with its
   QoS, a rate change is the same upsert, and the handler rewrites
   the policer's tokens-per-period and limits in place keeping the
   buckets and the owner (QOS-41, rule 12). The driver sends nothing
   for an unchanged re-assert.
3. **The owner worker.** At session add bng_qos chooses the
   subscriber's owner: a hash of the session into the workers that
   serve the access port's RX queues on the port's NUMA node, one
   owner for both directions and for every per-subscriber stateful
   service that follows (CGNAT's per-subscriber state, WP9, uses the
   same function). Per-direction handoff nodes enqueue only a packet
   that arrived off its owner (`vlib_buffer_enqueue_to_thread`, drop
   on congestion counted); a packet on its owner takes no hop. The
   owner is the plugin's, shown by a dump, never on the wire (rule
   5). First-touch ownership and per-worker rate shards were rejected
   (research/qos.md option 3).
4. **The class scheduler.** Downstream shaping is a scheduler per
   subscriber built fresh in bng_qos: a token-bucket shaper at the
   subscriber's rate, class queues selected by DSCP, strict priority
   across classes (a minimum guarantee of zero, TR-178 R-321), a
   mandatory per-class queue limit in bytes on the profile (refused
   below the MTU; no derivation), CoDel per class with rfc8289's
   defaults (TARGET 5 ms, INTERVAL 100 ms, its section 4.4 SHOULDs),
   overhead compensation per profile (bytes, MPU, ATM cells), no
   per-flow state. The class modes are rfc4594's service classes
   (Figure 3, section 2.3) grouped into four queues: voice (Telephony
   EF, Signaling CS5), video (Multimedia Conferencing AF4x, Real-Time
   Interactive CS4, Multimedia Streaming AF3x, Broadcast Video CS3),
   best effort (Standard DF, Network Control CS6, OAM CS2, Low-Latency
   Data AF2x, High-Throughput Data AF1x) and bulk (Low-Priority Data
   CS1); DIFFSERV3 folds video into voice, BEST_EFFORT is one queue;
   the DSCP map is a table in the YANG description citing the RFC's
   sections, and nothing is copied from sch_cake. The enqueue runs
   inside the encap node on the subscriber's downstream owner, the
   dequeue is an input node enabled per worker while it owns a
   scheduler, and a dequeued packet goes to the port's
   interface-output. CAKE's per-flow fairness, COBALT and triple
   isolation are deferred until a current need names them. A service
   profile with policers both ways and no scheduler is the other mode
   (TR-178 4.4.3.1's rate-limited Internet access, QOS-22); a profile
   naming both a downstream policer and a scheduler is refused at
   commit.
5. **The port tree and its owner.** The tree is rooted at the logical
   port (TR-101 R-198), its middle tier a named S-VLAN group with an
   S-VID set (values and ranges), a rate and a weight (R-200), its
   leaf the subscriber's scheduler, attached by the plugin from the
   session's circuit (the port is the circuit's parent, the S-VLAN its
   outer tag) with no per-session topology call. Each port tree has
   one owner worker in the port's NUMA-local set: every subscriber
   scheduler on a port with a tree is owned by it, the S-VLAN and port
   tiers are single-writer weighted DRR there, and the dequeue feeds
   the port's tx queue on that worker; the upstream policer stays on
   the subscriber's point 3 owner (two directions, two owners, state
   that never crosses, the doctrine's third resolution). A subscriber
   whose outer tag matches no group hangs off the port tier directly;
   the verifier allows the sum of children to exceed the parent
   (oversubscription), refuses a group rate above its port and two
   groups sharing an S-VID. A tree appearing or disappearing on a
   port with sessions is entity-disruptive for them (the downstream
   owner moves); a rate or weight change is hitless and one upsert.
   The LAG root (R-199), a C-VID range group and a fourth level
   (R-197) are deferred: the tree is keyed by the logical port's name,
   so a bond is a logical port whose tree the owner feeds across
   member tx queues when the port model gains bonds. Credit batching
   from a shared bucket and v0's per-packet atomics were rejected
   (option 5).
6. **The tree.** A `osvbng-qos` module with `qos/policers/policer[name]`
   (point 1) and `qos/scheduler-profiles/scheduler-profile[name]`
   (class mode, per-class limit, overhead, AQM target and interval);
   the service profile gains a `qos` container with `upstream-policer`,
   `downstream-policer` or `downstream-scheduler` leafrefs and
   `downstream-rate` (bps) for the scheduler; the tree lives at
   `user-planes/user-plane[name]/logical-ports/logical-port[name]/qos`
   with `rate` and `svlan-groups/svlan-group[name]`. Nothing is inline
   on a subscriber (ADR 0030 point 4). Units: bits per second as
   uint64 in the tree and the contract, kbps as a 32-bit integer on
   the RADIUS attributes, kbps and bytes on the plugin API, one named
   conversion per boundary citing QOS-28 (v0's bps-to-kbps defect
   never recurs).
7. **RADIUS and the CoA-mutable set.** Two Veesix attributes,
   Veesix-Upstream-Rate (26/66471/2) and Veesix-Downstream-Rate
   (26/66471/3), integer kbps, each overriding for that session the
   rate of the named profile's policer (cir and pir together, the
   profile's bursts and type kept) or scheduler. They sit on the
   session context's AAA layer with the timers; the services stage
   resolves the AAA value over the profile's (ADR 0045 point 9) and
   the entity's resolved rates reach every member. Both join the
   CoA-mutable set of ADR 0045 point 8, beside the profile; a CoA
   naming either re-runs the services stage and re-asserts the entity
   through install as one upsert per member (QOS-9, QOS-14, TR-178
   R-288). No other vendor's rate attribute is read (rule 8a: a
   deployment maps them at its server).
8. **The contract.** The ServiceBundle carries the resolved policers
   inline (`upstream_policer` and `downstream_policer`: type, rates,
   bursts, actions) and a `downstream_scheduler` (the SchedulerProfile
   id and the rate), the same values on every member (ADR 0043's
   precedent); `SchedulerProfile` stays a per-UP entity the config
   reconciler projects; a `PortScheduler` entity carries a logical
   port's tree by the port's name (rule 5); `QosPolicy` and the
   ServiceBundle's `ingress_qos_policy_id`, `egress_qos_policy_id` and
   `scheduler_rate_kbps` are deleted (draft fields nothing set). The
   capability gains `qos_policer` and `qos_hierarchy` beside
   `qos_scheduler`, answered from bng_qos's own capability query.
   A profile naming a policer, a scheduler or a tree on a member
   without the bit is refused at admission (ADR 0032 point 5's
   pattern) and by the driver by name; a session is never admitted
   unpoliced.
9. **Resilience** (rule 10). The session entity with its QoS reaches
   every member placement names; the backup installs the policers and
   the scheduler exactly as the active (TR-459 4.4.1, R-166; QOS-6,
   QOS-7; partial state is not advertised, QOS-8). The port tree is
   per-UP configuration on the UP that owns the port, present on both
   members because each has its own ports. A switchover changes who
   forwards and nothing of what either holds; a CoA changes what both
   hold; CP failover restores the rates from the context and the
   profiles from the committed tree, and the UP keeps policing and
   shaping without the CP.
10. **Measurement gates every merge** (rule 4). The af-packet rig has
    one RX queue and no RSS, so each issue's merge waits on `make
    vpp-perf` numbers from the hardware hosts (ADR 0053), release
    build, recorded in the design doc against a budget it states
    from the 346 cycles per packet baseline: issue (1) the policed
    input and encap paths and the handoff cost against worker count
    on hw-x520; issue (2) the enqueue and dequeue nodes; issue (3)
    the port owner at full vectors and the cross-socket case on
    hw-mlx5's two NUMA nodes. A number above the budget fails the
    merge.
11. **The exit suites.** tests/32-ipoe-qos (rates from the profile
    proven at bngblaster's receiver both directions, the three-tier
    shares of v0 51's plan, a RADIUS rate override, a switchover
    both ways), tests/33-pppoe-qos (v0 52's intent), tests/18-radius-coa
    extended with a rate change and a profile change proven at the
    receiver with no renegotiation; v0's suites 19, 51 and 52 are
    rewritten from their intent, never their text (point 14).
12. **The implementation issues** (vbng #428, #429, #430), in order, each with its
    measurement inside: (1) policing (the module's policer list and
    the profile's container, the services stage and the AAA rate
    layer, the two VSAs in Accept and CoA, the contract change,
    bng_qos's policer library, owner choice and handoff nodes inside
    bng_ipoe and bng_pppoe, the driver's upsert, tests/32's policing
    half and tests/18's rate CoA); (2) the class scheduler (the
    scheduler-profile list, SchedulerProfile per UP, the enqueue and
    dequeue nodes, tests/32's shaping cases and tests/33); (3) the
    port tree (the logical port's qos container, PortScheduler, the
    port owner, the S-VLAN groups, the share cases). Ledger mapping:
    QOS-1 to QOS-5, QOS-9, QOS-10, QOS-13 to QOS-15, QOS-18, QOS-19,
    QOS-29 to QOS-33, QOS-35 to QOS-42 close with (1), and QOS-6 and
    QOS-7 with (1)'s switchover; QOS-17 and QOS-22 with (2); QOS-23
    and QOS-24 with (3), R-199 of QOS-24 deferred with the LAG root.
    Each row closes with the test the design doc names.
13. **Deferred by name** (the note's rows): a policer on the circuit
    (QOS-16), core-side PCP, DEI and MPLS TC marking (QOS-20), ANCP
    and line-rate adaptation (QOS-21, QOS-25, QOS-27, QOS-28),
    multicast shaper adjustment (QOS-26), the control packet rate
    limiting of the punt path (QOS-12), rfc2697 and rfc4115 policers,
    CAKE's flow isolation, the LAG root, C-VID groups and a fourth
    level.
14. **Provenance.** Tim Raphael is an external
    contributor to v0's QoS code: osvbng commits 8c6d4525 and b8f47a8e
    (pkg/svcgroup/apply.go, pkg/southbound/sessions.go,
    pkg/southbound/vpp/qos.go's dump code, qos_aggregate.go,
    internal/subscriber/component.go, docs/architecture/QOS.md,
    docs/configuration/qos.md, suites 51 and 52, tests/common.robot,
    tests/fixtures/qos, tests/qos_checks.py) and osvbng-vpp commit
    83e99f4 (cake_dequeue.c, cake_enqueue.c, osvbng_qos_sched.c, .h,
    .api, _api.c, the error def, the whole of cake_drr.h and
    cake_shaper.h, all of tests/). CLAUDE.md's provenance list gains
    his name in the pin bump, so a port of any of these files keeps
    his credit (ADR 0085 point 2). None of them is ported for this
    work: the policer path has no v0 plugin code, the scheduler of
    point 4 is a fresh design, and the suites are written from
    intent.

## Consequences

- bng_ipoe and bng_pppoe gain a dependency on the bng_qos library and
  QoS fields on their session add (a plugin API minor each); the
  session entry gains the policer indices and the owner; both input
  and encap paths gain a policer call and a handoff branch, measured.
- bng_qos is a new plugin in osvbng-vpp written to the plugin guide:
  the policer pools, the owner function, the handoff nodes, the class
  scheduler, the port tree, its capability query, all idempotent
  from the first commit.
- A port with a tree bounds its shaped downstream to one worker; a
  deployment that needs more than one core's downstream on one port
  waits for a measured alternative (credit batching was the named
  candidate) and is not an M2 case.
- The CP gains the osvbng-qos module, a qos component with its verifier
  and reconcilers, the service profile's container, the logical
  port's container, the RADIUS attributes, the CoA set, and a contract
  minor version that deletes draft fields never set.
- Operators state bursts and queue limits; nothing is derived, so a
  profile is longer and never surprises.
- The hardware hosts are on the critical path of three merges.

## Alternatives considered

- **VPP's policer bound per interface (v0):** no interface per
  session in osvbng; rejected.
- **A bng_qos plugin with its own feature nodes:** upstream only;
  no arc after the DPO downstream; rejected.
- **The policer-classify path:** no worker ownership; rejected by the
  doctrine.
- **First-touch ownership, per-worker rate shards:** option 3's
  rejected alternatives.
- **Rebuilding CAKE in full, or policing only at M2:** option 4's;
  the class scheduler meets TR-178 at a fraction of the state.
- **Per-packet atomics on the port and S-VLAN tiers (v0), credit
  batching per vector:** rejected by the doctrine and by v0's own
  measurements; batching stays the named candidate for a port above
  one worker.
- **Rates inline on the service profile, or OpenConfig's full
  scheduler-policy and interfaces shape:** ADR 0030 point 4, and a
  subscriber is not an interface.
- **kbps or bps everywhere:** the 32-bit RADIUS integer and
  OpenConfig's units pull in opposite directions; one conversion per
  boundary.
- **Profile name only from RADIUS, or reading other vendors' rate
  attributes:** a plan per profile is too coarse, and undocumented
  string formats are a mapping the server does.
- **QosPolicy as a named per-UP entity:** the UP would resolve
  policy and a per-subscriber rate would need an entity each.
- **Derived bursts and queue limits:** rule 8a.
- **A separate ADR for the provenance record:** one point does not
  need its own number.

## Amendment (2026-11-18, vbng #440): a tree appearing or leaving a port with sessions is hitless

Point 5 classified a tree appearing or disappearing on a port with
sessions as entity-disruptive for them because the downstream owner
moves. It does move, and nothing is lost when it does: bng_qos 1.2
moves the port's schedulers with their queued packets to the new
owner under the API barrier, with every worker stopped, and home
again when the tree goes (design/qos.md, the port tree's impact
classes and as-built record; tests/32-ipoe-qos proves it on sixteen
live sessions). A commit that drops no packet and ends no session is
not acknowledged as one that does, so the port's `qos` container is
hitless in every leaf, including its appearance and removal. Brandon
kept the as-built classification on 2026-11-18 over restoring the
wording. The rest of point 5 stands.
