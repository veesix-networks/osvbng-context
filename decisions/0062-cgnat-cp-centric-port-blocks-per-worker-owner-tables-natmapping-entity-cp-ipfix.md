# ADR 0062 - CGNAT as a BNG service: CP-centric port blocks on the pipeline, a per-worker cgnat plugin with owner tables and no barrier on a churning path, a keyed port choice within the block for a hitless switchover without session sync, NatMapping as its own entity beside the session, the nat module with Veesix-Nat-Pool, and IPFIX exported by the CP from the journal

- Status: Accepted (2026-11-21, Brandon, grilled in three rounds of
  seventeen questions on research/cgnat.md options 1 to 19; every
  recommendation taken; two decisions the note had not asked, the
  keyed port choice and the resize class, added in round 3; two
  readings settled 2026-11-21 in the vbng #455 session and recorded in
  design/cgnat.md: point 14's rest ring after a state loss excepts a
  flow's keyed first choice, rfc6888 REQ-8 b, so established flows
  resume; point 1's ICMP code 1 reply is one per mapping per second,
  fixed, no leaf until an operator asks; six readings settled
  2026-11-22 in the vbng #456 session and recorded in
  design/cgnat.md's second section: point 5's address seed moves a
  session's owner when its IPv4 address lands late, rfc5382 REQ-4's
  3,3 reply joins point 17's deferrals and the unsolicited SYN is
  dropped silently, a TTL of 1 or less is passed untranslated,
  bng-pppoe-encap4 fragments a DF-clear packet over the MRU, an
  origin record in the buffer reverts the errors the encap nodes
  generate, and the IPv4 ID of a DF-clear unfragmented datagram is
  rewritten from the owner's sequence per rfc6864 5.3.1; six readings
  settled 2026-11-24 in the vbng #458 session and recorded in
  design/cgnat.md's fourth section: the standalone inside side is a
  routed instance interface and point 10's static circuit and the
  static mapping's `circuit` leaf are not built, the static mapping
  placed by its inside instance on every member; inside resilience is
  routed through the group's `advertised-prefixes` with no virtual MAC
  on a routed interface; point 12's syslog target joins point 17's
  deferrals (an operator whose collector is syslog); the collector
  carries a `source-address` and no network instance; the replay
  backlog is bounded by `nat/logging/config/retention`, default a day;
  the CP's exhaustion and quota records are one per key per 10 s,
  fixed)
