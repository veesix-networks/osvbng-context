# Research note: routing placement and the step 8 shape (per-UP FRR, prefixes over the SCi)

Written before implementation, per ADR 0024. Phase 1 step 8, pulled
ahead of steps 5 and 6 (Brandon, 2026-10-19).

- Issue: #170
- Phase 1 step or work package: 8
- Feeds ADRs: the routing-placement ADR (ADR 0038, written from this
  note and the grill in the same session); closes the "routing
  placement" entry of CLAUDE.md's open decisions queue

## Question

Step 8 must put the subscriber prefixes on the core network from the
UP that forwards them, with the per-group active and backup policy
TR-459 4.4.10 attaches to every prefix, so that a switchover moves
downstream traffic by routing (R-135) instead of by the lab's static
route; it must give the UP the independent actions of 4.4.7 (withdraw
on logical port failure, Track Logical Port) and the status reports
the CP derives resilience state from (R-35, R-36); and it must do all
of that while the CP is unreachable (ADR 0003). Without it no pool
route is advertised and the BNG is not deployable: tests/03 and
tests/10 move a static route on a Linux core router by hand
(`Move Core Route` in tests/osvbng.robot), which is the gap in person.
The decision this note feeds is where routing runs (per-UP FRR as the
parity plan proposes, or centralized in the CP) and how routing
intent and routing state cross the SCi.

## Sources read

- TR-459 Issue 2 (`research/specs/tr-459.md`): 2.3 (Logical Port);
  4.4.7 (DBNG-UP independent actions); 4.4.8 (SGRP and logical port
  relationship); 4.4.9 (CP logical port resilience groups); 4.4.10
  (resilience information attributed to the SGRP) and 4.4.10.1
  (partial state); 4.4.11 (use of subscriber groups for assignment
  and management of IP prefixes); 4.5.47.3 (establishment with
  track-logical-port) and 4.5.47.4 (independent DBNG-UP switchover);
  6.7.5.4 (BBF Network Instance Report); 6.7.6 (BBF SGRP, the rules
  under Table 49), 6.7.6.1 (modify), 6.7.6.2 (delete); 6.7.7 (BBF UP
  Subscriber Prefix), 6.7.7.1 (modify), 6.7.7.2 (deletion); 6.9.2
  (Logical Port IE); 6.9.15 to 6.9.23 (SGRP identifier, state, flags,
  operational condition, IPv4 and IPv6 prefix, prefix tag, error
  code, error message); requirements R-17, R-19, R-33, R-35, R-36,
  R-117, R-118, R-119, R-129 to R-135, R-140.
- TR-459.2 Issue 2 (`research/specs/tr-459.2.md`): 3.2.1 and 3.3.3
  (NAT pool assignment per UP, route fragmentation), 4.4 (resilient
  session with private and public prefixes, Figure 11), R-16, R-25
  to R-30, R-39, and the section 6 note that prefix advertisement is
  provisioned on the UP over the Mi, PFCP for it being for further
  study.
- rfc7854, BGP Monitoring Protocol (`research/specs/rfc/rfc7854.txt`,
  fetched 2026-10-19): 3.1 (message kinds), 3.2 (connection
  establishment: the router is the active party by configuration,
  the station passive; retries with backoff), 3.3 (session
  lifecycle: Initiation, Peer Up per established peer, Adj-RIB-In
  dump with End-of-RIB per peer, then incremental Route Monitoring),
  4.1 (common header, unknown types MUST be ignored), 4.2 (per-peer
  header: peer type, the L flag for post-policy, peer distinguisher
  for RD and local instances), 4.5 (Termination, the station MUST be
  prepared for a close without one), 4.6 (Route Monitoring), 4.8
  (Stats Reports), 4.9 (Peer Down implicitly withdraws the peer's
  routes), 4.10 (Peer Up carries both OPENs), section 5 (route
  monitoring: pre-policy and post-policy streams distinguished by
  the L flag, withdraws carry the L flag of the stream).
- FRR, two sources. The user manual in the corpus
  (`research/specs/frr/zebra.md`: nexthop tracking, VRF, route
  filtering with `ip protocol ... route-map`, FIB push; `bgp.md`:
  networks and `bgp network import-check`, redistribution, defining
  and configuring peers including unnumbered and update-source,
  graceful restart, graceful shutdown, suppress-fib-pending, L3VPN
  VRFs and VRF route leaking, EVPN with the netns backend;
  `ospfv2.md`: `router ospf [vrf]`, `ip ospf area` versus `network`,
  `ip ospf passive`, redistribution). The FRR clone at
  `~/osvbng-dev/frr` commit 03a9bf2b9a (2026-02-05) for what the
  corpus lacks: `doc/user/bmp.rst` (the BMP module: `-M bmp`, `bmp
  targets`, `bmp connect`, `bmp listener`, `bmp monitor AFI SAFI
  <pre-policy|post-policy|loc-rib>`, `bmp stats`, SAFIs supported),
  `doc/user/frr-reload.rst` and `tools/frr-reload.py` (the delta
  algorithm, `ignore_delete_re_add_lines`, the `neighbor ... route-
  map` exception at line 1362, the absence of one for `network ...
  route-map`), `doc/user/grpc.rst` (the gRPC northbound, localhost
  only, `--enable-grpc` at build), `debian/rules` lines 36 to 40
  (`--disable-grpc` unless the `pkg.frr.grpc` build profile is set,
  so the packaged daemons have no gRPC module), `doc/user/setup.rst`
  (the daemons file, `watchfrr_options="--netns=..."`, pathspaces),
  `doc/user/watchfrr.rst`, `doc/user/static.rst` (`ip route NETWORK
  (Null0|blackhole|reject) [vrf VRFNAME]`, the high-distance
  blackhole idiom), `doc/user/routemap.rst` (`set local-preference`),
  `doc/user/bfd.rst` (`peer ... vrf NAME`), `doc/developer/zebra.rst`
  (ZAPI: a streaming protocol with a versioned header, version 6
  since FRR 6, each session keyed by protocol, instance and session
  id), `lib/zclient.h` (the ZEBRA_* command set), `lib/route_types.txt`
  (route type letters and owning daemons), `doc/developer/fpm.rst`
  (the FIB push module: zebra as a TCP client sending netlink-
  encoded routes to port 2620).
