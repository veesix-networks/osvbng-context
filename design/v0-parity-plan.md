# v0 parity plan: where osvbng stands and the road to osvbng feature parity

Written 2026-10-16 from a code-level survey of osvbng v0 (HEAD bbcf9e00)
and of this tree, under ADR 0018. Refreshed 2026-10-23 against the tree
at vbng #185 (the end of step 8 part 3) and again at the end of step 8
part 4 (#176): the "osvbng state" columns, the ported-suites table and the
work-package status column are of that date; the v0 facts are
unchanged. Living doc: the handover of a session
that ports a suite or closes a package updates it (handoff.md, session
rhythm). The v0 facts below come from the code, not v0's docs; where
the two disagree the code wins, and several v0 features exist only in
its docs. Parity therefore means parity with what v0 does, plus the
things v0 documented and never finished where they are real
requirements.

## How the gap is measured

Not in lines of code. v0's volume includes superseded generations
left by refactors, speculative API surface and half-wired features:
the August 2026 dead-code audit in osvbng-context
(design/dead-code-audit-2026-08.md) found 143 unreachable functions,
13 whole files and about 1,700 removable production lines, with
roughly sixty percent of findings being old generations that kept
compiling. osvbng reimplements each capability on the contract and
component model and will be smaller by design, so a line count
measures what v0 accumulated, not what parity needs.

The measure is behavior: v0's robot suites, ported to the osvbng lab and
passing. v0 has 55 suites; 16 run per PR, 5 are skipped (09, 11, 18,
19, 25), the rest run in local sweeps. At 2026-10-23 osvbng has 15 Robot
suites on its own lab (tests/01 to 13, all green on the box, 15 of
them coverage-harvested) which port 14 of v0's 55 in whole or in part;
the table of ported suites below says which and what each leaves open.

| Area | v0 suites exercising it | osvbng state at 2026-10-23 |
| --- | --- | --- |
| Config, commit, history, CLI, northbound | 21, 27, 28 | Built (ADR 0019, 0030): YANG datastore from component modules, candidate, commit, rollback and generations, impact classes, gNMI Capabilities, Get, Set and Subscribe, persistence on disk or as Secrets in the cluster (ADR 0050, the charts and tests/21-k3s-install at vbng #338); the compose rig drives it over gnmic; the gNMI listener's client CA, the mi service's transaction verbs and the CLI's configuration verbs with tests/26, 27 and 28 as v0 28, 21 and 27 (vbng #383, research/gnmi-listener.md); NETCONF configuration and retrieval over the same datastore with tests/34-netconf (ADR 0061, vbng #447) and its publication (rfc5277, rfc6470, rfc8639, rfc8640, rfc8641 on the subscription package gNMI Subscribe shares) with tests/35-netconf-notifications (vbng #451, #448) |
| Components, events, state restore | 32, 33, 34, restart keywords | Built: component runtime and in-process bus (internal/cp/bus, SessionEvent and the topics), journal with typed records and replay (ADR 0031), UP epochs and resync (ADR 0022, 0026); tests/02 is the recovery matrix, tests/09 is 33. Open: the broker transport (ADR 0016), 34 with CGNAT |
| Telemetry and show | asserted inside 39, 51 and others | gNMI Subscribe and the subscribers state tree partly filled; UP SessionStatsReport feeds accounting; the on-demand routing show on the osvbng-show origin. Open (step 7): the state trees complete, Prometheus, CLI show |
| Routing: FRR, VRF, L3VPN | 01, 20, 24, 25, 53 | Built (ADR 0038, step 8 closed): FRR per UP under watchfrr, routing entities over the SCi, the pool as the group's prefix with per-state policy, the kernel mirror, the FRR core in the lab, Track Logical Port and the active member's withdraw on port failure with CP promotion on port down (#176); 01, 20 and 24 ported (tests/12, 13-routing-policy, 05). 25 ported as tests/25-l3vpn (ADR 0057, #399, 2026-11-15: MPLS on the core uplinks, LDP over a P router, the subscriber VRF exported to VPNv4 from both members with the pool following the active across a switchover, the egress VPN label mirrored by osvbng-vpp's linux-cp patch 0005). VPNv6 (#403), VRF route leaking (#416, ADR 0058, tests/31) and OSPFv3 (#420, ADR 0059, 2026-11-17: the IPv6 loopbacks and links in the IGP, the trailer, the driver's clear on a router-id change) landed. Open: 53 (CGNAT) deferred to M3; IS-IS YANG when a suite needs it |
| IPoE: DHCPv4/v6, relay, proxy, LDRA, RA | 03, 05, 07, 18, 26, 35, 36 | DHCPv4 server on rfc2131, 2132 and 3046 with every message type, the ipoe frontend on the pipeline, IPAM with per-VRF pools, bng_ipoe with per-session counters and anti-spoof; 03 (v4 half), 05 and 36 ported (tests/04, 11); relay and relay-proxy built as modes of the ipoe frontend over the server CPRi through the UP (ADR 0039, design/dhcpv4-relay-and-proxy.md, DH4-31 to DH4-64 closed; contract v0.4; Kea 3 as the upstream, 07 ported as tests/14 on the two-UP group with a switchover mid-lease). DHCPv6 server on rfc9915 with every message type, the unified dual-stack session keyed by circuit and MAC, ipv6 and pd pools riding the group, the RADIUS IPv6 attributes (ADR 0040, 0042, design/dhcpv6-ipoe.md, the #203 ledger rows closed; 03's v6 half, 35 ported as tests/17 with live family toggles); RA and ND on bng_srg (#202); DHCPv6 relay and relay-proxy as the same modes over the server CPRi with kea-dhcp6 behind the core, the LDRA terminated under SERVER and nested under RELAY and PROXY (ADR 0040 points 8 to 11, the #204 ledger rows closed; 07's IPv6 half in tests/14, 26 ported as tests/16 on the two-UP group). Open: 18 (the Linux client, dhcpcd) |
| PPPoE and PPP | 04, 06, 22 | Built: the pppoe frontend on rfc2516, 1661, 1332, 1334, 1994, 4638 and 5072, bng_pppoe with the echo offload, the switchover announce and the IPv6 half (the SLAAC /64 and the delegated prefix per session, the anti-spoof by session line, the in-band DHCPv6 punt), IPv6CP with the group's EUI-64, SLAAC over PPP with the RA per link from bng_srg and the NA without link-layer options, in-band DHCPv6 for IA_PD on the step 6 engine, the RADIUS IPv6 attributes (ADR 0041 and 0042 amendments, the #205 ledger rows closed); 04 and 06 ported with their IPv6 halves (tests/07, 06-pppoe-radius), 33 (tests/09), 22 whole (tests/08: the rfc4638 half and the MSS clamp on the wire both ways), tests/10 dual stack across the switchover with the clamp on both members; the TCP MSS clamp per session in both plugins' nodes from the service profile's tcp-mss-clamp and Frontend.LinkMTU (ADR 0043, PP-111 to PP-116 closed, #221); the PPP engine in `internal/cp/ppp` since vbng #554 (ADR 0072, ADR 0082), the frontend in `internal/cp/pppoe`. Open: vbng #568 (a rebuilt session's MRU ceiling under rfc4638) |
| L2TP LAC and LNS | 30, 31, 44, 49 | The LAC built (design/l2tp.md, ADR 0069 to 0084): the l2tp component in `internal/cp/l2tp` with the rfc2661 control channel in the journal, tunnels shared by key, LNS selection with the dead list and osvbng-l2tp (vbng #560), on the pipeline's handoff (#557), bng_l2tp and the bridge in bng_pppoe (#558), the driver's L2TP path (#559), contract v0.15 (#555) and the group's local address (#556); 31 ported as tests/45-l2tp-lac against bngblaster. The LNS built (vbng #561, ADR 0087): the responder's side of the tunnel, the frontend for sessions on a tunnel group with ADOPT and RENEGOTIATE, the session installed at the ICCN and addressed at Commit, the link RA from the UP (bng_srg 1.7); 30 ported as tests/46-l2tp-lns against xl2tpd and pppd. The RADIUS tunnel attributes (#562, tests/47), a Router Solicitation and DHCPv6 inside an LNS session (#593) and the switchover and the takeover in both roles (#564, tests/48, which v0 never had) landed. Open: the extension AVPs (#563), several tunnel groups at one local address (#594); 44 and 49 with their transports (WP11) |
| AAA: RADIUS, local, CoA, VRF binding | 05, 06, 16, 23, 29, 36 | Built: local and RADIUS providers (rfc2865, 2866, 2869, 4679, 5997), accounting with interim and the stop after the active member's final report, Session-Timeout and Idle-Timeout enforced, Framed-Pool, Framed-Route carried, the IPv6 attributes (Framed-IPv6-Address, Framed-IPv6-Prefix as the SLAAC prefix, Delegated-IPv6-Prefix, the three pool names, Framed-Interface-Id, DNS-Server-IPv6-Address) read and accounted; 05, 06, 36 and 16's RADIUS half ported (tests/11, 06-pppoe-radius, 04, 13-radius-switchover). Disconnect and CoA on rfc5176 with scoped clients, the CoA re-running the services stage atomically across sessions (23 ported, tests/18-radius-coa, 2026-10-27). Framed-Route and Framed-IPv6-Route installed on every member next hop the session under an advertised aggregate, an uncovered one refused (ADR 0038 point 4 and its amendment, #369, 2026-11-11; tests/13 and 18). The server's and the dynamic authorization listener's sockets bound to a device of the CP's own namespace with `bind-interface` (research/radius-vrf.md, #374, 2026-11-11; 29 ported as tests/24-radius-vrf). The HTTP provider (ADR 0054, #378, 2026-11-11): a fixed versioned JSON document of ours over https, the same AuthResult and the same accounting lifecycle through the aaa Service's dispatcher, tests/25-http-aaa with the scripted server. The package is closed |
| HA and SRG | 02, 14, 15, 16, 17, 37, 45, 50 | Built on every step (ADR 0021): hot standby with sessions projected to every member, the CP-managed switchover both ways for IPoE and PPPoE with the announces (ADR 0035, 0037) and the routing following (ADR 0038); 02, 37 and 16's RADIUS half ported (tests/03, 10, 13-radius-switchover); restart survival and promotion on member loss (ADR 0046) with 15 ported (tests/20-restart-survival, 2026-10-29); 16 whole as tests/30-radius-failover (the active member stopped dead with Framed-Pool IPoE sessions, the accounting across the death decided by the ADR 0033 amendment of 2026-11-15, vbng #402); CP warm standby (ADR 0055): the shard's leader by Kubernetes Lease, the follower fed by journal shipping, the takeover as the one restore, proven on the two-UP group by tests/29-cp-takeover (vbng #394, 2026-11-13; v0 had no CP failover suite). Open: failure-driven switchover (14, 17; #176), 45 and 50 with the transports |
| QoS and HQoS | 19, 51, 52 | Decided (ADR 0060, research/qos.md): policing inside the session nodes on VPP policer objects, an owner worker per subscriber, a class scheduler, a port tree owned by one worker per port, two rate VSAs CoA-mutable. Built: policing (#428, 2026-11-17), the class scheduler (#429, 2026-11-18: tests/32's shaping cases, tests/33-pppoe-qos) and the port tree (#430, 2026-11-19: tests/32's three-tier share cases, tests/33's tree case). Deferred by ADR 0060 point 13: the LAG root with bonds in the port model, C-VID groups, a fourth level |
| CGNAT | 08, 09, 10, 11, 12, 13, 34, 53, 54 | Built for IPoE (ADR 0062 issue 1, #455, 2026-11-22): the cgnat plugin written fresh with per-worker sessions, owner tables delivered by interrupt, the keyed port choice and the handoff (vbng-vpp #37, measured on both hardware hosts, design/cgnat.md "As built"), the osvbng-nat module and nat component with PBA and paired pooling, NatMapping beside the session, Veesix-Nat-Pool in Accept and CoA, contract v0.10; 08, 12 and 34 ported as tests/36-cgnat-ipoe (both members, the CoA, the switchover both ways, the flap, the CP and dataplane restarts with the re-assert idempotent, the max-sessions resize). PPPoE, the ICMP paths, hairpinning, fragments and the portless refusal built 2026-11-23 (ADR 0062 issue 2, #456; vbng-vpp #38 API 1.1, vbng #465): 10 and 13 ported as tests/37-cgnat-pppoe (four dual-stack PPPoE subscribers on an N:1 circuit, two workers a member, the one-seed owner proved on both members, the switchover both ways), 54 as tests/40-cgnat-icmp (pppd subscribers and a Linux host: traceroute, Time Exceeded, Port Unreachable both ways, Fragmentation Needed both ways, the hairpin, EIF and ADF, GRE refused, a fragmented datagram out and back). Deterministic mode, the multi-instance identity and the destination bypass built 2026-11-23 (ADR 0062 issue 3, #457; vbng-vpp #39 API 1.2, vbng #468): 09 and 11 ported as tests/38-cgnat-deterministic (eight IPoE and four PPPoE subscribers under one deterministic pool, the computed blocks on both members, the reverse action, the overflow block, the switchover both ways, the D change acknowledged with the record logged again), 53 as tests/39-cgnat-vrf-bypass (one pool over two customer instances sharing a subscriber prefix, the no-translate set reached untranslated, the alarm, the release under its own key). IPFIX logging and the standalone UP built 2026-11-24 (ADR 0062 issue 4, #458; vbng-vpp #40 API 1.3, vbng #471): the CP exports rfc8158's block, exhaustion and quota records and rfc7422's configuration record from the journal over UDP and TCP at least once with a per-collector cursor (tests/41-cgnat-ipfix, 18 cases: templates ahead of the data, the sequence, the rate limit, the TCP replay, the CP restart, the retention); the CGNAT launch profile without session plugins, static mappings on the routed inside interface with its unmapped sources dropped, the group's advertised prefixes steering the aggregation router (tests/42-cgnat-standalone, 12 cases: the profile restart, the pinned block, the switchover both ways, the removed mapping). WP9 closed |
| L2GW, VXLAN, EVPN, pseudowire headend | 38, 39, 40 (two), 42, 43, 46, 47, 48 | Transport and circuit entities only |
| Platform: upgrade, restart, survivability | 41, 32, 33 | Helm decided, no chart yet; UP epochs and resync built, VPP and FRR outlive the agent; 32 and 33 ported (tests/02, 09, and 32 on the two-UP group in tests/20-restart-survival). Open: 41 as a chart upgrade |

Where a suite asserts a v0 behavior that was nominal or wrong (the
gap table below names them), the ported suite asserts the correct
behavior, and the v0 suite is the floor, not the ceiling.

## Ported suites

Each v0 suite that an osvbng suite covers, in whole or in part, and what
of it is still open. A v0 suite not listed is wholly open; the gap
table names the package it belongs to.

| v0 | osvbng | Left open |
| --- | --- | --- |
| 01-smoke | 12-routing (OSPF and BGP from both members, the pool from the active), 01-ipoe-punt (forwarding) | the REST check has no counterpart (gNMI is the plane); LDP ported with tests/25; OSPFv3 waits for its suite |
| 02-smoke-ha | 03-srg-switchover | - (v0's node election is replaced by CP arbitration, or by each member's own port under track-logical-port, by design) |
| 03-ipoe-local | 04-ipoe-local | - |
| 04-pppoe-local | 07-pppoe-local | - |
| 05-ipoe-radius | 11-ipoe-radius | - |
| 06-pppoe-radius | 06-pppoe-radius | - |
| 35-ipoe-family-disabled | 17-ipoe-families (the live family toggles on a running profile, the punt verifier) | - |
| 07-dhcp-relay-proxy | 14-dhcp-relay-proxy (two Kea servers behind the core in both families, the two-UP group, a switchover mid-lease, the CP restarted, one server paused) | - |
| 26-dhcpv6-ldra | 16-dhcpv6-ldra (bngblaster as the LDRA against SERVER, RELAY and PROXY on tests/14's topology, the Relay-reply shape on the bridge, the scripted client's nested, untrusted, hop-limit and global-source chains) | - |
| 16-ha-failover-radius-ipoe | 30-radius-failover (five IPoE subscribers with the Accept's Framed-Pool addresses, the active member stopped dead and the backup promoted on its missed heartbeats, the RADIUS pool's path following on the core, the addresses kept with sessions-flapped 0, the accounting across the death v0 never read: no record at the promotion, the fold at once from the dead member's last push, each Stop counting both members; the member back backup, never reverted; the CP-managed move for IPoE; a session ending with its member dead and nobody to promote to, its Stop at once and the idle verdict withheld), 13-radius-switchover (PPPoE, CP-managed) | - |
| 20-routing-policy | 13-routing-policy | - |
| 22-mss-clamp | 08-pppoe-max-payload (both halves; the clamp proven on the wire both ways, which v0 never did), 10-pppoe-switchover (the clamp across the move), 04-ipoe-local (the IPoE clamp) | - |
| 24-vrf-lite | 05-vrf-isolation | a PPPoE subscriber in the VRF |
| 25-l3vpn | 25-l3vpn (the two-UP group as PEs, a P router between the members and the core PE, LDP and VPNv4, the pool's VPN route following the active across a switchover both ways, the downstream popped into the VRF, which v0 never proved) | VPNv6 (ADR 0057 point 3); a PPPoE subscriber in the VRF |
| 29-radius-vrf | 24-radius-vrf (the VRF device in the CP's own namespace made by the lab as the platform, the server's and the DAS's sockets annotated with the device in ss, the Disconnect through the VRF, the negative control with the leaf deleted) | - |
| - (v0 had no suite for its HTTP provider) | 25-http-aaa (the scripted server in FreeRADIUS's place over https, the request document, the reply onto the session, a reject, a wrong token, the server stopped and back, the start, interim and stop records, a CP restart with accounting continuing and a stop pending across it) | - |
| 32-ipoe-opdb-restore | 02-recovery (CP kill, state loss, fault window), 20-restart-survival (the two-UP group: agent and VPP kills on either member, a wiped mirror on either, the CP down with a VPP kill, dual stack, with accounting) | - |
| 15-ha-failover-pppoe | 20-restart-survival (the active member stopped dead, promotion on its missed heartbeats, the member back backup and never reverted; PPPoE and IPoE dual stack at a 10 s, 3-miss LCP keepalive, RADIUS accounting across every move) | - |
| 33-pppoe-opdb-restore | 09-pppoe-cp-restart | - |
| 36-aaa-empty-username | 04-ipoe-local | - |
| 37-ha-graceful-switchover-ipoe | 03-srg-switchover | - |
| 28-northbound-api-tls | 26-gnmi-tls (the TLS listener off loopback with the phase 1 user store: a password user, a token and a Subscribe accepted, TLS 1.3 negotiated and a 1.1 client refused, plaintext off loopback, no credentials, a wrong password, a wrong token, an untrusted CA at the client and the username-only form refused; a second CP behind a client CA refusing no certificate and another CA's at the handshake and authorizing the bundle's certificate with a username alone; the CLI with a token and with -cert, -key and -user; every refusal on the audit line without the secret) | - (v0's mTLS-only identity is replaced by the per-RPC principal from the metadata with the certificate as the connection's authentication, by decision) |
| 21-cli-openapi | 27-cli-config (the CLI's configure, set, delete, diff, commit and discard over the mi service's transaction verbs on per-principal candidates: the base document through a candidate, show as a table and a tree, set and commit, set and discard, the same principal's second configure refused, another principal's candidate refused at commit once running moved and kept, a disruptive change shown by diff and committed only acknowledged, a value the schema refuses never reaching the CP, help) | - (v0's global lock is per-principal candidates by design; `?` completion is its own issue when asked) |
| 27-api-pagination | 28-gnmi-subscribers (50 dual-stack IPoE sessions listed whole through one Get and one Subscribe ONCE, every id once, the CLI's 50 rows, the count the blaster's) | - (gNMI has no pagination: the whole tree once is OS-40) |
| 19-qos, 51-hqos | 32-ipoe-qos (sixteen RADIUS IPoE subscribers on three N:1 circuits of a two-UP group: the policer profiles' rates proven at bngblaster's receiver both ways, a one-rate policer, the exceed color marked, a RADIUS rate override, the counters in the subscriber state, a rate CoA and a profile CoA with no renegotiation, the shaped profile's rate at the receiver with the EF voice stream whole and the bulk cut, the scheduler counters, a rate CoA on the shaper in place, a switchover both ways keeping every rate; the port tree committed onto the port with every session live and hitless, the three S-VLAN groups sharing the 8 Mbit/s port by weight and the subscribers their group by rate at the receivers, a group rate change one hitless upsert, the shares across a switchover both ways, the tree draining and removed hitlessly) | - |
| 52-hqos-pppoe | 33-pppoe-qos (one dual-stack PPPoE subscriber on the group: the upstream policer at the core side, the shaped rate at the subscriber with the IPv4 and IPv6 voice streams whole, the scheduler counters, a port tree bounding the session under its S-VLAN group and removed hitlessly, a switchover both ways with no renegotiation) | - |
| 31-l2tp-lac | 45-l2tp-lac (bngblaster as the PPPoE client and the LNS, LOCAL AAA with the circuit's tunnel set: a session through the tunnel with PPP bridged both ways, a second session on the same tunnel, the ICRQ's and ICCN's AVPs read back, tunnel authentication, an LNS's CDN and StopCCN ending the PPPoE session with a PADT, the PADT ending the L2TP session, a dead LNS and the next of the set, control loss with the retry counters, each data header shape from the LNS) | - (the tunnel set from RADIUS is tests/47, vbng #562; IP through our LAC's tunnel and the switchover are tests/48, vbng #564, against our own LNS, since bngblaster's client sends no IP behind our held reply) |
| 30-l2tp-lns | 46-l2tp-lns (xl2tpd with pppd as two LACs, one on the userspace path and one on the kernel's, LOCAL AAA: a tunnel and a session from the minimal AVP set, with and without a Challenge; LCP, CHAP and PAP, IPCP and IPv6CP against pppd with the pool's address, the RA the member sends and the SLAAC address made of it; traffic both ways in both families; a second session on one tunnel; both PPP framing forms and the Length bit received; the offloaded echo answered and its failure ending the session; teardown from each end; an SCCRQ from outside the group's peers and a packet with another version dropped and counted; a control flood from one peer spending its own bucket) | a second session carried to the end of PPP (xl2tpd cannot place it; the case proves the two calls). Proxy LCP and proxy authentication from a LAC and the switchover are tests/48 (vbng #564), the accounting Stop tests/47 (vbng #562). v0's per-session VPP interface does not exist here by design: a session is an entry of bng_l2tp |

Not yet ported, by package: 18, 26, 35 (WP2
IPv6); 23 (WP3 CoA, WP8); 14, 17 (WP5 part
4, #176); 19, 51, 52 ported in part (WP8: the port tree with #430);
08 to 13, 34, 53, 54 (WP9); 25 (MPLS and L3VPN, with
WP11's transports); 38 to 40, 42 to 50 (WP11); 41 (WP12).

What osvbng has that v0 does not, and that parity must not lose: CP and UP
as separate artifacts over a reconciled desired-state contract with
epochs and resync; the identity rule (no node-local handles cross the
SCi); a journal session store with lease leadership; the L2-ignorant
CP; non-blocking logging; the per-thread punt rings.

## Gap table by area

Each row: what v0 actually does, what osvbng has, what parity builds.
"Beyond v0" marks requirements v0 documented but never implemented or
that TR-459 mandates; they are in scope because they are the reason
for the rewrite.

### Config datastore, commit, history, rollback

- v0: Go structs loaded from YAML, 141 dotted config paths with
  handlers run as deltas in dependency order. One candidate at a time
  under a global lock. Versions are change lists only, so rollback
  always fails and no API exposes it. No confirmed commit, no delete
  of nodes, commits write a startup file nothing reads at boot, and
  twelve sections (subscriber groups, profiles, DHCP, CGNAT, HA, L2TP,
  L2GW, dataplane, logging, monitoring, API, watchdog) are boot-time
  only.
- osvbng (2026-10-23): built as designed (ADR 0019, 0030,
  design/cp-config-and-reconcile.md): the datastore assembled from
  twelve component modules, candidate, commit, rollback, generations,
  impact classes, gNMI Capabilities, Get, Set and Subscribe,
  persistence on disk, observed-state reconcilers placing per UP (ADR
  0029). The CLI landed (ADR 0044); persistence in the cluster is
  Secrets, not a custom resource (ADR 0050); NETCONF configuration
  and retrieval landed (ADR 0061, vbng #447, tests/34-netconf) and
  its publication (vbng #451, tests/35-netconf-notifications).
- Parity build: the rest of the above. Beyond v0 by construction:
  real rollback, confirmed commit, per-principal candidates,
  persistence across restart, every section live.

### Operational event bus

- v0: in-process bus, 10000-slot channel, drops on full, one
  goroutine per handler per event so no ordering, no durability, 15
  topics (session lifecycle, programmed, restored, aaa request and
  response, egress, ha state, interface state, evpn tunnel, cgnat
  mapping, subscriber mutation and terminate, lac decision, ready).
- osvbng (2026-10-23): the in-process bus (internal/cp/bus) with typed
  topics, SessionEvent on it, the component runtime with managed
  lifecycle; the journal carries the transitions (ADR 0031). Open:
  the broker transport (ADR 0016's NATS or Redis Streams decision),
  the remaining v0 topics as their components land.
- Parity build: the bus with versioned protobuf events, bounded
  per-subscriber queues, per-key ordering (events for one subscriber
  are delivered in order), and the journal rule (state transitions
  ride the journal; the event is the notification). Topics map one to
  one from v0's list plus `config.committed`, `routing.*` and
  `up.*`. Broker transport is the ADR 0016 open decision.

### Cache, operational state, Prometheus, show commands

- v0: a memory-only cache (sessions, lookups, per-MAC counters), a
  SQLite opdb with per-component namespaces and JSON checkpoints
  written asynchronously, restore on restart with cause tracking.
  About 187 show paths, 60 of them polled every 10 s to feed about
  105 Prometheus metric names through an exporter plugin. No gNMI.
  The monitoring config block is ignored.
- osvbng (2026-10-23): the journal (ADR 0011, 0031) as the one durable
  store; Redis for the per-subscriber lock; the UP's StatusReport,
  SessionStatsReport, StatsQuery and NetworkInstanceStatus on the
  SCi feeding accounting and the group state; gNMI Subscribe; the
  subscribers state tree partly filled (the pppoe and accounting
  blocks fill at step 7); the routing show on the osvbng-show origin.
  Open: the state trees complete, Prometheus, CLI show (step 7).
  2026-10-25: the step 7 shape is ADR 0044 (research/operational-
  state.md), six issues #227 to #232; the 187 v0 paths are read
  against the research note's show-path checklist as the issues
  land.
- Parity build: YANG operational-state trees owned by each component
  (ADR 0019), served by gNMI Get and Subscribe (ON_CHANGE for
  lifecycle, SAMPLE for counters). Prometheus is a reader of the same
  state, not a second collection path. The CLI's show commands are
  gNMI Get over the state tree. UP counters arrive by SessionStatsReport
  on the SCi at the configured cadence; no 10 s vtysh or stats-segment
  polling loop in the CP. The 187 v0 show paths become the checklist
  for the state modules, grouped per component.

### FRR and routing

- v0: FRR in the same container as the daemon and VPP, in the
  dataplane netns. One full config rendered from templates and
  applied with frr-reload.py on every commit that touched routing.
  All state read by vtysh JSON polling at 10 s. HA's SRG prefixes
  added imperatively over vtysh outside the template, which a later
  reload would remove (untested). Routes reach VPP through linux-cp
  and linux-nl kernel mirroring. Subscriber host routes never leave
  the UP FIB; the core sees pool aggregates, SRG prefixes and
  redistributed connecteds. EVPN is type-3 only, point to point,
  learned from zebra's kernel fdb entries over netlink. No SR.
- osvbng (2026-10-23): ADR 0038 decided and three of its four issues
  landed: the routing entities over the SCi with capability gating,
  the osvbng-routing and osvbng-routing-policy modules, the pool bound to
  a group as its SrgPrefix with per-state policy; FRR 10.7.1 in the UP
  image under watchfrr, the linux-cp kernel mirror with VRF devices,
  the FRR driver rendering one file with the in-place group flip and
  an empty frr-reload delta, netlink instance status, the on-demand
  show; the FRR core router in the lab with 01, 20 and 24 ported and
  the switchover moving the core's path in 0.1 s; the fourth issue
  (#176): Track Logical Port on the port's kernel carrier decided in
  the driver, the active member's withdraw and report on its port's
  failure before any CP instruction, promote-on-port-down as the CP's
  committed generation, the 4.5.47.4 cases in suite 03. Open: a per-UP
  static next hop; a DPDK port's link from VPP's interface events.
  Suite 25 landed 2026-11-15 (#399, ADR 0057).
- Parity build: the rest of ADR 0038. Beyond v0: SRG prefixes inside
  the declarative render with no imperative writes (done), events
  instead of polling (netlink now, BMP with EVPN at M3).

### IPoE: DHCP server, relay, proxy

- v0: DHCP-triggered only, no data trigger, no static IPoE. DHCPv4
  server (DISCOVER, REQUEST, RELEASE only; no DECLINE, INFORM or NAK
  path), relay with option 82 format strings and server failover,
  proxy with local renewals until T1. DHCPv6 server (no
  Information-Request, Reconfigure, Confirm, Leasequery), relay with
  options 18/37/38, proxy keyed by DUID, LDRA termination. RA with
  prefix and SLLA only (no RDNSS, no MTU). Lease reaper, no ARP or
  ND liveness probing, unified or independent dual-stack mode,
  per-MAC session limit.
- osvbng (2026-10-23): the dhcpv4 engine on rfc2131, 2132 and 3046 with
  every message type, the NAK and RENEWING rules, option 82 as
  Identify evidence (research/dhcpv4-ipoe.md, DH4-1 to DH4-30); the
  ipoe frontend on the admission pipeline with the lease lifecycle in
  the journal; IPAM pools per VRF; bng_ipoe (ADR 0036) with per-session
  counters and anti-spoof; the per-MAC limit and session timeout.
  Suites 04, 06-dhcpv4-client, 11 and the IPoE halves of 02, 03 and
  12. Relay and relay-proxy built (ADR 0039, issue #196,
  design/dhcpv4-relay-and-proxy.md: the CP relays through the UP over
  a server CPRi, giaddr the group gateway, modes of the one frontend,
  the lease record's upstream arm, the transaction record in Redis,
  Kea 3 as the upstream in tests/14). Open: DHCPv6, RA and LDRA
  (step 6),
  the data trigger.
- Parity build: relay (rfc3046 option 82, giaddr) and proxy modes as
  frontend variants; dhcpv6 frontend on rfc8415 with server, relay
  and proxy, LDRA (rfc6221); RA on rfc4861 with RDNSS (rfc8106) and
  MTU; session-mode as in v0. Beyond v0: data trigger and static
  IPoE through the contract's TriggerRange, and optional ARP/ND
  liveness (rfc1122 and rfc4861 unreachability detection) as a
  per-group knob. Exit: suites 07, 18, 26, 35 and the v6 half of 03.

### PPPoE and PPP

- v0: full discovery with a hardcoded AC-Name, no service-name
  policy, HMAC AC-Cookie, rfc4638 max payload, TR-101 vendor tag.
  LCP with MRU, magic, PFC/ACFC, CHAP-MD5 falling back to PAP; no
  MS-CHAP or EAP. IPCP with DNS, IPv6CP, DHCPv6 and RA in-band. LCP
  echo generated in Go with fixed timers. MSS clamp. Session limit not
  enforced for PPPoE. LAC handoff decision from AAA tunnel attributes.
- osvbng (2026-10-23): the pppoe frontend on rfc2516, 1661, 1332 with
  1877, 1334, 1994 and 4638 (research/pppoe.md, PP-1 to PP-88 but the
  MSS rows): configurable AC-Name, service-name policy, the HMAC
  cookie, CHAP then PAP, max-payload; the LCP echo offloaded to
  bng_pppoe (ADR 0032, 0034) with the keepalive event through the one
  termination routine and the switchover announce (ADR 0035). Suites
  07, 06-pppoe-radius, 08, 09, 10, 13-radius-switchover. The TCP MSS
  clamp landed 2026-10-25 (#221, ADR 0043): per session in both
  plugins' nodes, both directions and families, from the service
  profile's tcp-mss-clamp over the negotiated MRU, proven on the wire
  by a raw SYN (22's MSS half, which v0 asserted on the API only).
  Open: PADO delay, per-group session limits.
- Parity build: the open items above; MS-CHAPv2 (rfc2759) only if a
  customer holds a RADIUS deployment that needs it. Exit: the v6 half
  of 04 (closed with #205) and 22's MSS half (closed with #221).

### L2TP LAC and LNS

- v0: both roles, rfc2661 control channel with Ns/Nr, tunnel auth
  both ways, L2TPv3 rejected. Hidden AVPs not decoded. One tunnel per
  subscriber session, no sharing. Failover only on local setup
  errors; LNS timeout or CDN does not fall through; the denylist is
  never populated; most profile knobs (session-limit, df-bit,
  retransmit, max-attempts, proxy-lcp-mode) are parsed and unused.
  RADIUS rfc2868 tunnel attributes are not decoded, so every LAC
  suite uses local auth. L2TP state is not HA-synced. LNS ignores
  proxy-LCP and proxy-auth.
- osvbng (2026-10-23): L2tpTunnel and L2tpSession entities; open
  contract item on whether the tunnel is CP-managed; nothing else.
- osvbng (2026-12-05): the LAC, vbng #560 on #554 to #559. The package
  `internal/cp/l2tp` exists: the codec with hidden AVPs, tunnel
  authentication, the reliable channel, the tunnel and call tables,
  the tunnel record, selection with the dead list, the handoff
  provider, osvbng-l2tp with its state and the `clear` action. Tunnels
  are shared by the key of ADR 0076, journaled and projected to every
  member of their group. tests/45-l2tp-lac ports 31. The LNS, the
  rfc2868 attributes, the extension AVPs and the switchover suite are
  vbng #561 to #564.
- osvbng (2026-12-05): the LNS, vbng #561 (ADR 0087). The component
  answers a LAC's SCCRQ on a tunnel group, a circuit with an L2TP
  transport placed on every member of its group, with tunnel
  authentication, the tie breaker, the limits and a clear for an
  exchange that stalls. `lns.go` is the pipeline frontend for the
  sessions: the PPP link over the session's entity, proxy LCP and
  proxy authentication adopted or renegotiated by the profile,
  authentication, addressing and services through the same stages
  as a PPPoE session. The session is installed on the UPs at the
  ICCN with no address and addressed at Commit, the UP sends its
  Router Advertisement (bng_srg 1.7) and offloads its LCP echo.
  tests/46-l2tp-lns ports 30 against xl2tpd and pppd. Open: the
  rfc2868 attributes (#562), the extension AVPs (#563), the
  switchover suite (#564), several tunnel groups at one local
  address (#594).
- osvbng (2026-12-06): IPv6 inside an LNS session, vbng #593 (ADR 0087
  points 22 to 30). The member answers a Router Solicitation inside
  a session with the session's RA, every limit the session's own,
  and the frontend serves in-band DHCPv6 (IA_NA, prefix delegation)
  through the server the pppoe frontend uses. v0 allocated and
  routed both and sent neither an RA nor DHCPv6.
- osvbng (2026-12-06): the resilience proof, vbng #564.
  tests/48-l2tp-switchover switches a LAC group and an LNS group over
  and back under their peers' tunnels (bngblaster's LNS, xl2tpd's
  call), our own LAC in front of our own LNS over each underlay
  family in ADOPT and RENEGOTIATE with both groups moved in one
  commit, and the CP leader killed under every tunnel. v0 pinned a
  tunnel to the node that opened it and had no switchover or takeover
  suite for L2TP.
- Parity build: l2tp frontend on rfc2661 including hidden AVPs
  (section 4.3) and proxy-LCP/proxy-auth on the LNS; rfc2868 and
  rfc2867 tagged tunnel attributes in the RADIUS provider; tunnel
  sharing per LAC-LNS pair with session limits; failover on SCCRQ
  timeout, StopCCN and CDN with a populated denylist and dead time;
  tunnels journaled and HA-projected like sessions. LNS endpoint
  selection is part of the load balancing section. Exit: suites 30,
  31, 44, 49.

### AAA

- v0: one provider at a time (local SQLite, RADIUS, HTTP), no chain.
  RADIUS with ordered-list failover, three-tier attribute mapping,
  VRF binding. Accounting start, interim, stop with gigawords; no
  Class echo, no Acct-Terminate-Cause, no Accounting-On/Off. Interim
  every 60 s regardless of Acct-Interim-Interval. CoA and DM on 3799
  with allowlist and replay window, but CoA only merges attributes
  into the stored session; nothing is reprogrammed. Session-Timeout,
  Idle-Timeout and Framed-Route are parsed and never enforced.
  rate_limit_up/down never applied.
- osvbng (2026-10-23): the aaa component with the local provider (users
  on the CP store, the username from a format over the evidence) and
  the RADIUS provider (research/radius.md, RAD-1 to RAD-64, RAD-78 to
  RAD-80; ADR 0033): rfc2865, 2866, 2869, 4679 and 5997, ordered
  failover with dead time and Status-Server, Message-Authenticator on
  every request, Framed-Pool, Veesix-Service-Profile with Filter-Id
  fallback; accounting as a lifecycle on the session context (Start at
  Commit, interim on Acct-Interim-Interval from the UP's reports, Stop
  after the active member's final report, Accounting-On per epoch),
  continuity across a switchover; Session-Timeout and Idle-Timeout
  enforced; Framed-Route carried in the entity. Suites 04, 06-pppoe-
  radius, 11, 13-radius-switchover; CoA and Disconnect on rfc5176
  (18-radius-coa); Framed-Route and Framed-IPv6-Route installed on
  every member next hop the session under an advertised aggregate,
  an uncovered one refused by name (#369, 2026-11-11); the server's
  and the DAS's sockets bound to a device of the CP's own namespace,
  v0 29 ported as tests/24-radius-vrf (#374, 2026-11-11); the HTTP
  provider as the fourth identity (ADR 0054, #378, 2026-11-11: one
  POST each way over a fixed versioned document, https only, trust
  as PEM leaves, a dead time, accounting through the ADR 0033
  lifecycle behind the aaa Service's dispatcher, Acct-Authentic
  Remote; tests/25-http-aaa with a scripted server in FreeRADIUS's
  place). Open: rfc2868 tunnel attributes (with L2TP), Class echo.
- Parity build: the open items; CoA on rfc5176 implemented as a
  pipeline re-run of the Services stage, so a QoS, ACL, VRF or
  timeout change is a new ServiceBundle asserted to the UP. Exit:
  suites 23 (with real reprogramming), 29; both ported.

### HA and SRG

- v0: two-node peer, per-SRG active/standby, election by priority
  then node id, tracked interfaces, warm standby (state in opdb, not
  in VPP), gRPC checkpoint sync with bulk resync, GARP/NA flood on
  promotion, virtual MAC via the srg plugin. L2TP and accounting
  counters not synced; standby restore uses only the first SRG
  interface.
- osvbng (2026-10-23): the Srg on the wire (ADR 0028) with the group's
  prefixes and per-state policy, bng_srg with the virtual MAC, the
  backup gates for ARP and punts, the rfc5227 activation announce (ADR
  0037) and the PPPoE echo announce (ADR 0035); sessions projected to
  every member (hot standby), the CP-managed switchover both ways
  with the core's route following (ADR 0038), accounting continuity;
  overlap switchover per 4.5.47.2. Suites 03, 10, 13-radius-
  switchover; a backup answers neither ARP nor ICMP for the gateway
  (#182, 2026-10-23); failure-driven switchover (#176): Track Logical
  Port decided by each member from its port's link, the active
  member's withdraw and report on port failure, the CP's promotion on
  port down as a configuration change that does not preempt back
  (v0's link tracking lowered a priority and relied on preemption).
  CP warm standby (ADR 0055, 2026-11-13): a two-replica CP with the
  leader by Lease and the follower's journal shipped, the takeover a
  restart of another process from the same journal, no flap and no
  accounting event across it, tests/29-cp-takeover. Open: N+2 group
  placement (the load balancing ADR), L2TP state, access-network
  signalling as a port state (pseudowire status).
- Parity build: per design. Beyond v0: hot standby (no restore on
  failover, done), N+2 spares, L2TP and counters carried because the
  journal carries everything. Exit: suites 14, 15, 17, 45, 50.

### QoS, CGNAT, L2GW, CoA-driven change

- v0: 2R3C policer, CAKE scheduler plugin with tins, three-level
  HQoS, RADIUS-driven rates at session creation only. CGNAT PBA and
  deterministic (deterministic suites skipped), EIM/EDM, multi-VRF,
  HA-restored mappings, HTTP exporter for block events (not durable),
  no IPFIX. L2GW static and dynamic circuits, DHCP or packet trigger,
  idle timeout, HA with disabled pre-install.
- osvbng (2026-10-23): QosPolicy, SchedulerProfile, Acl, Nat*,
  L2gwCircuit entities; cgnat is a per-worker-pools rewrite (todo);
  nothing else. 2026-11-19: QoS complete (ADR 0060, #428 to #430:
  policers, the class scheduler, the port tree, the two rate VSAs in
  the CoA-mutable set; 19, 51 and 52 ported as tests/32 and 33).
  2026-11-21: CGNAT decided (research/cgnat.md, ADR 0062; #455 to
  #458 in order): CP-centric blocks, PBA and deterministic as CP
  allocator modes, a per-worker cgnat plugin written fresh with owner
  tables and no barrier on a churning path, the keyed port choice for
  a hitless switchover, NatMapping beside the session, IPFIX from the
  CP, the standalone UP. 2026-11-22: issue 1 built (#455, osvbng-vpp
  #37): the plugin, the module and component, the services stage and
  the AAA layer, the driver, tests/36; measured on both hardware hosts
  (design/cgnat.md "As built"). 2026-11-23: issue 2 built (#456,
  vbng-vpp #38, API 1.1): PPPoE circuits with the one-seed owner, the
  ICMP paths on the owner, hairpinning, fragments, the portless
  refusal, tests/37 and 40; measured on both hosts (design/cgnat.md
  "As built (2026-11-23)"). 2026-11-23: issue 3 built (#457, osvbng-vpp
  #39, API 1.2): deterministic mode as a CP allocator mode with the
  reverse action and the record, the inside-prefix list keyed by
  instance, the destination bypass on the owner's miss path, tests/38
  and 39; measured on both hosts; #458 (IPFIX, the standalone UP)
  closes the package.
- Parity build: M2 for QoS and CGNAT as BNG services, M3 for L2GW on
  the attachment-circuit model. Beyond v0: mid-session change through
  CoA, IPFIX NAT logging (rfc7011) alongside the HTTP exporter, and
  standalone CGNAT. Exit: 08-13, 19, 34, 38-40, 51-54.

### VXLAN, EVPN, pseudowire headend

- v0: static point-to-point VXLAN tunnels (underlay default VRF only),
  EVPN type-3 learning via kernel mirror devices and a netlink fdb
  watcher, tunnels recreated on VTEP learn, the tunnel plugin's
  pseudowire headend so IPoE, PPPoE and LAC terminate on headend
  subinterfaces, HA by anycast VTEP plus SRG routes.
- osvbng (2026-10-23): VxlanTransport and PseudowireTransport on the
  attachment circuit, VxlanArrival on the circuit ref; nothing
  implemented (the handover shape carries them without lock-in, ADR
  0028).
- Parity build: the driver programs VXLAN transports and the
  pseudowire headend (bng_tunnel import); EVPN in the routing
  architecture below, with VTEP learning as a routing event rather
  than a netlink side channel. Scope decision at M3: type-3 parity
  first; type-2 and type-5 only with a pulling customer. Exit: 40,
  42-50.
- Decided 2026-12-07 (ADR 0091): circuits are sub-interfaces of a VPP
  vxlan tunnel on a osvbng-vpp patch, not a headend; the remote VTEP is
  read over netlink from the kernel mirror device, not BMP; the L2GW
  is a pipeline frontend with its own plugin.

### Platform: CLI, northbound API, upgrade, watchdog

- v0: OpenAPI-generated CLI over REST with mTLS or UDS and no app-level
  auth, a plaintext legacy gRPC gateway always on, a 14-stage signed
  upgrade pipeline for VM installs, a watchdog that restarts VPP and
  FRR and re-bootstraps.
- osvbng (2026-10-23): Helm charts from an OCI registry decided (ADR 0008),
  no chart yet; UP epochs and automatic resync (ADR 0022, 0026), VPP
  launched by the driver and FRR by the image's entrypoint under
  watchfrr, both outliving the agent; the UP survives a CP outage up
  to the fault window; no CLI.
- Parity build: the CLI as a gNMI and config-service client (ADR
  0019), authenticated by token and TLS from day one; upgrade is a
  chart upgrade with the UP surviving CP restarts by design; the
  watchdog role is the UP agent's dataplane epoch handling plus
  Kubernetes liveness. Exit: 01, 21, 27, 28 as gNMI equivalents (21,
  27 and 28 landed 2026-11-11 as tests/27, 28 and 26, vbng #383), 41
  as a chart-upgrade test.

## Routing architecture (proposal for the routing-placement ADR)

Decided by ADR 0038 (2026-10-19, research/routing.md): per-UP FRR,
entities over the SCi and the declarative render stand; three points
below are superseded: there is no ZAPI client and no BMP at step 8
(the agent reads the kernel RIB over netlink, BMP arrives with EVPN
at M3), and there is no PoolRoute entity (the prefix is the Srg's
SrgPrefix, a pool bound to a resilience group in configuration).

Problem: subscriber reachability must be advertised from where the
traffic lands, the UP; the CP must learn routing state in real time
rather than by polling vtysh; and the UP must keep routing while the
CP is unreachable (ADR 0003 survivability).

- **FRR runs per UP, as a sidecar container in the UP pod** (or a
  peer service on bare metal), in the dataplane netns next to the
  linux-cp mirror interfaces, exactly where v0 ran it but one per UP.
  The CP never talks to FRR.
- **Routing intent crosses the SCi as entities.** New contract
  entities under a routing group: RoutingInstance (per VRF: router id,
  ASN), BgpNeighbor and BgpPeerGroup, RoutePolicy (prefix lists,
  community lists, route maps as in v0's templates), StaticRoute,
  Igp (OSPF, IS-IS, LDP as v0 renders them) and PoolRoute (a prefix to
  blackhole and advertise, derived by the CP from IPAM pools and SRG
  state). The CP's routing component is a reconciler of the config
  tree (ADR 0019) that emits these entities; SRG transitions flip
  PoolRoute ownership, so there is no imperative write anywhere.
- **The UP agent's routing driver renders FRR config declaratively**
  from the entity set and applies it with frr-reload's diff mode,
  coalesced per reconcile. This is v0's proven apply path with the
  SRG bug removed by construction. FRR's per-daemon gRPC northbound
  (candidate and commit per daemon, needs a gRPC-enabled build) is
  the replacement when per-daemon transactions are worth the build
  dependency; the driver interface does not change.
- **Events, not polling.** Two feeds into the UP agent, both standard
  and both real time:
  - a ZAPI client to zebra (redistribute of every protocol, interface
    up and down, nexthop tracking, BFD session state), which is how
    every FRR daemon itself learns routing changes;
  - BMP from bgpd (rfc7854): peer up and down, route monitoring, and
    the l2vpn evpn address family, which gives EVPN type-3 remote
    VTEPs directly and retires v0's netlink fdb watcher.
  The agent turns these into UP StatusReport changes over the SCi and
  into operational state served by gNMI on the UP; the CP's bus gets
  `routing.peer` and `routing.vtep` events from the SCi intake. vtysh
  survives only as a debug passthrough for show commands, never as a
  source of control decisions.
- **Subscriber routes stay in the UP FIB** (session entities), as in
  v0; the core sees PoolRoutes. Kernel mirroring through linux-cp and
  linux-nl carries core routes into VPP, which keeps FRR unaware of
  VPP, as v0 did and as the reference-repos note records for VyOS.
- **EVPN**: zebra needs a kernel vxlan device per VNI to advertise it,
  so the driver keeps v0's mirror-device trick as a driver detail;
  learning moves to BMP. The driver programs VPP VXLAN tunnels from
  VxlanTransport plus the learned VTEP, recreating as v0 does until a
  dst-update API exists.

## Load balancing architecture (decided 2026-11-25, ADR 0065)

v0 has no subscriber load balancing; its only spread is SRG
active/standby per group, elected between the peers by priority. The
CUPS shape gives osvbng a better tool: the CP sees every UP in a group,
so placement is a CP decision, and TR-459 4.4 says the PADO delay
mechanism is unnecessary under one control entity. The proposal that
stood here (five layers: access-side placement, group placement, CP
shards, LNS pools, server-side spread) was read against the
specification in research/load-balancing.md (LB-1 to LB-25) and
decided as ADR 0065:

- **The group is the unit** (TR-459 4.4.3, 4.4.4). A session is active
  on one member, its group's, and moves only with its group by the
  switchover that exists. Spreading load is spreading groups' active
  roles across members.
- **A circuit may belong to several groups** (4.4.8): a
  `resilience-groups` leaf-list on the circuit, absent meaning every
  group of its port. The Place stage, between Identify and
  Authenticate, chooses a new session's group among the candidates
  whose active is associated with its ports up: a key with a lease or
  a session context on record goes to its record's group, otherwise
  to the candidate whose active member is active for the fewest
  sessions (weighted by `max-sessions` when every candidate's active
  advertises it), ties by group name. The session entities carry
  `srg_id`; the UP's local MAC, echo gate and gateway responder key by
  the session's group. The reply leaves from the chosen group's active
  only; the same frame punted by another member is dropped with a
  counter. A pool stays one group's; the profile's pool leaves become
  leaf-lists, one pool per group per kind.
- **The active member by policy**: a `placement` leaf on the group,
  `pinned` (today, the default) or `balanced` (the CP writes
  `active-member` as the Promoter does, the member with the fewest
  active sessions weighted by `max-sessions`). Evaluated at group
  creation, member join or leave and the operator's `rebalance`
  action, never at steady state; fault promotion untouched.
- **Deferred with reopening conditions** (ADR 0065 point 8): CP shards
  (a measured one-leader limit), the SSS interface (the BBF's SSS
  specification or a customer's steering function), PADO and DHCP
  offer delay (a segment shared with another vendor's BNG), dynamic
  prefix pull-back (a pool serving several groups), partial state (a
  UP advertising it), AAA-chosen placement (IPoE only), weighted
  RADIUS server selection (a starved server set), LNS pools (WP10).

Admission rate control sits under all of it: the contract's
PuntPolicer per circuit on the UP and the pipeline's bounded depth per
AC and per shard, so a storm on one group cannot starve another.

## Order of work and exit criteria

Milestones keep the plan doc's names. Each work package names the v0
suites that must pass, ported to the osvbng lab, before it is closed. The
phase 1 step numbers (design/phase1-ipoe-plan.md) are how the M1
packages are actually worked; the status column is of 2026-10-23.

| WP | Scope | Exit suites | Milestone | Status at 2026-10-23 |
| --- | --- | --- | --- | --- |
| 0 | M0 leftovers: lab verification of the L2-ignorant CP, static AC forwarding | 01-ipoe-punt, static AC assertion | M0 | Closed (steps 0 and 0b) |
| 1 | Config component, schema, gNMI Get/Set, component runtime and bus, re-cast of pipeline/ipoe/ipam | compose rig convergence; 21, 27, 28 as gNMI tests | M1 | Closed (steps 1, 1b, 2; persistence in the cluster as Secrets, ADR 0050, vbng #334; the gNMI equivalents of 21, 27 and 28 as tests/26, 27 and 28, vbng #383) |
| 2 | IPoE complete: DHCPv4 server/relay/proxy, DHCPv6 server/relay/proxy, LDRA, RA, lease lifecycle, dual-stack modes | 03, 07, 18, 26, 32, 35 | M1 | DHCPv4 server, relay and proxy and the lifecycle closed (steps 3 and 5; 03 v4 half, 07, 32, 36 ported); DHCPv6 server, RA and the unified dual-stack session closed (step 6 parts 1 and 2; 03 v6 half, 35 ported as tests/17); DHCPv6 relay and proxy with the LDRA closed (step 6 part 3; 07's IPv6 half, 26 ported as tests/16); open: the independent dual-stack mode (ADR 0040 point 2's seam, built when asked) |
| 3 | AAA: provider chain, RADIUS auth/acct, local provider, enforced timeouts; CoA/DM and Framed-Route install | 05, 23, 29, 36 | M1 | Providers, accounting and timeouts closed (step 4; 05, 36 ported); CoA and DM closed (step 9; 23 ported); Framed-Route install closed (#369); VRF binding closed (#374; 29 ported); HTTP provider closed (#378, ADR 0054; tests/25-http-aaa). Closed |
| 4 | PPPoE and PPP with LCP echo offload | 04, 06, 22, 33 | M1 | Closed (04, 06, 22, 33 ported; IPv6CP, SLAAC over PPP and in-band DHCPv6 after step 6 with #205; the MSS clamp with #221, ADR 0043) |
| 5 | Routing per ADR 0038: per-UP FRR, routing entities, the pool as the group's prefix, VRFs, Track Logical Port (no ZAPI, no BMP, no PoolRoute: superseded 2026-10-19) | 01, 20, 24, 25 | M1 | Closed (step 8, four issues; 01, 20, 24 ported); 25 ported (#399, ADR 0057) |
| 6 | Operational state: YANG state trees, Subscribe, Prometheus, CLI shows, config persistence in the cluster | show-path checklist, restart suites | M2 | Subscribe built; persistence in the cluster closed (Secrets, ADR 0050, vbng #334 and #338, tests/21-k3s-install); the rest per step 7 |
| 7 | CP-arbitrated placement across group members: a circuit in several groups with the session's group chosen at admission, the active member pinned or balanced, the operator's rebalance (ADR 0065; the load balancing section above). Resilience itself is not a package: per ADR 0021 the HA suites are exits of the packages that create their sessions (02, 16, 37 with WP2 and WP3; 14, 15, 17 with WP2, WP4 and WP5) | tests/43-load-balancing (new, on tests/03's topology); v0's 45 and 50 are WP11's | M2 | Done 2026-11-26 (research/load-balancing.md, ADR 0065 and its amendment, vbng #482): the UP side (#484), the CP side (#485) and the active member by policy with the rebalance (#486); tests/43-load-balancing, twenty cases on three user planes; 02, 37 and 16's half ported by WP2 to WP5; 14, 15, 17 with #176 |
| 8 | QoS/HQoS and CoA-driven reprogramming | 19, 23 full, 51, 52 | M2 | Decided 2026-11-17 (ADR 0060); #428, #429, #430 |
| 9 | CGNAT rewrite with IPFIX logging | 08-13, 34, 53, 54 | M2 | Done 2026-11-24 (research/cgnat.md, ADR 0062): #455, #456, #457 and #458 landed; 08 to 13, 34, 53 and 54 ported as tests/36 to 40, the IPFIX logging as tests/41, the standalone UP as tests/42 |
| 10 | L2TP LAC and LNS with LNS pool balancing (layer 4) | 30, 31 | M3 | The LAC with LNS selection done 2026-12-05 (research/l2tp.md, ADR 0069 to 0084, design/l2tp.md): vbng #554 to #560 landed; 31 ported as tests/45-l2tp-lac. The LNS done 2026-12-05 with vbng #561 (ADR 0087); 30 ported as tests/46-l2tp-lns. The RADIUS tunnel attributes done 2026-12-06 with vbng #562 (tests/47) and the switchover and takeover with vbng #564 (tests/48). A Router Solicitation and DHCPv6 inside an LNS session done 2026-12-06 with vbng #593 (ADR 0087 points 22 to 30), which v0 never served. Open: the extension AVPs (#563), several tunnel groups at one local address (#594), both after publication (ADR 0088) |
| 11 | VXLAN, EVPN, pseudowire headend, L2GW, the MPLS mirror and L3VPN | 25, 38-40, 42-50 | M3 | The MPLS mirror and L3VPN done (ADR 0057, 25 ported as tests/25-l3vpn). The rest decided 2026-12-07 (research/wp11-vxlan-evpn-l2gw.md, ADR 0091, vbng #631) and built in three issues in order: the VXLAN terminator (42 to 45), EVPN type-3 (47 to 50), the L2GW (38 to 40, 40-l2gw-vxlan, 46). The VXLAN terminator done 2026-12-07 (vbng #632, vbng #636, vbng-vpp #60, design/vxlan.md): 42 to 45 ported as tests/51-vxlan-access. Open: EVPN (#633), the L2GW (#634) |
| 12 | Standalone CGNAT, chart upgrade test, qualified hardware list | 41 equivalent | M3 | Standalone CGNAT done 2026-11-24 with #458 (the CGNAT launch profile, static mappings, the group's advertised prefixes, tests/42-cgnat-standalone); the charts and a one-node upgrade case landed with tests/21-k3s-install (vbng #338); the qualified hardware list open |

What is left for M1, in the order the queue works it: #176 (WP5's
last issue; #182's ICMP gate landed 2026-10-23), step 5 (relay and proxy),
step 6 (IPv6 across IPoE, PPPoE and RA), step 7 (operational state and
show), step 9 (CoA and Disconnect, restart survival), then the WP1
leftovers (the gNMI equivalents of 21, 27 and 28; WP4's MSS clamp
landed 2026-10-25) and the Helm chart that makes the greenfield
install real.

Dependencies: WP1 before every other CP package; WP2 and WP4 before
WP7; WP5 before WP7 (routing follows the active); WP3 before WP8 (CoA);
WP11 after WP5 (EVPN rides the routing stack; BMP arrives with it,
ADR 0038 point 8).

Plugin imports ride the package that first needs them: bng_punt,
bng_srg, bng_pppoe and bng_ipoe are in osvbng-vpp (the last two written
new to ADR 0034 and 0036, not ported); bng_qos in WP8, cgnat in WP9,
bng_l2tp in WP10, bng_tunnel and l2gw in WP11.

## What is not in scope for parity

- SR-MPLS and SRv6 transports: v0 never had them; the contract keeps a
  placeholder.
- MS-CHAP and EAP: not in v0; added only with a pulling customer.
- EVPN type-2 and type-5: same rule.
- v0's HTTP auth provider is carried as a provider (ADR 0054: to a
  contract of ours, not v0's JSONPath mappings); its SQLite local
  provider is carried as a local provider on the CP store, not on
  SQLite.
