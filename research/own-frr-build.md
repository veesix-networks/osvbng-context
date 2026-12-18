# Research note: building FRR ourselves (routing stack)

Written before implementation, per ADR 0024.

- Issue: none yet; osvbng #585 (a session's own routes advertised from
  the user plane that holds it) is the first feature that needs it
- Phase 1 step or work package: routing, after M2
- Feeds ADRs: 0117 and 0118

Outcome of the grilling (2026-12-17): the build is decided as proposed
but starts with no patch, only `--enable-realms` (ADR 0117). Option
2(a) below, a ZAPI client with a new route type, was not taken: the
agent writes subscriber routes into the VRF's kernel table and the
operator redistributes kernel routes, with the realm as the tag (ADR
0118). Tracking (option 5) is later work with its own note. The rest
of this note stands as the reading it records.

## Question

Every user plane runs FRR beside VPP (ADR 0038). Today that FRR is the
FRR project's own Debian package at an exact version
(`deploy/deb/frr-version`, `docker/Dockerfile.up`), configured by a
rendered file and `frr-reload`, and read through the kernel's routing
table. That has reached its limits in four places:

1. A subscriber's own routes (its address outside every pool, its
   Framed-Route and Framed-IPv6-Route) cannot reach FRR as a class of
   their own. FRR has no such class, and every way of faking one from
   outside (blackhole routes in the kernel, static routes written over
   vtysh) either loses the route's tag and distance or puts per-session
   state outside the rendered configuration (osvbng #585, below).
2. A subscriber group (SRG) can only track ports. Nothing makes a user
   plane whose BGP, OSPF or IS-IS adjacencies or BFD sessions are down
   give up being active, in v0 or here.
3. IS-IS is rendered into FRR but cannot form an adjacency through VPP
   (below, "IS-IS through linux-cp").
4. Later work needs protocol features FRR does not have, EVPN-VPWS
   (rfc8214) first.

The question is whether osvbng should build FRR itself, the way it
builds VPP (a pinned release, a patch queue applied with `git apply`,
debs from a builder container, ADR 0012), and if so, what goes into
the patch queue first, what stays stock, and what is sent upstream.
Without it, #585 has no design that keeps ADR 0038's rule that the
rendered configuration is the only source of truth, and resilience
cannot see the core.

## Sources read

All FRR reads are at tag `frr-10.7.1`, the version every image and
package ships; all VPP reads are at `v26.06` with osvbng-vpp's patch
queue applied.

- FRR `debian/rules`: the configure flags of the package we ship.
- FRR `lib/route_types.txt`: the route types every daemon is generated
  from.
- FRR `lib/zclient.h`: `struct zapi_route`, `ZSERV_VERSION`, the
  route flags.
- FRR `zebra/rt.h` (`RSYSTEM_ROUTE`) and `zebra/zebra_rib.c`
  (`rib_process_update_fib`, `rib_install_kernel`): which routes zebra
  installs into the kernel.
- FRR `zebra/rt_netlink.c` lines 900 to 930: the kernel realm read as
  a route tag only under `SUPPORT_REALMS`; `configure.ac` lines 847
  and 1373 (`--enable-realms`).
- FRR `grpc/frr-northbound.proto`: the RPCs of the gRPC northbound.
- FRR northbound coverage: the `*_nb*.c` files of `bgpd`, `ospfd`,
  `ospf6d`, `isisd`, `bfdd`, `staticd`, `zebra`.
- FRR `yang/frr-isisd.yang`, `frr-bgp.yang`, `frr-ospfd.yang`,
  `frr-bfdd.yang`: which publish notifications.
- FRR `lib/northbound.c` (`nb_notification_send`), `lib/mgmt_be_client.c`
  and the daemons that call `mgmt_be_client_create`: where a
  notification can go.
- FRR `debian/frr.install` (`bgpd_bmp.so`), `ospfd/ospf_api.h`
  (`MSG_NSM_CHANGE`, `MSG_ISM_CHANGE`), `lib/bfd.h` (`bfd_sess_new`,
  `zclient_bfd_command`): the state feeds that exist.
- VPP `src/plugins/linux-cp/lcp.c` (`lcp_osi_proto_enable`) and
  `lcp.api` (`lcp_osi_proto_enable`, `lcp_osi_proto_get`).
- osvbng `internal/dataplane/vpp/launch.go` (the plugin list),
  `internal/routing/frr/render.go` (`renderIsis`), and the generated
  `internal/dataplane/vpp/binapi/lcp`.
- rfc2865 section 5.22, rfc3162 section 2.5, rfc4364, rfc7854
  sections 4.9 and 4.10, rfc8214 (scope only), TR-459 sections 4.4.7
  and 4.4.10 and R-135.
- ADR 0012, ADR 0038, `research/routing.md`,
  `research/switchover-readiness.md` (tracking is interfaces only,
  point 3).

Not read, and to read before the design doc: whether a maintained Go
implementation of ZAPI version 6 exists (GoBGP's zebra client is the
candidate). Nothing below depends on it.

## What the sources settle

### The build

FRR's own packaging already builds the debs we ship; building them
ourselves is the same `debian/rules` with our patches applied first.
Two options matter and neither needs code:

- gRPC northbound: a build profile of FRR's packaging (`pkg.frr.grpc`
  sets `--enable-grpc`), off in the published package.