- VPP v26.06 linux-cp plugin, read on the osvbng-vpp builder's work
  volume (`vpp/src/plugins/linux-cp` at tag v26.06): `lcp.rst` (Linux
  is the network stack, VPP the forwarding ASIC; a TAP or TUN per
  mirrored interface, pairs created explicitly, host-to-phy packets
  take the phy's output features, ARP and punted IP cross-connected
  both ways, Linux owns the neighbor tables; disable the ARP, ND,
  IGMP and ping plugins), `FEATURE.yaml` (linux_cp and linux_nl, the
  latter "listens for netlink messages and keeps the IP configuration
  of paired interfaces in sync"), `lcp.api` (`lcp_itf_pair_add_del_v3`
  with `netns`, `lcp_default_ns_set`, `lcp_itf_pair_get_v2` dump),
  `lcp_interface.c` (the `linux-cp` startup section: `default netns`,
  `lcp-auto-subint`, `lcp-sync`, `del-static-on-link-down`,
  `del-dynamic-on-link-down`), `lcp_nl.c` (the `linux-nl` startup
  section: `nl-rx-buffer-size` default 128 MB, `nl-batch-size`,
  `nl-batch-delay-ms` default 50; four netlink dump sockets for link,
  address, neighbor and route with a sync-begin and sync-end per
  object kind; RTM_NEWROUTE, DELROUTE, NEWNEIGH, DELNEIGH, NEWADDR,
  DELADDR, NEWLINK, DELLINK dispatched in batches), `lcp_router.c`
  (`lcp_router_table_k2f`: kernel tables 254 and 255 map to VPP table
  0, every other table id maps to the VPP table of the same number,
  created on demand; routes in table 255 and routes with
  RTPROT_KERNEL are skipped; RTN_UNICAST, MULTICAST, BLACKHOLE,
  UNREACHABLE and PROHIBIT are the mirrored route types, blackhole
  becomes a drop path; a route whose protocol is at or below
  RTPROT_STATIC takes the static FIB source, a dynamic protocol the
  dynamic source, which is what `del-static-on-link-down` and
  `del-dynamic-on-link-down` act on), `CMakeLists.txt` (linux_cp and
  linux_nl are two plugins in one directory, `lcp_mpls_sync.c` for
  the MPLS mirror).