- Date: 2026-11-21
- Deciders: Brandon
- Issue: vbng #453
- Amends: ADR 0045 point 8 (the CoA-mutable set gains
  Veesix-Nat-Pool), ADR 0060 point 3 (the owner seed is the
  session's IPv4 address and network instance when it has one)

## Context

A subscriber on osvbng forwards with its own address: nothing
translates. The contract has carried `NatPool`, `NatMapping`,
`NatBypass` and the ServiceBundle's `nat_pool_id` and `NatBlock` as a
v0 draft since 2026-10-23 with nothing behind them, and no plugin in
osvbng-vpp touches an address. An ISP without a public IPv4 address per
subscriber cannot run on it, which is the second M2 bullet of
design/initial-plan-and-endgoal.md (CGNAT as a BNG service), and the
M3 product that does translation without subscriber management (ADR
0018's unbundling) has no entities to stand on. research/cgnat.md
reads TR-459.2 (the CP-centric and UP-centric models, the call flows,
R-1 to R-44), rfc6888, rfc4787, rfc5382, rfc5508 with rfc7857,
rfc7422, rfc6598, rfc6269, rfc8158 over rfc7011 and rfc7012, and
rfc7659, as CGN-1 to CGN-102.

Three facts fix the shape more than the standards do. The pipeline's
address stage gives the inside address before install, so the CP can
allocate the block before the UP ever forwards a packet of the
session, which is TR-459.2's CP-centric model (3.3.1) and what v0
chose (osvbng ADR 0006). A subscriber's flows span workers in both
directions under RSS and VPP's own nat44-ed resolves that with one
shared bihash every worker writes and a barrier around every API
handler, both of which fail the hot-path doctrine
(research/vpp-dataplane-performance.md, ADR 0060's owner rule). And
a translation session is per flow and churns at line rate, so it can
never be an entity on the SCi or synced through the CP; only the
block can.

v0 got the dataplane wrong in ways the note lists as nineteen
defects, three of them incidents: the dataplane wedged in a spinlock
livelock or crashed on a freed mapping's lock because a main-thread
expiry walk mutated the shared session pool and bihashes while
workers created sessions (osvbng-vpp-plugin-cgnat 5daa688, its issue
1), the fix put a full-table walk under the worker barrier every ten
seconds and a barrier on every mapping add and delete (audit C5, C6:
an estimated 50 to 150 ms all-worker stall at the 512 k ceiling), and
the one per-worker attempt handed every packet to its owner and
measured a bimodal 1 ms and 35 ms RTT on a KVM guest whose owner
vCPU was descheduled between packets (AUDIT.md finding 8), then was
reverted. Brandon's recall of ICMP latency rising past 200 ms is the
symptom of the latter two. v0 also tracked no in-use ports (a live
port handed out again at the 513th flow), never passed traffic in
deterministic mode, hardcoded VRF 0 on every programming path,
blackholed its bypass subscribers, logged block events at Debug with
an IPFIX block nobody consumed, and carried `sw_if_index` on every
mapping (rule 5). None of it is ported; the plugin is a rewrite
(design/v0-parity-plan.md WP9) and the one external contribution in
the area, nicko170's HTTP exporter, is not ported either (point 12).

## Decision

**The CP allocates every port block (TR-459.2's CP-centric model,
with no reserved dynamic range on the UP), the cgnat plugin is a peer
of the session plugins with every piece of its state owned by one
worker, mapping changes reach the owner by interrupt and never by a
barrier, the outside port within a block is a keyed function of the
inside port so a switchover is hitless without any session sync, the
mapping is its own `NatMapping` entity emitted beside the session and
by the static path alike, the pools live in a `osvbng-nat` module with
one Veesix VSA naming a pool, and the CP exports IPFIX block events
from the journal.**

1. **CP-centric, one allocator, one writer per key.** The nat
   component allocates the block in the services stage of the
   admission pipeline (cp-admission-pipeline.md stage 5), after the
   address stage has given the inside address and before install, so
   a NAT subscriber's UP never forwards an untranslated packet
   (TR-459.2 4.1.1 step 3; CGN-8, CGN-9, CGN-19). The UP allocates
   nothing: a subscriber whose block is exhausted drops the packet,
   answers ICMP Destination Unreachable code 1 at a rate limit, counts
   it and reports a quota event (CGN-38), and when the pool's
   `max-blocks-per-subscriber` is above one the CP allocates the next
   block from the same outside address and re-asserts the mapping
   (TR-459.2 3.3.3's paired rule; CGN-10, CGN-15, CGN-21). The
   reserved dynamic ranges of 3.3.1 are not built; Appendix I's
   advice stands: size the first block for the session. The
   UP-centric model stays in the capability enum unbuilt (CGN-6,
   CGN-13, CGN-20, CGN-22 deferred: a UP that advertises only that
   model). Pool exhaustion at admission refuses the session with the
   reason logged and an Addresses Exhausted event (3.3.1.1's "halt
   subscriber state creation"). The allocator's per-address bitmap is
   rebuilt from the journal's mapping records at startup (ADR 0022).
2. **PBA and deterministic together, both on the CP.** A pool's
   `mode` is PBA or DETERMINISTIC. A deterministic pool carries
   rfc7422's variables (the inside range per network instance, the
   outside range, the dynamic factor D, the maximum ports M, the
   algorithm A, the reserved ports R as the port range's start); the
   verifier derives the compression ratio and refuses a pool whose
   ratio leaves fewer ports than one block (v0's boot crash loop); the
   allocator computes the block for the inside address (CGN-70 step
   2); overflow blocks of D > 0 come from the PBA allocator out of the
   dynamic range and are logged as PBA blocks are (step 4); the
   configuration record of CGN-72 is an IPFIX options record and a log
   line at commit and daily; the reverse function is a CP action and
   CLI command (CGN-69), its inverse a unit test. SEQUENTIAL is the
   only algorithm until a customer names STAGGERED, ROUND_ROBIN or
   INTERLACED. The UP sees an identical `NatMapping` in either mode
   and runs no det44 code.
3. **The block lifecycle on the pool, every leaf the operator's**
   (rule 8a): `block-size` (must divide the port range),
   `max-blocks-per-subscriber` (default 1), `max-sessions-per-
   subscriber` (CGN-31, mandatory) and an optional `session-rate-
   limit` as a token bucket on the owner (CGN-32), `port-reuse-
   timeout` (default 120 s, CGN-35; a TCP port whose session closed
   through the state machine is reusable at once, a UDP or ICMP port
   rests), the usable `port-range` (default 1024 to 65535, Appendix
   I), the outside prefixes contiguous or not (CGN-30) with an
   `excluded` address list, `max-sessions` (point 11). In-use ports
   are a bitmap per mapping on the owner and the rest timer a
   per-port timestamp ring the owner writes, so v0's unreachable
   PORT_EXHAUSTED cannot recur. Parity is not preserved (CGN-43's
   rfc7857 allowance).
4. **The behaviours.** Endpoint-independent mapping always (CGN-41),
   no port overloading (CGN-42), paired pooling only (CGN-29; the
   draft's ARBITRARY is deleted), the pool's `filtering` leaf
   ENDPOINT_INDEPENDENT by default or ADDRESS_DEPENDENT where an
   operator knows an application needs it (CGN-34, CGN-47);
   address-and-port-dependent filtering, v0's accidental behaviour, is
   not offered. Mapping and filtering are protocol dependent with no
   option (rfc7857 5 and 6). Hairpinning (CGN-48, CGN-64) is the
   in2out node matching the destination against the pool's outside
   prefixes and handing the packet to the destination block's owner,
   where it takes the out2in path with the source already translated.
   Refresh is outbound; an inbound packet admitted under EIF creates
   its session on the owner; a TCP RST or an outbound ICMP error does
   not refresh (CGN-45). The timeouts are the pool's `timeouts`
   container with rfc4787, rfc5382 and rfc5508's floors as the
   schema's minimums (120 s UDP, 7440 s TCP established, 240 s TCP
   transitory, 60 s ICMP) and VPP's defaults as the defaults (CGN-44,
   CGN-56, CGN-59). The TCP state machine is rfc7857 Figure 1's
   (CGN-54) and admits a mid-stream pickup: a session created from an
   outbound non-SYN segment goes straight to established, which a
   switchover and a resize need (points 7 and 11). ICMP errors are
   translated on the owner in both directions per rfc5508 4 (CGN-58,
   CGN-60 to CGN-64), the owner found from the inner header's outside
   port; echo identifiers are the ICMP port of the mapping (CGN-59).
   Fragments go through VPP's shallow virtual reassembly with the
   session key from the first fragment (CGN-53), a bounded per-worker
   fragment table. No ALG at M2 (CGN-49 deferred; FTP active mode is
   the first candidate, as its own capability bit when named). A
   portless protocol (GRE, ESP, anything without a port) behind a
   shared outside address is refused: dropped, counted per pool and
   per subscriber, answered with ICMP Protocol Unreachable (3, 2) at a
   rate limit; a dedicated outside address per subscriber for them is
   deferred until a customer names it.
5. **The worker model: everything the owner's, mapping changes by
   interrupt.** At mapping add the plugin chooses the owner worker by
   bng_qos's rule (ADR 0060 point 3) in the access port's NUMA-local
   set, seeded by a hash of the inside address and network instance;
   bng_ipoe and bng_pppoe seed the session's QoS owner from the same
   hash when the session has an IPv4 address (the index seed stays
   for a session without one), so a NAT subscriber's upstream takes
   at most one hop: policer and NAT on one worker. Downstream the
   port tree's owner stays where ADR 0060 point 5 put it (out2in on
   the NAT owner, shaping on the tree's owner: two directions, two
   owners). Per-worker state on the owner: the mapping (block,
   bitmap, rest ring, counters), the EIM table keyed by (network
   instance, inside address, protocol, inside port), the session pool
   with per-protocol LRU lists, the reverse table keyed by (outside
   address, protocol, outside port) for EIF, all in that worker's
   pools and bihashes, fixed-size at enable (never `pool_get` on a
   shared pool from a worker). Two read-mostly owner tables are the
   only shared structures: (inside network instance, inside address)
   to owner for in2out, and per outside address an array indexed by
   block (two bytes per block, 64 KB for a /24 pool) for out2in, which
   derives the block index from the destination port by arithmetic
   and reads the owner with one L1 load; nat44-ed's port arithmetic
   over per-worker slices was rejected because it either teaches the
   CP every UP's worker layout or forfeits the NUMA-local choice. The
   owner writes its own entries when the mapping arrives, never under
   the barrier; a reader racing a stale entry drops the packet as
   unmapped, which is the correct answer for a block whose mapping is
   not yet installed. A mapping add or delete is enqueued to the
   owner's list with an interrupt on a per-worker input node and the
   owner installs it in its own tables (vpp/plugins/CLAUDE.md's
   pattern); expiry is nat44-ed's lazy rule (one look at the
   protocol's oldest LRU entry per create, no walker); a per-worker
   interrupt sweep ends a withdrawn mapping's sessions. The worker
   barrier is taken for a pool appearing, leaving or resizing, a
   configuration change, and for nothing else (CGN-92, CGN-93,
   CGN-96, CGN-97). A packet on its owner takes no hop; one off it is
   enqueued once with `vlib_buffer_enqueue_to_thread`, congestion a
   counted drop; nothing on the dataplane waits for another worker.
   Counters are per thread per mapping and per pool, summed in the
   dump.
6. **The deadlock and the latency are answered by construction and
   gated by measurement** (CGN-92 to CGN-94, CGN-98). No lock any
   worker takes, no shared pool a worker writes, no main-thread walk
   over worker state, no barrier on a churning path, a handoff only
   off-owner and bounded, the ICMP echo and error paths on the owner
   with no process node in the path. The UP's latency guarantees
   assume polling workers on dedicated cores (bare metal, or a VM with
   pinned vCPUs and no oversubscription), which is how ADR 0048
   launches it; a hypervisor that deschedules workers is unsupported
   for those guarantees and a report from one is a deployment defect.
   The merge gates on the hardware hosts (ADR 0053), release build,
   full vectors: in2out and out2in on the owner at most 80 clocks
   over the untranslated forward, the first packet of a flow at most
   400, the handoff at most 150 per handed-off packet, an ICMP echo
   at most 40 over in2out, an ICMP error at most 120, a NAT-less
   subscriber on a build with cgnat loaded at most 5, the lookup's
   cache footprint at 10 million sessions per worker stated from perf
   counters; and one subscriber at one packet per second on the
   multi-worker box over a minute, where a bimodal RTT or a periodic
   stall fails the merge. The scenarios are research/cgnat.md option
   14's seven, written to ADR 0060 point 10's method.
7. **The keyed port choice within the block, for a hitless switchover
   with no session sync.** A backup member holds every mapping but no
   translation session, so the outside port a flow's first packet
   gets on the new active must be the one it had: the outside port is
   a keyed function of (inside port, protocol) within the block,
   linear probe on a collision, the key a 64-bit secret per pool that
   the nat component generates at the pool's first commit, records in
   the journal as a pool record, carries on the `NatPool` entity and
   never shows in state. Both members compute the same port; an
   established flow resumes on its next packet with the same outside
   port under EIM and its reply is admitted under EIF; the loss is the
   flows whose first-choice slot collided on the new member, measured
   by the exit suite as a bound. rfc6056's obfuscation (CGN-67) is met
   within the block by the key; a random choice (the note's first
   draft) would break every established flow on a switchover and was
   rejected; port preservation modulo the block was rejected as
   guessable (rfc7857 9). UP-to-UP session sync (nat44-ei's nat_ha as
   prior art) is deferred by name: the reopening condition is an
   operator whose long-lived flows must all survive a switchover.
8. **The contract: NatMapping beside the session.** `NatMapping` is
   the one mapping entity: emitted by install as a supporting entity
   of the session (cp-admission-pipeline.md stage 6) and by the
   static-mapping reconciler for the standalone path, keyed by the
   network instance name and the inside address, carrying the pool
   id, one or more blocks (outside address, port start, port end;
   CGN-10) and `session_id` and `ac_id` as observability only; the
   driver converts it into the one cgnat binapi upsert keyed by (fib
   index, inside address) after resolving the names (rule 5,
   CGN-100). The ServiceBundle's `nat_pool_id` and `NatBlock` and
   `NatPool`'s `alg_bitmask`, `address_pooling` and
   `outside_interface_ids` are deleted (draft fields nothing set);
   `NatPool` gains the behaviours in the RFCs' vocabulary, the
   deterministic variables, `max_sessions` and the port key;
   `NatBypass` is the pool's destination set (point 9). The session
   entity carries nothing about NAT and the session plugins know
   nothing of the mapping; the cost is a second entity and a second
   binapi call per NAT session in the same Apply batch, both on the
   interrupt path, accepted against rule 12's fewest calls because
   the independence is the M3 product. The capability's `nat_modes`
   answers from the plugin's own query; a profile naming a pool on a
   member without the mode is refused at admission (ADR 0032 point 5)
   and by the driver by name. Every binapi add is an upsert and every
   delete of what is absent succeeds (CGN-99); a mapping add naming
   an existing (fib, address) is its new block in that one handler on
   the owner.
9. **The network instances and the bypass.** A pool names its inside
   network instances through its inside prefixes (each with an
   instance name) and one outside network instance; the mapping is
   keyed by (instance, inside address) on the CP and (fib index,
   address) on the UP; the out2in DPO sits on the outside prefixes in
   the outside instance's FIB and the translated packet continues in
   the inside instance's FIB (osvbng ADR 0006's shape, kept; CGN-74).
   The bypass is rfc6888 REQ-6's, destination based: a pool's
   `no-translate-destinations` list of prefixes and optional ports in
   the inside instance, carried as `NatBypass`; a subscriber that is
   not translated is a service profile without a `nat` container,
   nothing else exempts one (v0's source-based bypass that blackholed
   the subscriber is not reproduced).
10. **The tree and RADIUS.** A `osvbng-nat` module: `nat/pools/pool
    [name]` (point 3's leaves, `id` as the IPFIX natInstanceID,
    `mode`, the instances and prefixes, `filtering`, `timeouts`,
    `deterministic`, `no-translate-destinations`, a `state` container
    with rfc7659's counters), `nat/static-mappings/static-mapping
    [network-instance, inside-address]` (`pool`, optional `circuit`
    for the owner's NUMA set, optional pinned `outside-address` and
    `port-block`; a static mapping and a session on one address in
    one instance refused at commit), and `nat/logging/collectors/
    collector[name]` (point 12). The service profile gains a `nat`
    container with one leaf, `pool` (osvbng-qos's augment is the
    pattern); nothing is inline on a subscriber (ADR 0030 point 4).
    One RADIUS attribute, Veesix-Nat-Pool (26/66471/4), a string
    naming a pool, overrides the profile's for that session from an
    Accept and a CoA; it joins the CoA-mutable set (ADR 0045 point 8
    amended), and a CoA naming a new pool re-runs the services stage:
    a new block from the new pool, the old released, both logged, the
    entity re-asserted as one upsert per member. No other vendor's
    NAT attribute is read (rule 8a). The subscribers state tree gains
    a `nat` block (the pool, the blocks, the mapping's counters from
    the forwarding member) keyed by session, never by a handle.
11. **Capacity and its change.** The pool's `max-sessions` is the
    translation sessions the pool may hold on one UP, divided across
    that UP's workers at enable into fixed per-worker pools; the
    pool's state shows sessions against capacity and exhaustion is a
    counted refusal, never a realloc. A resize is a one-shot barrier
    that allocates the new per-worker pools and clears the old; the
    mapping and its block survive, every flow resumes on its next
    packet with the same outside port (point 7) and a TCP flow is
    picked up mid-stream (point 4). The leaf is classified
    entity-disruptive in the datastore so the commit is acknowledged
    with a warning that says exactly this; a shrink below the live
    session count is refused by the UP at apply with the count in the
    reason. A hitless chunked migration on the owner is deferred by
    name.
12. **Logging: IPFIX from the CP, replayed from the journal.** The CP
    holds the complete record in the CP-centric model (TR-459.2
    3.3.1.1, 4.1.1 step 5, R-17), so the nat component exports: per
    configured collector (address, port 4739 default, UDP with a
    `template-refresh` interval or TCP, a source network instance,
    the observation domain id per CP instance; CGN-81, CGN-84,
    CGN-87), the rfc8158 Port Block Allocation and De-allocation
    records (natEvent 16 and 17) with observationTimeMilliseconds
    from the CP's clock at the allocation, sourceIPv4Address,
    postNATSourceIPv4Address, portRangeStart, portRangeEnd,
    natInstanceID and an enterprise element under PEN 66471 for the
    inside network instance name (CGN-78, CGN-88; the IANA ingressVRFID
    is a node-local table number and would break rule 5), the
    Addresses Exhausted, Ports Exhausted and per-user quota records
    from the UP's status events rate-limited at the CP (CGN-80), the
    deterministic configuration record (CGN-72); templates ahead of
    data and refreshed over UDP, the sequence number per collector
    counting data records (CGN-82, CGN-83). The block changes only at
    admission, termination and a pool CoA, which the journal records
    with their times, so after an outage the events replay with their
    original timestamps and are at-least-once (rfc7011 5.1 allows the
    export time to follow the record time). The UP carries no
    exporter and session events (4 and 5) are not exported (rfc8158
    4.6.1). SCTP (CGN-85's MUST) is deferred with its condition, a
    collector that needs it; syslog carries the same events through
    the system module's target; RADIUS accounting of blocks is
    deferred until a standard attribute or a customer names one.
    v0's HTTP exporter is not ported: its delivery was at most once
    from a memory queue.
13. **Standalone CGNAT and the plugin as a peer** (CGN-95). The
    plugin owns its graph position and its tables: `cgnat-in2out` is a
    feature on `ip4-unicast` of the interfaces in a pool's inside
    instance (behind bng-ipoe-input and bng-pppoe-input on a BNG,
    directly on the static circuits of a standalone UP), keyed by (rx
    fib index, source address) and knowing no session; the
    `cgnat-outside` DPO sits on the outside prefixes. The owner rule
    comes from bng_qos through `vlib_get_plugin_symbol` as the plugin
    guide prescribes for a library; without it the plugin reports
    `nat_modes` empty and refuses enable. A standalone UP loads
    bng_punt, bng_srg, bng_qos and cgnat and no session plugin; its
    mappings come from `nat/static-mappings` through the nat
    component's reconciler, identical on the wire to the pipeline's;
    its circuits are the access module's static circuits (ADR 0028)
    in the inside instance; its resilience is the Srg's prefixes
    exactly as the BNG's. The CP side is one component,
    `internal/cp/nat` (the module, verifier, allocator, pool and
    static-mapping reconcilers, the exporter), called by the
    pipeline's services and install stages and by the static path.
14. **Resilience** (rule 10, CGN-101, CGN-102). The `NatPool` and
    `NatBypass` reach every UP the pool's instances are on; a
    session's `NatMapping` reaches every member placement names and
    the backup installs it with its owner tables exactly as the
    active (TR-459.2 4.4); translation sessions are each member's own
    and are re-created by traffic with the same ports (point 7); the
    pool's outside prefixes are the Srg's public prefixes and the
    inside prefix the private one with the virtual MAC (CGN-16 to
    CGN-18, CGN-24), advertised per state as ADR 0038 projects them;
    a switchover changes who forwards and which member's prefixes are
    advertised and nothing of what either holds, and emits no log
    event (rfc7422 3.1; the PBA record was written at allocation); a
    CoA changes what both hold; CP failover restores the blocks from
    the journal and the pools from the committed tree while the UP
    keeps translating; a dataplane restart re-asserts every mapping
    from the agent's mirror and the owner starts every block's rest
    ring at the restart time so no port is handed out for 120 s
    after a state loss (CGN-35); a mapping-level reconcile diffs the
    journal's mappings against the UP's dump.
15. **The exit suites** (research/cgnat.md "Exit"), continuing the
    numbering after 35: tests/36-cgnat-ipoe (v0 08, 12, 34),
    tests/37-cgnat-pppoe (v0 10, 13), tests/38-cgnat-deterministic
    (v0 09, 11, never run there), tests/39-cgnat-vrf-bypass (v0 53),
    tests/40-cgnat-icmp (v0 54 plus hairpinning and EIF),
    tests/41-cgnat-ipfix, tests/42-cgnat-standalone; every switchover
    case runs with NAT streams and asserts the resolved outside
    address and port unchanged with the loss bounded; tests/03, 10,
    18, 32 and 33 green on the same images. v0's suites are rewritten
    from their intent, never their text.
16. **The implementation issues**, four in order, each one plugin
    increment with its own measurement and suites, as WP8's three
    were: (1) the plugin core with PBA for IPoE: the module's pools
    and the profile's container, the nat component and the PBA
    allocator with the keyed port choice, the services and install
    stages, Veesix-Nat-Pool in Accept and CoA, the contract change of
    point 8, the owner tables and per-worker tables, EIM and EIF, the
    handoff, lazy expiry, the TCP state machine, `max-sessions` and
    the resize class, the counters and the state tree, the driver's
    upserts, tests/36, the throughput, handoff, churn, latency and
    pool-change scenarios; (2) PPPoE with the one-seed owner (the
    bng_qos minor and both session plugins' seed), ICMP queries and
    errors, hairpinning, fragments, the portless refusal, tests/37
    and 40, the ICMP budget rows and the cross-socket scenario; (3)
    deterministic mode, the multi-instance identity, the destination
    set, tests/38 and 39; (4) IPFIX logging and the standalone path:
    the collectors, the exporter, the templates and the journal
    replay, the static mappings and circuits, the standalone UP
    image, tests/41 and 42. Ledger mapping: CGN-1 to CGN-3, CGN-7 to
    CGN-12, CGN-14 to CGN-19, CGN-21, CGN-23 to CGN-25, CGN-27 to
    CGN-32, CGN-34, CGN-35, CGN-37, CGN-38, CGN-40 to CGN-45, CGN-47,
    CGN-50, CGN-54 to CGN-57, CGN-67, CGN-89 to CGN-93, CGN-96 to
    CGN-102 close with (1), and CGN-101's switchover with (1)'s
    suite; CGN-48, CGN-51 to CGN-53, CGN-58 to CGN-66, CGN-68, CGN-94
    with (2); CGN-33, CGN-69 to CGN-75 with (3); CGN-39, CGN-76 to
    CGN-84, CGN-86 to CGN-88, CGN-95 with (4). Each row closes with
    the test the design doc names, never with this ADR.
17. **Deferred by name** (the note's rows, each with its reopening
    condition): the UP-centric model (CGN-6, CGN-13, CGN-20, CGN-22:
    a UP that advertises only it); static port forwarding (CGN-4,
    CGN-5, CGN-26: a customer or a PCP deployment); PCP (CGN-36: a
    subscriber-side need); ALGs (CGN-49: FTP active mode first, when
    named); IPFIX over SCTP (CGN-85: a collector that needs it);
    rfc5508's code 13 for a refused session (CGN-65: rfc6888 REQ-11's
    code 1 is a CGN's); the dynamic external interface rule (CGN-46:
    the outside is a configured prefix); a dedicated outside address
    for portless protocols; address pooling other than paired;
    UP-to-UP session sync; a hitless resize; RADIUS accounting of
    blocks; the remaining rfc7422 algorithms.

## Consequences

- osvbng-vpp gains the `cgnat` plugin written fresh to the plugin
  guide: the per-worker tables, the owner tables, the interrupt
  delivery of mappings, the keyed port choice, the TCP state machine,
  the ICMP paths, hairpinning, its capability query, all idempotent
  from the first commit; bng_qos gains the (instance, IPv4) seed as a
  minor and bng_ipoe and bng_pppoe use it (a plugin API minor each).
  Nothing of osvbng_cgnat is ported.
- The CP gains the osvbng-nat module, the nat component (verifier,
  allocator, reconcilers, exporter), the services stage's pool
  resolution, the install stage's supporting entity, the RADIUS
  attribute and the CoA set, a contract minor version deleting draft
  fields never set, and an IPFIX encoder with golden tests.
- Two calls per NAT session on the SCi and the binapi, both on the
  interrupt path; measured in the churn scenario.
- A switchover loses the flows whose first-choice port collided on
  the new member; a resize resets in-flight translation state on that
  pool after an acknowledged commit. Both are stated to the operator
  and measured, and both have a named deferral that removes them.
- The latency rows hold on dedicated cores; the deployment guide
  states it and the hardware hosts gate every merge, which puts them
  on the critical path of four merges.
- The standalone product at M3 is the same module, component,
  entities, plugin and suites with static mappings and circuits; no
  new design is needed for it.

## Alternatives considered

- **The UP-centric model, or both models now:** two allocators and
  two reporting shapes for no UP that advertises it; rejected (R-7's
  letter deferred with its condition).
- **Reserved dynamic ranges on the UP (TR-459.2 3.3.1 as written):**
  a second allocator whose output HA must carry; rejected.
- **nat44-ed as a library:** one shared bihash every worker writes
  and a barrier per API handler; both fail the doctrine; its lazy
  expiry and port arithmetic are cited, not linked.
- **det44 on the UP:** a flat vector claimed by CAS with a main-thread
  walker; the mapping is identical when the CP computes it.
- **Port arithmetic for the out2in owner:** teaches the CP worker
  layouts or forfeits NUMA-local owners; the two-byte table replaces
  a division with an L1 load.
- **A flow hash first (nat44-ed):** the owner must be known before any
  per-worker table is consulted; a shared flow hash is what the owner
  tables remove.
- **A random port within the block:** breaks every established flow
  on a switchover; port preservation modulo the block: guessable.
- **UP-to-UP session sync now:** an export per session create and
  close on the hot path and a second state machine; deferred.
- **NatBlock inline on the ServiceBundle:** one call, but cgnat
  becomes a dependency of both session plugins and the standalone
  path needs a second route into the same table.
- **The IPFIX exporter on the UP:** no MAC or circuit in the record,
  a restart loses the unsent, spinlocks and atomics on nat44-ed's
  version; or both planes exporting, for per-session events nobody
  asked for.
- **A hitless chunked migration on a resize:** a two-pool lookup with
  a generation bit for an operation an operator does rarely; deferred
  by name.
- **A UP launch setting for the session capacity:** one number for
  every pool and a dataplane restart to change it.
- **A 1:1 outside address mode for portless protocols now:** a second
  allocation shape for a protocol mix no customer has named.
- **APDF as a filtering option, or EIF only:** the first is what the
  RFCs discourage for a CGN and v0 had by accident; the second leaves
  no knob for an application that needs ADF.
- **Reading other vendors' NAT attributes:** a mapping the server
  does; one Veesix attribute.
- **Porting osvbng_cgnat and fixing it:** the shared pool, the
  barrier'd walk and the `sw_if_index` on every message are its
  shape, not its bugs.

## Amendment (2026-12-06, vbng #610): a block's ports are held once per protocol, and the bound of point 7 is the same protocol's alone

The problem. Point 7 keys a flow's outside port by (inside port,
protocol) and probes on a collision, and the plugin kept one in-use
bitmap per block for every protocol. A subscriber's UDP flow and TCP
flow whose keyed slots coincided therefore took their ports in arrival
order: the first got the slot, the second the next one. On the member
that became active the first packets could arrive in the other order,
and the two flows held each other's port number. Their downstream
packets, still aimed at the ports of the first member, found no
endpoint of their protocol and were dropped until the flows were made
again. The lab's subscribers run one UDP and one TCP stream each, so
this was the whole of what its switchover cases could hit: one chance
in the block size per subscriber, one in sixteen for the subscriber
with a block of sixteen, and the nightly 47599917083 was red on it
(tests/41, a downstream UDP flow that stopped at the switchover).
Reproduced by hand on tests/41's lab: forty UDP flows of one
subscriber opened on up1 in ascending order and on up2 in descending
order, eight of forty on another port.

1. **The port space is per protocol** (Brandon, 2026-12-06). A UDP
   port, a TCP port and an ICMP identifier of one number are three
   ports: rfc4787 and rfc5382 name a mapping by its protocol, and the
   plugin's EIM and reverse tables were keyed by protocol already. Each
   block of a mapping holds its in-use bitmap and its rest ring once
   per protocol. Two flows of different protocols never contend for a
   slot, so each resumes on its keyed port on any member whatever the
   arrival order, and a block of n ports serves n flows of each
   protocol. The exhaustion event and the CP's Ports Exhausted record
   carried the protocol before this and are unchanged; `ports-in-use`
   counts held ports over the protocols and can exceed the block's
   size. The block records (rfc8158) name a port range and are
   unchanged. Rejected: detecting the coincidence in the suites and
   leaving the subscriber's flows out of the assertion, which keeps a
   loss an operator's subscribers would see for the sake of one bitmap.
2. **The bound that remains** is point 7's, narrowed: two flows of
   one subscriber and one protocol whose keyed slots coincide may hold
   each other's port on the new member. It is inherent to a choice
   made per flow with no session sync (the set of ports held is the
   same on both members; which of the colliding flows holds which is
   the arrival order's), and UP-to-UP session sync stays deferred with
   point 17's reopening condition. The suites state it (Brandon,
   2026-12-06): every switchover case asserts every stream flow, which
   is exact now, and one case of tests/36 opens forty flows of one
   protocol in the two orders and asserts that the ports held are the
   same set on both members.
3. **The rest is the state loss's, never a returning session's.** The
   driver marked a mapping as re-asserted after a state loss when it
   had ever programmed the mapping's id, and the id is the session's,
   so a subscriber who disconnected and returned had every port of its
   new block resting for `port-reuse-timeout`. Point 14's reading of
   2026-11-21 stands (a fresh block is free at once): the driver
   forgets the id when the CP deletes the mapping. The released
   block's rest is the allocator's, as before.

Found beside it and not the product's: bngblaster rebuilds a NAT
downstream flow's packet only when a transmit tick finds its upstream
flow with no learned source, so a stream-reset under running upstream
flows could leave a restarted session's downstream flow aimed at the
block it held before (tests/41's other failure, one run in ten). The
suites' reset now stops the upstream flows across it.

## Amendment (2026-12-15, osvbng #679 and #681): a static mapping's instance is never the outside one, and a static prefix is every address of it

Found with a real BNG behind a standalone box (design/cgnat.md, the
fourth section), a phone and a DHCP client online through both.

1. **A static mapping in its pool's outside instance is refused at
   commit.** A static mapping has no circuit, so the user plane runs
   the inside translation on every routed interface of the mapping's
   instance (point 13's reading 1). With the inside link and the
   uplink in one instance the uplink is one of them: a reply arriving
   there was taken for an inside packet with no mapping and dropped,
   so the box translated outward and lost every flow, with nothing
   said at commit. The inside is an instance of its own, and its way
   out is leaked from the outside instance; a default route that is
   static there is leaked when that instance's BGP family
   redistributes STATIC.

2. **`nat/static-prefixes`: an inside prefix whose every host address
   is a static mapping of its pool** (Brandon, 2026-12-15, through
   the question tool). A standalone box translates only an address
   that has a mapping, and one entry an address does not reach past a
   handful of hosts: five subscriber addresses of the BNG took five
   entries and a sixth subscriber would have been dropped. The prefix
   is expanded where the tree is read, so its addresses are static
   mappings in every way: the same key, allocation, entity and
   placement, and no dataplane change. An address with a
   `static-mapping` of its own keeps it, pool and pin. Every host
   address is mapped, which for a /31 and a /32 is every address;
   nothing shorter than a /16.

   The cost is stated and checked: each address holds a block from
   the commit on, whether it sends or not, so a pool with fewer
   blocks than the mappings drawn from it is refused with the count.
   Allocation on the first packet of an unknown inside address, with
   its punt, its rate limit and its idle release, was the
   alternative and waits for someone who must oversubscribe a
   standalone box.

3. **A pool the upstream routes statically names no resilience
   group.** The group is what advertises the outside prefixes and so
   what needs BGP in the outside instance; a pool without one needs
   none. Documented, not changed: the first configuration of the
   exercise named a group it had no use for and read the refusal as
   a gap.