- Kernel realms read as route tags: `--enable-realms`, offered by
  `configure.ac` but by no profile of the packaging.

### Subscriber routes

- A route type is one line of `lib/route_types.txt`; the `redistribute
  <type>` command of every daemon and the type's name in `show ip
  route` are generated from it. A `subscriber` type is therefore a
  small patch, and `redistribute subscriber route-map M` in bgpd, the
  shape IOS-XR and Junos give operators, follows from it.
- A ZAPI route (`struct zapi_route`) carries `distance`, `metric`,
  `tag` and `vrf_id`. A client that hands zebra a subscriber route can
  hand it the RADIUS tag and distance as they are; the operator's
  route-map matches `match tag`, as it would on another vendor's BNG.
  ZAPI is version 6 at this release and changes between major
  releases (`research/routing.md`); with FRR pinned and built by us,
  the version moves only when we move it.
- zebra installs every selected route into the kernel unless its type
  is a system type (`RSYSTEM_ROUTE`: kernel, connected, local). A
  subscriber route installed into the kernel would be copied into VPP
  by linux-cp, where VPP already holds the session's own route under
  the plugin's FIB source. The subscriber type must be held in zebra's
  RIB for redistribution and never installed into the kernel: a second
  part of the same patch.
- The stock alternatives fail on the tag: packaged FRR is built without
  realms, so a kernel route's realm never becomes a tag (measured on
  FRR 10.7.1, 2026-12-17); static routes keep tag and distance but are
  configuration, which frr-reload owns (ADR 0038 point 6).

### Neighbor and session state for tracking

| Protocol | Stock feed | Notes |
| --- | --- | --- |
| BGP | BMP (`bgpd_bmp.so`, in the package): Peer Up and Peer Down Notifications, rfc7854 sections 4.10 and 4.9 | standard protocol, no patch |
| OSPF | the OSPF API (`--enable-ospfapi`, in the package): `MSG_NSM_CHANGE`, `MSG_ISM_CHANGE` | FRR's own client protocol |
| BFD | ZAPI BFD registration (`lib/bfd.h`) | the agent registers what it tracks |
| IS-IS | northbound notification `adjacency-state-change` (`frr-isisd.yang`) | reaches nothing outside isisd: isisd is not an mgmtd backend and the gRPC northbound has no subscription RPC; needs a patch or polling |

### Configuration through the northbound

At this release the northbound covers zebra, staticd, isisd, bfdd and
the route-map parts of bgpd, ospfd and ospf6d. BGP and OSPF themselves
are configured only by CLI. Configuring FRR natively instead of
through vtysh and frr-reload is therefore not a build option for the
protocols osvbng uses most: it is the conversion of bgpd's whole
configuration to the northbound, a long upstream effort. The gRPC
northbound also has no streaming RPC (`Get`, candidates, `Commit`,
transactions, `Execute`), so it cannot feed gNMI subscriptions by
itself.

### IS-IS through linux-cp

IS-IS PDUs are OSI frames, not IP. VPP's linux-cp passes an OSI
protocol to the tap only after `lcp_osi_proto_enable` registers it with
the `osi` plugin. osvbng's UP loads neither the `osi` plugin
(`launch.go` disables every plugin it does not name) nor calls
`lcp_osi_proto_enable`, though the bindings are generated, and no lab
suite runs IS-IS; v0 had the same bindings and the same gap. By
reading, IS-IS is rendered into FRR and cannot form an adjacency
through VPP. The fix is in osvbng's driver, not in FRR, and the first
lab with IS-IS proves or disproves the reading.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| OFR-1 | The user plane advertises a subscriber's prefixes so that they attract traffic to the user plane active for the session | TR-459 R-135 | done | osvbng #585: `contract.SubscriberRoutes`, `internal/routing/frr/subroutes.go`; TestSubscriberRoutesOfASession; tests/13 "The Core Learns The Framed Route From The Active Member With The Tag's Local Preference", tests/43 "Each Member Advertises The Address Of Every Session It Is Active For" |
| OFR-2 | What a user plane advertises for a group follows the group's state, active or backup, by the policy installed for both states, without waiting for the CP | TR-459 sec 4.4.7, 4.4.10 | done | osvbng #585, the active member only (ADR 0118 point 7 as amended): `wantedSubscriberRoutes`; TestSubscriberRouteKernelWrite; tests/13 "The Subscriber Routes Move To The New Active And Back", tests/48 "The LNS Call's Address Follows srg-lns To Each Member" |
| OFR-3 | A Framed-Route is a destination prefix, a gateway and one or more metrics; a gateway of 0.0.0.0 SHOULD be read as the user's address | rfc2865 sec 5.22 | done | `framedRoute`, `framedMetrics`; TestFramedRouteParsing, TestFramedRouteMetrics |
| OFR-4 | A Framed-IPv6-Route is read the same way for IPv6 | rfc3162 sec 2.5 | done | `framedRoute6`, `framedMetrics`; TestFramedIPv6RouteParsing, TestFramedRouteMetrics; tests/25 "Each Session's Addresses Are VPN Routes From The Active Member" (the /128 and the delegated prefix) |
| OFR-5 | A session in a VRF has its routes advertised as VPN routes with the instance's RD and RT | rfc4364 | done | the VRF's kernel table and the instance's `export vpn`; TestSubscriberRouteKernelWrite; tests/25 "Each Session's Addresses Are VPN Routes From The Active Member" |
| OFR-6 | A subscriber route reaches the routing stack as its own class, with its tag and distance, and is never installed into the kernel | this note, "Subscriber routes" | done | as ADR 0118 chose: a kernel route of protocol 230 with the tag as its realm, a carrier linux-cp leaves out of VPP (osvbng-vpp patch 0010), the distance not carried (FR-15); TestSubscriberRouteKernelWrite; tests/13 "With Subscriber Routes The Uncovered Framed Route Is Admitted", "The Active Member Hands The Session's Routes To FRR With The Tag" |
| OFR-7 | Tracking a routing adjacency or BFD session is an extension beyond TR-459's logical-port tracking, documented and advertised as a capability | rule 3; TR-459 sec 4.4.10 | open | - |
| OFR-8 | BGP peer state is read from BMP Peer Up and Peer Down Notifications | rfc7854 sec 4.9, 4.10 | open | - |
| OFR-9 | IS-IS PDUs reach FRR on every port IS-IS runs on | VPP lcp.api lcp_osi_proto_enable | open | - |
| OFR-10 | The FRR every image and package ships is built from a pinned release and a patch queue, and runs unpatched where no patch applies | ADR 0012 by analogy | done | osvbng-frr, osvbng #728; tests/12 and tests/25 on the build |

## Options the sources leave open, and the choice

1. **Building FRR.** Keep the FRR project's package, or build our own
   from a pinned release and a patch queue. Proposed: our own, in a new
   repository on osvbng-vpp's layout (`patches/`, a builder container,
   `dist/`), consumed by the UP image, the host packages and the VM
   image exactly as the stock package is today. Every patch is offered
   upstream; one upstream accepts is dropped at the next pin.
2. **How subscriber routes reach zebra.**
   - (a) A ZAPI client in the agent, sending routes of a new
     `subscriber` type with tag and distance. One patch (the type, and
     no kernel install for it). The agent's ZAPI code is tied to the
     pinned FRR's ZAPI version and checked at connect.
   - (b) A small daemon in our FRR tree, built with FRR's own library
     (as `sharpd` is), that the agent feeds over a local socket and
     that speaks ZAPI for it. No ZAPI code outside FRR; a new daemon to
     maintain in C.
   - (c) The agent as a local BGP peer of FRR, tag carried as a
     community. No patch; the class is "routes from that peer", and
     distance does not travel.
   Proposed: (a). It gives operators `redistribute subscriber` and
   `match tag` with the smallest patch, and keeps the agent the single
   owner of what a session projects. To settle in grilling.
3. **The tag and distance convention.** rfc2865 says only "one or more
   metrics". Reading the first metric as the distance and `tag N` as
   the route tag is the Cisco convention, not a standard. Proposed: the
   RADIUS parser reads it, the reading is documented, and a value it
   does not understand refuses the route with the reason (rule 8a).
4. **What is a subscriber route.** A session's address outside the
   group's prefixes, and its framed routes. Whether one outside every
   advertised prefix is accepted at all stays the group's choice: off
   by default (ADR 0038 point 4 as it is), on where the operator
   redistributes subscriber routes. Proposed in the ADR, not here.
5. **Neighbor feeds.** Per protocol, the stock feed in the table above;
   IS-IS by a patch that sends adjacency changes where the agent can
   read them, or by polling until one exists. Proposed: stock feeds
   first, IS-IS when an IS-IS deployment needs tracking.
6. **Realms and gRPC.** Neither is needed by the proposals above.
   Proposed: not enabled until a design needs them.
7. **EVPN-VPWS.** Out of scope for the first build; its own note when
   M3's transports start.

## v0 behavior and audited defects

- v0 parsed Framed-Route into `routed_prefix` (`plugins/auth/radius/defaults.go`
  on the `v0` branch) and used it nowhere but to drop it from a CoA
  (`plugins/auth/radius/coa.go`). No session route ever reached FRR.
- v0's plugins installed subscriber routes under their own FIB sources
  (`l2tpv2`, the CGNAT sources), as osvbng's do (`bng-ipoe`,
  `bng-pppoe`, `bng-l2tp`). The dataplane knows a subscriber route; FRR
  never did.
- v0's resilience tracked VPP interface state only, never a routing
  adjacency.
- v0 generated `lcp_osi_proto_enable` and never called it, and
  configured IS-IS anyway.
- ADR 0038's v0 defects stand: SRG networks written over imperative
  vtysh outside the rendered file and lost on reload. Nothing here
  writes per-session state into FRR's configuration.

## Oracles and real equipment

- FRR 10.7.1 from the FRR project's image, two nodes, a VRF with
  VPNv4 to a route reflector (2026-12-17): a kernel blackhole route
  with a realm arrived as tag none; with a metric it arrived and set
  the MED; a static route with `tag` and a distance arrived with both,
  and `match tag` set the local preference at the reflector. 2,000
  routes added: 0.65 s to the reflector as kernel routes, 1.6 s as one
  vtysh batch of statics.
- The core in the lab suites is FRR (`tests/lib/frr-core.sh`); a
  subscriber route's class and community or local preference are
  observed there. bngblaster can be an IS-IS peer if a suite needs a
  second one (`research/routing.md`).

## No-lock-in and resilience answers

- Second access protocol: subscriber routes are the pipeline core's
  (a session's address and framed routes), not a protocol frontend's;
  PPPoE, IPoE and L2TP sessions produce the same entity.
- Second transport: the route names a VRF and a prefix, nothing of the
  access transport.
- Non-VPP user plane: the routing driver owns how a subscriber route
  reaches its routing stack; a user plane without FRR advertises no
  routing capability and receives none (ADR 0038 point 3).
- Hardcoded policy: none. The tag, distance and community come from
  RADIUS or the operator's configuration; what is advertised and with
  which attributes is the operator's route-map.
- Resilience (rule 10): subscriber routes ride the session entity
  already projected to every member of the group. A member hands them
  to zebra only while the group is active there, or with the group's
  backup policy where the group says to advertise when backup. A
  switchover in either direction is the same add and withdraw the
  member does for its group prefixes today, taken by the user plane
  without the CP (TR-459 4.4.7). CP failover changes nothing: the
  routes live in the user planes' session state. Tracking a routing
  adjacency extends the same independent action from ports to the
  core (OFR-7).

## Exit

- The ADR: building FRR ourselves, and the subscriber route class.
- The build repository with an empty patch queue first, its debs in
  the UP image, the host packages and the VM image, and the release
  cycle's suites green on it.
- The `subscriber` route type patch, and osvbng #585 on it, its exit
  as the issue states.
- IS-IS: the driver enabling OSI passthrough, proven by a lab suite
  with an IS-IS adjacency to the core (OFR-9).
