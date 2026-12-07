# ADR 0034 - The bng_pppoe dataplane shape: a session pool with a DPO per host route, no interface per session; the echo on a main-thread timer wheel with one flag the workers set; the keepalive as a binapi event; a per-interface backup gate

- Status: Accepted (Brandon, 2026-10-18, as written, after the lab
  suites of vbng #158 ran on it; two defects found there were fixed
  inside the shape, vbng-vpp #7 and #8, and one gap is recorded in
  Consequences). Point 4 amended by ADR 0035: the activation
  announce closes the gap, a port leaving backup sends each
  session's Echo-Request at once, paced, not one interval later.
  Point 1 amended by ADR 0043: the session line carries the MSS
  clamp values and the encap and input nodes rewrite SYNs.
- Date: 2026-10-18
- Deciders: Brandon
- Issue: vbng #155

## Context

ADR 0032 points 7 and 8 fix what the UP does with the LCP echo and
what a backup member does; the bng_pppoe plugin is the first code
written to them. How a PPPoE session is represented in VPP is not
decided anywhere, and the two prior arts disagree with rule 4.

The upstream VPP pppoe plugin (Apache-2.0, Intel 2017), and v0's
osvbng_pppoe derived from it, create one vnet interface per session:
`vnet_register_interface` registers two graph nodes (output and tx)
per hardware interface and runs under the worker barrier, each
interface carries a per-thread node runtime, and the FIB resolves the
client's host route through a midchain adjacency on that interface
whose fixup writes the PPPoE length. The shape buys per-interface
counters and feature arcs and costs two nodes and a barrier-held
registration per subscriber: at ten thousand sessions the graph has
twenty thousand extra nodes and every session add rewrites every
worker's node runtime. That is the storm failure mode a BNG exists to
survive. v0 never reached the question because its echo lived in Go
(pppoe.md defects 3 and 13).

The echo needs per-session timers (one every `interval_seconds`,
default 30 s), a liveness flag written when a worker sees the peer's
echo and read when the timer fires, a way to tell the control plane
about a timeout, and the backup rule: a member in backup generates
and answers nothing (R-108, TR-459 4.4.1). The plugin may not read
bng_srg's state directly (plugins/CLAUDE.md: cross-plugin references
go through graph arcs, never symbols), and the local MAC a session
answers with is the group's virtual MAC on a grouped port, which only
the driver knows.

## Decision

**A PPPoE session in the dataplane is one pool entry found by a
bihash on (client MAC, session id) upstream and by a DPO on the
client's host route downstream. There is no interface per session.
The echo runs on the main thread from a timer wheel, with one atomic
flag per session that any worker sets when the peer's echo is seen
and the timer clears when it fires. A timeout is a binapi event. A
backup member is a per-interface gate the driver sets, and the
driver supplies the local MAC and the tags of the rewrite.**

1. **Session state.** `bng_pppoe_session_t` is a cache-line sized
   pool entry holding what the data path reads per packet: the
   rewrite (Ethernet header with the local and client MACs, the tags,
   the PPPoE header with the session id, the PPP protocol), the
   client IPv4 address, the decap FIB index, the transmit interface
   and the MRU. Upstream, `bng-pppoe-input` looks the frame up by
   (source MAC, session id) in a bihash_8_8, exactly the key the
   upstream plugin uses and the key rfc2516 section 4 defines a
   session by. Downstream, the client's /32 in the session's VRF is
   a FIB entry with a special DPO of the plugin's own type whose
   index is the session; `bng-pppoe-encap4` is the DPO's node and
   does what ip4-rewrite and the midchain would have done: TTL check
   and decrement, checksum, the MRU check (ICMP when DF is set, a
   counted drop otherwise; fragmentation is not performed), the
   rewrite prepended with the length written. Per-session counters
   are the plugin's own combined counters per thread, indexed by
   session, which is what SessionStatsReport will read (ADR 0033).
   Session add and delete are binapi handlers, so they already run
   under the barrier VPP holds for every API message; the pool and
   the bihash are written only there.