- osvbng v0 at commit bbcf9e0 (provenance checked with `git log
  --follow` on every file: all Brandon's, none of the four external
  contributions touch routing): `pkg/frr/reload.go` (one master
  template plus `templates/frr/*.tmpl`, `frr-reload.py --test` then
  `--reload` on a temp file, running config read by `vtysh -c "show
  running-config"`), `templates/frr.conf.tmpl` and `templates/frr/
  {bgp,vrf,static,ospf,routing_policy}.tmpl` (the rendered shapes:
  `router bgp ASN [vrf X]` with `no bgp default ipv4-unicast`, peer
  groups, neighbors with `update-source`, `password`, `bfd`, per-AF
  activation, `network P [route-map M]`, `redistribute connected|
  static [route-map]`, `rd vpn export`, `rt vpn import|export`,
  `label vpn export`, `import vpn`, `export vpn`, l2vpn evpn with
  `advertise-all-vni`; VRFs as `vrf X / exit-vrf`; static routes with
  `ip route D NH|DEV [vrf]`; prefix-lists, community lists, as-path
  lists and route-maps), `internal/routing/component.go` (686 lines:
  `AdvertiseBGPNetwork` and `WithdrawBGPNetwork` as imperative vtysh
  `configure terminal` writes of `ip route P Null0 [vrf]` and
  `network P`, the withdraw dropping only the `network` line; every
  state read by `vtysh -c "show ... json"`), `pkg/ha/manager.go`
  lines 505 to 570 (the transition order `driveSync`, `driveDataplane`,
  `driveRouting`; advertise on active, withdraw on standby),
  `pkg/configmgr/autoconfig.go` (`advertise-pools` adding a `network`
  per pool plus a blackhole static into the rendered config; CGNAT
  outside addresses advertised only when HA is off, with the comment
  that two active advertisers would ECMP upstream), `templates/
  dataplane.conf.tmpl` (linux_cp and linux_nl enabled, `linux-cp {
  default netns dataplane }`, arp, rd_cp and igmp plugins disabled),
  `docker/docker-entrypoint.sh` (FRR started by `frrinit.sh` inside
  the `dataplane` netns, `zserv.api` made group-accessible),
  `pkg/southbound/vpp/interfaces.go` (`createLCPPair` per uplink and
  loopback with `LcpItfPairAddDelV2`, host type TAP), `pkg/evpnmgr/
  watcher.go` (remote VTEPs learned from zebra's flood fdb entries
  on a kernel vxlan device over netlink), `internal/watchdog/
  targets/frr.go` (health is the watchfrr vty socket; restart left to
  watchfrr). Suites `tests/01-smoke` (OSPF adjacency and BGP session
  asserted on the FRR core router with `show ip ospf neighbor` and
  `show bgp summary`; BNG config: OSPF on the core link with MD5 and
  a passive loopback, iBGP from loop0 with VPNv4), `20-routing-policy`
  (prefix-set, community, large-community and as-path filtering,
  local-preference, prepend, community stripping, redistribute
  filter, policy objects rendered before BGP), `24-vrf-lite` (per-VRF
  BGP, pool absent from the wrong RIB on BNG and router), `25-l3vpn`
  (LDP, VPNv4, two-label stack), `53-cgnat-vrf` (outside addresses
  seen in the core's BGP table).
- osvbng: ADR 0003 (survivability while the CP is unreachable), ADR 0021
  (resilience on every feature, the PoolRoute line in its
  consequences), ADR 0022 (the UP-local mirror, dataplane epochs,
  impact classes), ADR 0028 (the Srg at v0.2: `SrgPrefix` with
  `vrf_id`, `advertise_when_backup`, `active_policy`, `backup_policy`;
  TRACK_LOGICAL_PORT carried in shape, behavior at step 8), ADR 0037
  (the activation announce); `design/v0-parity-plan.md` ("FRR and
  routing", "Routing architecture"), `design/phase1-ipoe-plan.md`
  step 8, `design/access-handover-and-srg.md` (SRG-19, SRG-20
  deferred to step 8), `design/up-contract.md` ("Deliberately absent:
  routes/FIB entities"), `research/transport-composition-and-srg.md`
  (v0 defects 3, 6, 7); the contract (`srg.proto`, `interfaces.proto`
  with `CoreUplink.kernel_mirror` refused at `internal/dataplane/vpp/
  entities.go:451`, `reports.proto` with `PortStatus` and
  `NetworkInstanceStatus`, `capability.proto`); the YANG
  (`osvbng-network-instances.yang`: instances and their loopback and
  uplink interfaces placed per UP; `osvbng-access.yang`: resilience
  groups with `active-member`, members with `logical-port`;
  `osvbng-ipam.yang`: pools with a `network-instance` leafref); the lab
  (`tests/03-srg-switchover/03-srg-switchover.clab.yml`: an alpine
  core router with proxy ARP and one static route; `tests/osvbng.robot`
  `Move Core Route`).

## Requirement ledger

Rows the step 2 note already carries are referenced, not repeated:
SRG-7 (the prefix list and its per-prefix fields), SRG-12 (delete
with prefixes still linked), SRG-14 (port status reported), SRG-19
(independent switchover under Track Logical Port), SRG-20 (prefix
assignment and pull-back). The design doc maps them to the step 8
tests together with the rows below.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RT-1 | The SCi MUST support programming the UP's prefixes through the SGRP; the prefix is created on the UP after the SGRP, optionally in the SGRP's create message | TR-459 R-17, 4.4.11 | done | TestPoolPrefixesProjectToEveryMember (the pool's prefix on the group's Srg on every member, vbng #179); the UP's realization at #174 |
| RT-2 | A UP that becomes aware its logical port is active MUST advertise the SGRP prefixes associated with that port according to the relevant policy | TR-459 4.4.7, 4.5.47.3 step 3 | done | TestTrackedGroupFollowsItsPortLink (the driver decides active from the link and the agent's group callback commits the active policy, vbng #193); observed: tests/03 "Under Track Logical Port The Members Swap On Their Ports Alone" (the core's best path on the member whose port came up, local preference 200) |
| RT-3 | The DBNG MUST advertise prefixes so that traffic is attracted to the currently active UP for the sessions | TR-459 R-135 | done | Observed on the FRR core lab (vbng #184): tests/03 "The Core Prefers The Active Member's Path" and "The Core Follows The Move To up2" (the core's best path and kernel route on the active member's loopback, moved within 0.1 s of a switchover in both directions, no downstream loss), tests/10 and tests/13-radius-switchover the same for PPPoE and a RADIUS pool, tests/12 "The Pool Is Advertised By The Active Member Only", tests/05 "Each Pool Is Advertised In Its Own Instance Only" |
| RT-4 | With the SGRP state Active or Backup set by the CP, the UP advertises with the active or the backup prefix tag according to the state assigned by the CP; under Track-Logical-Port, according to the operational condition it determined | TR-459 6.7.7 (the paragraphs after Table 50) | done | TestRenderGroupStates, TestGroupFlipIsInPlace, TestRoutingEntitiesCommitOncePerBatch (the stack follows the state the dataplane holds the group in, vbng #174; under Track-Logical-Port that state is the UP's own at #176) |
| RT-5 | When the Route Advertisement State flag is not set, the UP does not advertise the SGRP's prefixes while its state is backup; when set, it advertises them with the backup tag | TR-459 6.7.6 Table 49, 6.9.17 | done | TestRenderGroupStates (backup without the flag keeps the blackhole and no network line, with it the backup tag, vbng #174); observed at the core: tests/03 "The Core Prefers The Active Member's Path" (the backup's path at local preference 50 with the flag) and "Without Advertise-When-Backup The Backup's Path Is Absent", tests/12 "The Pool Is Advertised By The Active Member Only" (vbng #184) |
| RT-6 | A prefix with no active tag or no backup tag is advertised as the UP knows how, taking the Route Advertisement State into account for backup; under Not-ready the UP may choose not to advertise | TR-459 6.7.7 | done | TestRenderGroupStates (a prefix with no tag is a plain network line; a group whose state the dataplane has not reported advertises nothing, vbng #174) |
| RT-7 | An active UP whose SGRP is tagged with a logical port MUST, on that port's failure, notify the CP and then stop offloaded control messages and withdraw or update the prefixes it advertised | TR-459 4.4.7 | done | TestActiveMemberHoldsBackupWhileItsPortIsDown (the port callback before the group's flip, the echo gate closed, Down with the port named), TestPortStatusesReachTheCp (vbng #193); observed: tests/03 "Active Member Holds Its Group Backup When Its Port Fails And Needs No CP" (the report, bng_srg backup and the pool gone from the core with the CP changing nothing) and "The CP Promotes The Healthy Member When The Active Member Reports Its Port Down" (the member's flip and report timed before the CP's generation) |
| RT-8 | The SGRP state installed on the UP includes the actions for active and for backup irrespective of the current state, so the UP can act without the CP | TR-459 4.4.7, 4.4.10 | done | TestPoolPrefixesProjectToEveryMember (both policies and the flag on every member, vbng #179); the UP's flip without the CP: TestGroupFlipIsInPlace (#174), TestTrackedGroupFollowsItsPortLink (#193) |
| RT-9 | In an independent switchover the new active installs any remaining state and advertises or updates its prefixes to be preferred; the old active withdraws or updates to be less preferred; each reports its SGRP operational condition in a Node Report | TR-459 4.5.47.4 steps 3 to 6 | done | TestTrackedGroupFollowsItsPortLink, TestGroupAppliedWithItsPortDown (vbng #193); observed: tests/03 "Under Track Logical Port The Members Swap On Their Ports Alone" (both orders of the bridge ports, each member's report, the core's best path and the traffic on the new active, no generation and no promotion at the CP) |
| RT-10 | Under Track-Logical-Port each UP auto-determines active or backup from its logical port and adjusts advertisements to the rules it received for that state; the active also handles the offloaded keepalives, the backup aligns with Partial State Allowed | TR-459 6.7.6 rules under Table 49 | done | TestTrackedGroupFollowsItsPortLink (the echo gate follows the decided state), TestTrackingRequestsEveryMember, TestTrackingNeedsALinkSource (vbng #193); Partial State Allowed is refused by this UP (TestSrgRefusals); observed: tests/03 as RT-9 |
| RT-11 | A backup UP whose logical port state is negotiated with the access network (preferential forwarding bits of a resilient pseudowire) can become active independently | TR-459 4.4.7 | deferred | Needs a transport that signals port state (pseudowire status, phase 3); the link state of a port is the only signal step 8 tracks |
| RT-12 | The DBNG MUST take relevant access-network signaling into account when selecting the active UP, and where such signaling exists MUST be able to influence the selection | TR-459 R-133, R-134 | deferred | Same transport dependency as RT-11; a port's link state is the step 8 signal |
| RT-13 | The UP MUST generate a Network Instance status report as soon as the status changes, delayed only for throttling; the connectivity status says whether the instance reaches the rest of the network, derivable from BFD sessions to upstream routers or from BGP neighbor state | TR-459 R-36, R-118, 6.7.5.4 | done | TestTrackerConnectedWhileADynamicRouteIsPresent, TestInstanceStatuses, TestStatusCarriesRoutingConditions (connected while the instance's kernel table holds a dynamic-protocol route, reported on the edge, vbng #174); observed: tests/12 "The Members Learn The Core's Routes Into VPP" and tests/03 "Both Members Hold The Core's Routes" (the OSPF routes in each member's kernel RIB and VPP table), tests/02's VPP-kill cases (the routes back after a dataplane epoch with FRR untouched, ADR 0038 point 10) (vbng #184) |
| RT-14 | The UP MUST signal SGRP operational and error conditions, with the error codes for a prefix: resource exhaustion, configuration mismatch, network instance not found, active or backup tag not matching, SGRP id not found, prefix not found, prefix in use | TR-459 R-33, R-119, 6.9.22 | done | TestPrefixConditions, TestGroupErrorsReported, TestStatusCarriesRoutingConditions (CONDITION_ERROR with codes 0x8 to 0xB; 0xC to 0xE cannot arise because a prefix rides its group's entity and has no message of its own, vbng #174) |
| RT-15 | A prefix modify may change only the active and backup tags, overwriting them, and must carry the complete prefix list; a tag withdrawal and a network instance change are a delete followed by a create on every UP holding the SGRP | TR-459 6.7.7.1, 6.7.7.2 | done | TestPoolAdvertisementChangesAreHitless (a policy change hitless, the instance change disruptive), TestPoolPrefixesProjectToEveryMember (the whole list on every member), vbng #179 |
| RT-16 | A prefix deletion received before the sessions are terminated is accepted: the UP withdraws the advertisement at once while the CP terminates the subscribers one by one | TR-459 6.7.7.2 | done | TestGroupFlipIsInPlace (the group deleted, its network line and blackhole withdrawn on the same commit, vbng #174), TestPoolPrefixesProjectToEveryMember |
| RT-17 | Prefixes can be pulled back by the CP when no session on the UP uses them, so address usage is administered by the CP | TR-459 4.4.11 | deferred | SRG-20; assignment is by configuration at step 8 (a pool bound to a group); dynamic pull-back deferred by ADR 0065 point 8 (research/load-balancing.md LB-14; reopened by a pool that must serve several groups) |
| RT-18 | SGRPs are used in non-resilient contexts too: a one-member group assigns the prefixes of a lone UP, state Active, no virtual MAC needed, Track-Logical-Port not recommended | TR-459 4.4.11 | done | TestOneMemberGroupAdvertises (vbng #179); observed: tests/01 "The One-Member Group Advertises The Pool" and tests/13-routing-policy (a lone UP's pool at the core by iBGP and by eBGP, vbng #184) |
| RT-19 | The DBNG SHOULD support multiple logical ports in a SGRP for CP-driven switchover; Track-Logical-Port is not recommended with several | TR-459 R-140, 6.7.6 | done | TestRenderPlacesCircuitsAndGroupsPerUP (the member's logical ports on the Srg); TestTrackingRefusesSeveralPortsPerMember (the verifier under track-logical-port, vbng #193) |
| RT-20 | A public (NAT outside) prefix is assigned to the UP for advertisement under the same SGRP control, with the CP controlling advertisement by the prefix's resiliency status; public prefixes SHOULD be assigned per UP to optimize advertisement | TR-459.2 R-16, R-27, R-28 | deferred | M3 CGNAT; the SrgPrefix mechanism is the same, the route type (private or public) is the only addition |
| RT-21 | The BMP receiver MUST ignore unrecognized message types and unexpected stat types; it MUST be prepared for the session to end without a Termination and MUST close the TCP session on receiving one | rfc7854 4.1, 4.5, 4.8 | deferred | BMP deferred until a consumer needs peer detail (EVPN at M3, ADR 0038); step 8 reads the kernel RIB over netlink |
| RT-22 | The BMP receiver MUST treat a Peer Down as an implicit withdraw of every route of that peer, and must expect, after the session opens, an Initiation, a Peer Up per established peer and a RIB dump ending in End-of-RIB per peer before incremental updates | rfc7854 3.3, 4.9, section 5 | deferred | With RT-21 |
| RT-23 | Pre-policy and post-policy Route Monitoring are distinguished by the L flag; a withdraw carries the flag of its stream; the peer distinguisher with the peer type identifies the instance (RD or local) the peer belongs to | rfc7854 4.2, section 5 | deferred | With RT-21 |

## Options the spec leaves open, and the choice

TR-459 says what the UP must do with a prefix (advertise it per
policy, flip the policy with the group's state, withdraw on port
failure, report) and says nothing about which routing protocol, which
software or which host does it; TR-459.2 section 6 notes that prefix
advertisement is provisioned on the UP through the Mi. The choices
below were put to Brandon in the ADR 0038 grill (2026-10-19, four
rounds, fifteen questions, every recommendation taken except where a
line says otherwise); the decision stands in ADR 0038 and is stated
with each option here.

1. **Where routing runs.** Three real candidates: (a) a routing
   stack per UP, next to the dataplane, as v0 ran FRR and as the
   parity plan proposes; (b) routing centralized in the CP, the CP
   peering with the core and setting each prefix's next hop to the
   active UP; (c) a BGP speaker embedded in the UP agent in Go (the
   GoBGP library, Apache-2.0). Against (b): R-135 and 4.4.7 make the
   UP the party that advertises and withdraws, 4.5.47.4 has both UPs
   update their advertisements with no CP involvement, and ADR 0003
   requires the UP to keep serving while the CP is unreachable; a
   CP-originated route dies with the CP's BGP session and takes every
   subscriber with it. Against (c): v0 parity needs OSPF (suite 01,
   25), IS-IS, LDP and BFD on the UP, which GoBGP does not carry, and
   the operator's core expects a conventional router at the UP.
   Decision: (a), FRR per UP. The per-UP stack is a consequence of
   the spec, not a preference.
2. **How FRR is packaged with the UP.** FRR's daemons must share a
   network namespace with the linux-cp mirror interfaces (lcp.rst:
   Linux is the network stack for those interfaces), and the agent
   must reach the daemons' unix sockets (`zserv.api`, the vty
   sockets) and run `frr-reload.py` with `vtysh` beside it (the
   script shells out to vtysh for the running config and for every
   command it applies). Candidates: (a) FRR's packages in the UP
   agent's image, the daemons started by the image's entrypoint
   under watchfrr in the dataplane namespace, outliving the agent
   exactly as VPP does under ADR 0022; (b) FRR as a separate sidecar
   container (the official image) sharing the pod's namespace and a
   `/var/run/frr` volume, with the agent image carrying a matching
   vtysh and frr-reload anyway; (c) no vtysh: the agent speaks the
   vty protocol itself and computes its own deltas, which is a
   rewrite of frr-reload's 2500 lines of special cases. The gRPC
   northbound would make (b) clean, but FRR's packages are built
   `--disable-grpc` unless the `pkg.frr.grpc` profile is set
   (`debian/rules` 36 to 40) and the module is localhost-only and
   experimental (`grpc.rst`). Decision: (a). FRR lives in the UP
   image as a peer process of the agent, supervised by watchfrr,
   never by the agent; "sidecar" in the parity plan meant colocated
   in the UP pod, and the chart decides containers at M4 without
   changing the agent's interface to FRR (local sockets and a local
   frr-reload).
3. **What crosses the SCi.** Candidates: (a) typed routing entities
   (contract messages the UP's routing driver renders), capability
   gated per protocol; (b) rendered FRR configuration text from the
   CP; (c) a YANG-shaped JSON blob. Only (a) keeps the CP ignorant
   of FRR (a non-VPP, non-FRR UP implements the same entities, rule
   9 question 3) and lets the CP refuse what a UP cannot do (a UP
   advertises the protocols it runs in Capabilities; a UP without a
   routing stack advertises none). Decision: (a): a `routing`
   group of entities (RoutingInstance per VRF with router id and
   ASN; BgpNeighbor and BgpPeerGroup; RoutePolicy with prefix sets,
   community sets, as-path sets and route maps as v0's templates
   render them; StaticRoute; an IGP entity per protocol as v0 renders
   OSPF, OSPFv3, IS-IS and LDP) rendered by a routing driver on the
   UP. The prefix advertisement itself is not a new entity: see 4.
4. **Who owns the prefix.** The parity plan proposed a `PoolRoute`
   entity derived from IPAM pools and SRG state. TR-459 has no such
   thing: a prefix is carried by the SGRP (6.7.7, SGRP ID mandatory;
   4.4.11 uses an SGRP even without resilience), and ADR 0028 already
   put `SrgPrefix` with `vrf_id`, `advertise_when_backup`,
   `active_policy` and `backup_policy` on the Srg. A second entity
   for the same prefix would be two owners of one advertisement (rule
   1). Candidates for how a pool becomes an SrgPrefix: (a) the pool
   is bound to a resilience group in configuration and the CP
   projects the pool's prefix as an SrgPrefix of that group to every
   member, a one-member group being the non-resilient case (4.4.11,
   RT-18); (b) the CP derives, per group, the prefixes its sessions
   use, which fragments to host routes and contradicts TR-459.2
   3.3.3 (assign contiguous subnets to avoid fragmentation); (c) a
   PoolRoute entity beside SrgPrefix. Decision: (a); SRG-20's dynamic
   pull-back stays with the load-balancing ADR. Framed
   routes (`framed_routes` on the session entity, 6.7.7's "list of
   framed routes") are installed in the UP FIB at step 8 and reach
   the core only when an advertised SrgPrefix covers them; an
   uncovered framed route is refused at the install with the reason
   named, since advertising at session rate through frr-reload is
   not a path this note can recommend (see 7) and inventing a
   fallback is rule 8a.
5. **Events into the agent.** First, why the agent needs routing
   state at all (Brandon's question in the grill): forwarding needs
   none. FRR programs the kernel, linux-cp mirrors it into VPP, and
   the BGP sessions ride the mirror taps, so a dead dataplane drops
   its own sessions and the core converges without the agent. The
   agent needs routing state only for the Network Instance status
   report (RT-13), the prefix error conditions in SrgStatus (RT-14),
   operational state served over gNMI, and EVPN VTEP learning at M3.
   The parity plan proposed a ZAPI client and BMP. Read against the
   sources: ZAPI is FRR's internal daemon-to-zebra protocol with a
   header that changed at every major version (zebra.rst version
   history: v4 at FRR 2, v5 at 4, v6 at 6) and no stability promise;
   what it would give (interface up and down, redistributed routes,
   BFD state) the agent has elsewhere: the logical port's link state
   is the dataplane's own event (rule 5: the driver already resolves
   it), and the kernel RIB that zebra programs is visible over
   netlink, which linux-cp consumes and the agent can subscribe to
   with the same library. BMP (rfc7854) is the standard every stack
   speaks (FRR's bgpd module for IPv4 and IPv6 unicast, multicast,
   EVPN and VPN, `bmp.rst`; BIRD, GoBGP, the vendors), with Peer Up
   and Peer Down (4.9, 4.10), the RIB dump and incremental monitoring
   (section 5), and EVPN route monitoring that would retire v0's
   netlink fdb watcher at M3; vtysh JSON is the FRR-specific feed.
   Candidates: (a) netlink only at step 8: connectivity of an
   instance is "its kernel table holds a route learned from a dynamic
   protocol" (RTPROT_BGP or OSPF, read from the netlink socket the
   driver needs anyway), which any stack that installs into the
   kernel satisfies; peer-level detail is an on-demand show behind
   the routing driver interface (vtysh JSON for the FRR driver,
   replaced with the driver), never polled, never a control input;
   no BMP decoder until a consumer needs one; (b) netlink plus BMP
   now; (c) a ZAPI client; (d) vtysh JSON polling at an interval,
   v0's way, which is what made v0's state ten seconds stale.
   Decision: (a). BMP stays the standard choice when EVPN at M3 needs
   peer detail, and swapping FRR then swaps one driver, not a
   protocol.
6. **Which protocol advertises the subscriber prefixes.** TR-459's
   example policy is BGP local preference (4.4.10); v0 advertised
   pools by BGP `network` statements only and ran OSPF for
   infrastructure (links, loopbacks, suite 01). Candidates: (a) BGP
   only: each SrgPrefix is a `network P route-map <policy>` in the
   BGP instance of its VRF plus a blackhole static for the prefix
   (FRR's `bgp network import-check` is on in both profiles since
   7.4, `bgp.md` Networks, so the prefix must exist in the RIB; the
   blackhole also drops traffic to unassigned addresses instead of
   looping it to the default route); the IGP carries the loopbacks
   and links and may redistribute connected; (b) a tagged blackhole
   static per prefix redistributed into every protocol with a route
   map matching the tag, which makes OSPF carry subscriber prefixes
   as type-5 externals and spreads policy over three daemons.
   Decision: (a). A UP whose routing instance has no BGP cannot hold
   a prefix with a policy; the verifier says so.
7. **How the active and backup flip is applied.** frr-reload computes
   deltas as deletes then adds; it has an exception so that a changed
   `neighbor X route-map M in|out` is not applied as `no route-map`
   then `route-map` (frr-reload.py lines 1362 to 1380, "bad mojo as
   we will send/receive data we don't want") but no exception for
   `network P route-map M`, so a policy change on a network statement
   through frr-reload is `no network P` then `network P route-map N`:
   a withdraw and a re-announce on the wire at exactly the moment the
   core must not lose the route. bgpd itself replaces the route map
   of an existing `network` in place when the line is entered again
   without `no`. v0's defect (transport note defect 6) was not that
   it wrote vtysh commands but that the writes were outside the
   rendered configuration, which a later reload would undo, and that
   the withdraw left the Null0 static behind. Candidates: (a) the
   routing driver renders the whole configuration from the entity
   set and applies it with `frr-reload.py --reload`, coalesced per
   reconcile, except for a group state flip, which it applies as the
   in-place `network P route-map N` lines over vtysh and writes into
   the rendered file in the same step, so that `frr-reload.py --test`
   afterwards shows an empty delta (a lab assertion); (b) everything
   through frr-reload and accept the flap; (c) the tagged static
   route of option 6b, which frr-reload also deletes and re-adds.
   Decision: (a), with the rendered file as the only source of truth
   and the in-place write proven equivalent by the empty-delta
   assertion; patching frr-reload with a `network` exception (a local
   fork of 2500 lines to carry across releases) was rejected.
8. **VRF backend.** FRR maps a Linux VRF device to a zebra VRF by
   default and a network namespace per VRF with `-n` (`zebra.md`
   VRF). linux-cp mirrors a kernel route into the VPP table of the
   same table id (`lcp_router_table_k2f`), so a Linux VRF device with
   table N programs VPP table N. v0 used VRF-lite with one netns and
   a table id shared between CP and UP; osvbng's `Vrf` keeps the number
   UP-local (`interfaces.proto`). Candidates: (a) VRF-lite in the one
   dataplane netns: the driver creates a VRF device per Vrf entity
   with the UP-local table id it chose for VPP and enslaves the
   mirrors of that VRF's CoreInterfaces; (b) a netns per VRF, which
   FRR needs only to separate L2 (EVPN bridges, `bgp.md` "Support
   with VRF network namespace backend") and which multiplies the
   daemons' sockets and the agent's namespace juggling.
   Decision: (a). The table id never leaves the UP (rule 5): the CP
   names a VRF by id, the UP numbers it.
9. **Track Logical Port and the active's independent withdraw.**
   TRACK_LOGICAL_PORT (SRG-19) is the only UP-decided mode; the
   signal the spec has in mind is negotiated with the access network
   (4.4.7, 4.5.47.3: "the two DBNG-UPs are assumed linked by an
   active-backup connection on the access side") and the only signal
   a port has at step 8 is its link state. Candidates: (a) implement
   TRACK_LOGICAL_PORT as "active while the tracked port's link is
   up, backup otherwise", decided in the driver where the port event
   lands (bng_srg's state is flipped by the driver, SrgStatus
   reported with Up-active or Up-backup, 6.9.18), documented as
   requiring an access network that brings up one member's port at a
   time, and lab-tested with the bridge ports' admin state as that
   access network; (b) refuse TRACK_LOGICAL_PORT until a signaling
   transport exists. For ACTIVE with logical ports tagged, 4.4.7's
   second paragraph (RT-7): the active member on its port's failure
   reports (PortStatus and SrgStatus) and withdraws its prefixes and
   stops offloaded echoes without waiting; whether the CP then
   promotes the backup on its own is a CP policy the group's
   configuration states, never a hardcoded reaction (rule 8a).
   Decision: (a) for tracking, and automatic promotion as a per-group
   leaf that defaults to on, since a group whose active member
   reports its access port down and whose backup is healthy has one
   sensible answer and the operator can turn it off.
10. **Network instance status (R-36).** 6.7.5.4 offers BFD to
    upstream routers or BGP neighbor state as the connectivity
    signal, as examples. Candidates: (a) connected while the
    instance's kernel table holds at least one route from a dynamic
    protocol (netlink, option 5), isolated otherwise, reported in
    NetworkInstanceStatus on change; the CP records it at step 8 and
    takes no automatic action, which is a later policy on the same
    report; (b) BGP peer state from BMP; (c) BFD-derived, which needs
    BFD peers configured and a ZAPI or vtysh feed. Decision: (a),
    with option 5.
11. **Configuration model.** Candidates: (a) routing under the
    network-instances module in the openconfig-network-instance shape
    (`protocols/protocol[identifier][name]` with BGP, OSPF, STATIC
    containers), each neighbor and IGP interface placed on a UP the
    way interfaces already are (`user-plane` leaf), with a separate
    `osvbng-routing-policy` module in the openconfig-routing-policy
    shape (defined-sets, policy-definitions) shared by every UP; (b)
    a routing tree per user plane. (a) keeps the instance the unit a
    network operator configures and matches the module the
    interfaces already live in. Decision: (a); the IPAM pool gains a
    `resilience-group` leaf (option 4) and the resilience group the
    automatic promotion leaf (option 9).
12. **The lab.** The core router becomes FRR (the pinned
    `frrouting/frr` image v0 used for its core), with iBGP to both
    members' loopbacks and OSPF on the links, so that the core's BGP
    table prefers the active member's route and downstream traffic
    converges by routing; `Move Core Route` is deleted from tests/03
    and tests/10 and both assert the core's best path and the
    downstream flow after a switchover. v0 suites 01 (OSPF and BGP
    up, pool advertised by the active), 20 (routing policy) and 24
    (per-VRF BGP, pool absent from the wrong RIB) are ported as step
    8 exits; 25 (LDP and VPNv4 need the MPLS mirror and
    `mpls_enabled`, refused today) and 53 (CGNAT, M3) are deferred
    with that reason. Decision: as proposed; porting 25 now and
    keeping the stand-in were rejected.
13. **FRR defaults the driver renders.** Each is policy (rule 8a), so
    each was asked. Graceful restart: with `bgp graceful-restart` the
    core keeps a dead member's routes for the restart time (default
    120 s, `bgp.md`) after the session drops, so a VPP crash on the
    active member holds the core on a dead path for two minutes
    unless BFD tears the session down first; without it a bgpd
    restart under watchfrr withdraws the prefixes for the seconds the
    daemon is away and the core falls to the backup's advertisement
    (when it advertises) or to nothing. Decision: graceful restart
    off by default (fail toward the backup, never toward a dead
    dataplane) with an instance leaf to enable it; BFD per neighbor
    off by default with a neighbor leaf, the design doc recommending
    it; `no bgp default ipv4-unicast` with explicit per-family
    activation (v0); `bgp network import-check` left at FRR's default
    and satisfied by the blackhole static. Each is a rendered line
    the design doc owns; none is a behavior the operator cannot see
    in the entity.
14. **Routing after a dataplane epoch** (Brandon's question in the
    grill: v0 restarted FRR after a VPP restart to replay netlink).
    Read against linux-cp: the netlink socket opens when the first
    pair is created and a full dump of links, addresses, neighbors
    and routes runs then (`lcp_nl.c` `lcp_nl_pair_add_cb`,
    NL_STATUS_SYNC), so routes still in the kernel re-mirror by
    themselves; routes whose next hop was a tap that died are removed
    by the kernel with the device and zebra re-installs them when a
    tap of the same name returns, zebra's ordinary interface handling.
    Candidates: (a) on an epoch the driver recreates the pairs with
    `lcp-sync` on (VPP pushes interface state and addresses back to
    Linux) and the agent touches FRR not at all; tests/02-recovery's
    VPP-kill case gains the assertion that the UP's FIB holds the
    core routes and the core holds the prefix again with no FRR
    restart; if the lab disproves zebra's re-install, the bounded
    fallback is the epoch handler restarting zebra under watchfrr,
    recorded as an FRR defect to chase and never the default; (b)
    restart FRR on every epoch (v0's watchdog), which drops every BGP
    session and IGP adjacency of the UP on every VPP restart; (c)
    taps that outlive VPP, which needs VPP to adopt an existing tap
    (a osvbng-vpp change first). Decision: (a).
15. **The step 8 issues.** Four, in order, one session each: the
    contract and the YANG (routing entities, Capabilities protocols,
    the pool-to-group and automatic promotion leaves, the routing-
    policy module, verifiers, the sci-render reconciler projecting
    SrgPrefix, impact classes); the UP (FRR in the image under
    watchfrr, kernel_mirror and VRF devices in the driver, the routing
    driver with its renderer, frr-reload, the in-place flip, netlink
    connectivity and on-demand show, the epoch handling); the lab
    (FRR core, the stand-in deleted, 03, 10 and 02 extended, 12-
    routing and 13-routing-policy from v0's 01 and 20, 24's cases
    into 05); tracking and independent action (TRACK_LOGICAL_PORT in
    bng_srg and the driver, the active's withdraw on port failure, CP
    automatic promotion, the 4.5.47.4 cases). Decision: as proposed;
    two issues and one issue were rejected.

## v0 behavior and audited defects

v0 at bbcf9e0 ran FRR in the BNG container, in the `dataplane` netns
beside VPP's linux-cp taps (`docker-entrypoint.sh`), rendered one
`frr.conf` from Go templates on every commit that touched routing and
applied it with `frr-reload.py --test` then `--reload` (`pkg/frr/
reload.go`); pools were advertised by autoconfig adding a `network`
and a blackhole static per pool into the rendered config; HA's SRG
networks were advertised and withdrawn by imperative vtysh writes in
`internal/routing/component.go`, called from `pkg/ha/manager.go`
after the dataplane was driven; every piece of routing state was
read by `vtysh -c "show ... json"` on demand or on a ten-second poll;
EVPN remote VTEPs were learned from zebra's kernel fdb entries over
netlink.

Defects the rewrite must not reproduce (the transport note's defects
3, 6 and 7 plus what this reading found):

1. Routing on switchover was imperative vtysh outside the rendered
   configuration: a later `frr-reload` removed the SRG `network`
   lines, and `WithdrawBGPNetwork` dropped the `network` line but
   left the `Null0` static behind (`component.go` 52 to 100). osvbng:
   the rendered file is the only source of truth; the one in-place
   write for a state flip is also written into the file and the lab
   asserts an empty reload delta (option 7).
2. The SRG carried bare networks with no per-prefix policy, no
   advertise-when-backup, no network instance per prefix beyond a
   VRF string (`config.SRGNetwork`); the backup never advertised.
   osvbng: SrgPrefix per 4.4.10 (ADR 0028).
3. Link tracking lowered a priority and relied on the peer
   preempting (transport note defect 7); there was no independent
   withdraw on port failure and no port status report. osvbng: RT-7,
   RT-10, SRG-14.
4. All routing state was polled through vtysh JSON at ten seconds
   (`monitoring.collect_interval`), so a peer down was known late
   and `show` commands shelled out to vtysh under load. osvbng: BMP and
   netlink events, vtysh only for on-demand show paths (option 5).
5. Outside CGNAT addresses were advertised only when HA was off,
   with a comment that two advertisers would ECMP upstream
   (`autoconfig.go` 136 to 150): the policy lever TR-459 gives
   (backup tag, advertise-when-backup) did not exist. osvbng: the same
   SrgPrefix path at M3 (RT-20).
6. The VRF table id was a number shared between the config and VPP
   (`GetVRFs` in `component.go` reading VPP's tables), a node-local
   handle in the configuration (rule 5). osvbng: the UP numbers its
   tables and keeps the mapping private (option 8).
7. FRR health was the watchfrr vty socket and nothing else
   (`targets/frr.go`); a daemon restart was invisible to the CP and
   there was no graceful-restart configuration, so a bgpd restart
   withdrew the pools at the core. osvbng: `bgp graceful-restart`
   rendered by default (option 13), BMP session loss reported.
8. Pools were advertised per subscriber group through
   `bgp.advertise-pools` by autoconfig mutating the running config
   (`processBGPForGroup`), with no relation to the SRG that owned the
   subscribers: a pool used by an SRG was advertised by the base
   config from both nodes. osvbng: the pool is bound to a group and
   projected as that group's SrgPrefix (option 4).

What v0 got right and osvbng keeps: FRR per node next to the dataplane,
the full rendered configuration applied by frr-reload, the template
shapes for BGP, VRF, static, OSPF and routing policy as the starting
point for the driver's renderer, the blackhole static per advertised
pool, linux-cp as the mirror with the ARP, ND and IGMP plugins
disabled, the core router FRR in the lab with OSPF and iBGP.

## Oracles and real equipment

- FRR 10 (the `frr-stable` apt line v0 installed; the lab core's
  `frr.conf` says `frr version 10`): the daemons file, watchfrr, the
  `bmp` module loaded with `-M bmp` (`bmp.rst` Starting BMP), BMP
  monitoring for ipv4 and ipv6 unicast, multicast, evpn and vpn
  SAFIs, `bgp network import-check` on, `ip ospf area` and `network`
  commands not mixable (`ospfv2.md`: with `ip ospf` present,
  `network` commands fail), so the renderer uses interface-mode OSPF
  only. The pin for the lab image is recorded in
  `tests/build-images.sh` when the step 8 PR adds it.
- VPP v26.06 linux-cp (`lcp.rst`, `lcp_router.c`): pairs are created
  explicitly (never guessed), a sub-interface needs an LCP on its
  parent and exact-match set, kernel table 254 and 255 are VPP table
  0 and every other table id is the VPP table of the same number,
  RTPROT_KERNEL routes and table 255 are skipped, blackhole and
  unreachable statics become drop and ICMP paths, the netlink
  receive buffer defaults to 128 MB and dispatch is batched (50 ms
  delay, batch size), the `lcp-sync` knob mirrors VPP interface
  state changes back to Linux, `del-static-on-link-down` and
  `del-dynamic-on-link-down` act on the two FIB sources. The MPLS
  mirror (`lcp_mpls_sync.c`) exists for the deferred suite 25.
- frr-reload at FRR 10: `--test` prints the delta, `--reload` applies
  it; deletes before adds except the listed exceptions; a changed
  `network P route-map` line is delete then add (read at
  `tools/frr-reload.py` 1220 to 1420 and 2016 to 2019).
- rfc7854 as bgpd speaks it: version 3 only, no extensions; stats
  codes 0, 2, 3, 4, 5, 7, 8, 11 and an experimental 65531; route
  mirroring without OPENs; add-path peers behave unpredictably
  (`bmp.rst` Implementation characteristics). The agent monitors
  post-policy or loc-rib; it needs peer state and the presence of
  routes, not pre-policy detail.
- bngblaster 0.9.30 is the subscriber oracle only; the core side of
  the lab is FRR. bngblaster can emulate BGP and IS-IS peers on its
  network interface (its docs/configuration/bgp and isis pages) if a
  suite ever needs a second core speaker; none at step 8 does.
- BMP is not an oracle at step 8 (option 5); the rfc7854 reading above
  stands for the day EVPN needs peer detail.
- Real equipment: none at hand. The core router a customer brings is
  any BGP speaker; the UP's advertisement uses standard attributes
  (local preference inside an AS, communities or MED across one, set
  by the operator's RoutePolicy), nothing vendor specific.

## No-lock-in and resilience answers

Rule 9, the five questions:

1. A second access protocol touches nothing here: a prefix belongs to
   a group, a group to its members, and PPPoE's pools are IPAM pools
   bound to groups the same way; framed routes ride the session
   entity for every frontend.
2. A second transport changes nothing in the entities: a pseudowire
   headend or VXLAN terminator is a CoreInterface's parent or a
   circuit's parent, and the routing instance it belongs to is the
   same RoutingInstance; the signaling transports add (RT-11, RT-12)
   is a new logical-port state source in the driver, not a routing
   change.
3. A non-VPP UP implements the routing entities with whatever stack
   it has, or advertises no routing protocols and the CP places no
   neighbors and no prefix policy on it; linux-cp, VRF devices,
   table ids and FRR are the VPP driver's business behind the driver
   boundary. A non-FRR UP that still runs VPP swaps the routing
   driver, not the dataplane driver.
4. No policy is hardcoded: the advertisement policy is the operator's
   RoutePolicy named per prefix per state, advertise-when-backup is
   the group's flag, automatic promotion on port failure is a group
   leaf, FRR's rendered defaults are listed (option 13) and owned by
   the design doc.
5. The group Backup here and Active elsewhere is exactly the case the
   entity carries both policies for (RT-8): each member renders its
   own state's policy, a switchover in either direction is one in-
   place line per prefix per member, and the independent switchover
   (4.5.47.4) needs no CP.

Rule 10, the resilience contract:

- Projected to backup members: the whole routing entity set of the
  UP (it is per UP, not per group) and every SrgPrefix of every group
  the member holds, with both policies. A backup member advertises
  with its backup policy when the flag says so, nothing otherwise.
- On SGRP state change: the member re-renders the prefixes of that
  group under the new state's policy and applies the flip in place;
  under TRACK_LOGICAL_PORT the member decides the state itself from
  the port and reports it; an active member whose tagged port fails
  withdraws and reports before any CP instruction.
- What survives CP failover: everything. FRR runs on the UP with its
  rendered configuration on disk under watchfrr; the agent's mirror
  (ADR 0022) holds the entities and the group states it last applied,
  so an agent restart, a VPP restart (linux-cp re-reads the kernel
  tables at attach, `lcp_nl.c` sync) or a CP outage changes no
  advertisement. The CP's journal holds the group states and the
  pool bindings; on recovery it reconciles and a drifted member is
  found by the audit digest. Nothing routing-related lives in CP
  process memory.

## Exit

- Unit: the routing driver's renderer (golden FRR configuration per
  entity set, the flip rendered in place), the netlink RIB reader
  and the connectivity derivation, the CP's verifier for pool-to-
  group binding and for a prefix on an instance without BGP, the
  capability gate, the impact classes of the routing entities.
- Lab: tests/03 and tests/10 with the FRR core router, the stand-in
  deleted, the downstream flow converged by routing within the
  switchover budget in both directions, the reload delta empty after
  every flip; a 4.5.47.4 case with the active member's access link
  down (withdraw and report before promotion) and a
  TRACK_LOGICAL_PORT case driven by the bridge ports' admin state;
  tests/02-recovery's VPP-kill case asserting the core routes back in
  the UP's FIB and the prefix back at the core with no FRR restart
  (option 14); tests/12-routing (v0 01's OSPF adjacency and BGP session with the
  pool advertised by the active member only, the CP killed and the
  advertisement unchanged, bgpd killed and the core keeping the route
  through graceful restart), tests/13 (v0 20 routing policy), and v0
  24's per-VRF BGP cases added to tests/05-vrf-isolation.