2. **The echo.** `bng_pppoe_echo_t` is a second pool entry per
   session on its own cache line, so the flag never shares a line
   with the data path. A worker that receives a valid Echo-Request or
   Echo-Reply for the session (valid: the magic equals rx_magic when
   rx_magic is set, TR-459 6.9.8) stores 1 into `peer_seen`. A
   process node on the main thread drives a timer wheel (1 s ticks,
   three wheels with overflow, so any interval fits) with one timer
   per session; when a session's timer fires it exchanges `peer_seen`
   with 0 and applies ADR 0032 point 7: seen clears the miss count
   and a timeout; not seen after a request counts a miss; the
   `max_missed`-th miss emits the event and stops generation; a
   timed-out session re-emits once per interval; otherwise one
   Echo-Request leaves carrying tx_magic, built from the session's
   rewrite and sent through interface-output in one frame per tick.
   The Echo-Reply to a received Echo-Request is built in place on
   the worker: the MACs swapped (the received destination is our
   identity, virtual or port MAC, so no lookup), code 10, the
   Identifier and Data kept (rfc1661 5.8), the magic replaced by
   tx_magic. Echoes of a session whose offload is enabled are never
   punted (6.8.5); every other LCP code and every other control
   protocol is punted through `bng-punt-shm-tx` as before, as is an
   echo for a session the plugin does not hold or whose offload is
   disabled (the CP's answer path, ADR 0032 point 8).

3. **The keepalive event** is a binapi event
   (`bng_pppoe_keepalive_event`) sent to every client registered with
   `want_bng_pppoe_keepalive_events`, carrying the plugin's session
   index and the (interface, client MAC, session id) triple. The
   driver maps the triple to the contract session id and hands the
   agent a SessionEvent KEEPALIVE_TIMEOUT. VPP's own interface events
   are the precedent; the punt rings carry frames, not facts.

4. **The backup gate** is `bng_pppoe_interface_set_backup
   (sw_if_index, backup)`: a bitmap keyed by the interface a session
   is reached through (the circuit's parent port, resolved at add).
   On a marked interface no Echo-Request is generated and a received
   Echo-Request is dropped and counted (R-108, ADR 0028 point 6), and
   the timer keeps the miss count at zero without emitting, so a
   port that becomes active starts from zero and sends its first
   request one interval later (ADR 0032 point 8). The driver sets the
   gate per logical port whenever it applies a group's state and
   clears it when the group goes; the plugin knows nothing of groups.

5. **The driver supplies the rewrite's identity**: the local MAC
   (the group's virtual MAC when the port is in a group, the port's
   MAC otherwise; TR-459 4.4.6, cp-component-architecture.md gateway
   identity) and the tags, derived from the circuit's shape, with a
   session on an inner-any circuit refused until the arrival context
   rides the session (the same gap the announce burst has). The
   binapi carries sw_if_index and MACs; both stay inside the driver
   (rule 5).

## Consequences

- No per-session interface: no feature arcs or interface counters
  per session. Per-session QoS and ACLs (ServiceBundle) attach to the
  session entry when they land, as the DPO node's own classification,
  not as interface features. Accounting counters are the plugin's.
- The encap node owns TTL, checksum, MRU and ICMP errors that the IP
  layer would otherwise provide; fragmentation of oversized
  downstream packets is not done (counted drop), the MSS clamp is the
  mitigation for TCP.
- IPv6 waits for step 6: the DPO type registers an IPv4 node only
  and the API carries the IPv4 address; adding IPv6 is a second node
  and a field, no reshaping.
- Workers and the main thread share one cache line per session once
  per echo interval (the flag), which is control-plane rate; the data
  path touches neither the flag nor the timer.
- The driver makes one call per logical port per group state change,
  never one per session; sessions programmed before their port joined
  a group keep the port MAC until re-applied (recorded gap).
- Learned on the lab (vbng #158, tests/10-pppoe-switchover): a port
  leaving backup sends nothing from the virtual MAC for its PPPoE
  sessions, because the activation burst of ADR 0028 decision 5 is a
  gratuitous ARP per IPoE address, so the access network moves the
  MAC to the new port only on the first Echo-Request, up to
  `interval_seconds` later, and the subscriber's upstream is dropped
  until then. Brandon's direction (2026-10-18): the plugin sends each
  session's Echo-Request at once when its port leaves backup, then
  per interval, which amends ADR 0032 point 8's "one interval later"
  and gets its own ADR with the plugin change. The constraint he set
  for that ADR: no burst. Spread the activation echoes across the
  first interval (the timer wheel's per-second walk is the pacing),
  because tens of thousands of LCP frames in one tick are a
  main-thread storm here and a flood toward OLTs that police control
  traffic; the same question is asked of the ARP burst.
- A session's binapi add is one message, under VPP's API barrier like
  every other plugin's; an mp-safe handler with a preallocated pool is
  the follow-up if a storm measures badly.

## Alternatives considered

- **One interface per session with a midchain adjacency** (upstream,
  v0): two graph nodes and a barrier-held registration per
  subscriber; rejected on rule 4.
- **A midchain adjacency on the circuit without an interface**:
  fights VPP's neighbour machinery for an interface the plugin does
  not own (ARP probing, rewrite refresh); rejected as fragile.
- **The echo timer per worker**: a session's frames can arrive on
  any worker, so the timer would need handoff or shared state on the
  data path; the main-thread wheel touches one line per interval.
- **The plugin reads bng_srg's group state**: a cross-plugin symbol;
  rejected by the plugin guide.
- **The gate per session**: one binapi call per session per
  switchover; rejected for the per-port bitmap.
- **The timeout over the punt ring**: a fact, not a frame; the ring
  protocol would need a second descriptor kind. Rejected for the
  binapi event VPP already models.
- **The plugin derives the local MAC from the port's hardware
  address**: wrong on a grouped port, whose identity is the virtual
  MAC bng_srg holds; rejected, the driver knows and supplies it.
