# ADR 0038 - Routing runs per UP in FRR, prefixes ride the Srg, intent is typed entities over the SCi

- Status: Accepted (2026-10-19, Brandon, grilled in four rounds of
  fifteen questions on research/routing.md; every recommendation
  taken); amended by ADR 0117 (point 2: the FRR in the UP image is
  osvbng's own build) and ADR 0118 (point 4: a group with its
  subscriber-route setting on accepts an uncovered framed route and
  hands every session route to FRR)
- Date: 2026-10-19
- Deciders: Brandon

## Context

Step 8 of phase 1 is what makes the BNG deployable: without it no
subscriber prefix reaches the core, and the lab moves a static route
on a Linux router by hand (`Move Core Route` in tests/osvbng.robot) to
stand in for the prefix advertisement TR-459 R-135 requires. The
routing placement question has sat in the open decisions queue since
the parity plan proposed per-UP FRR with ZAPI and BMP feeds and a
PoolRoute entity.

What the spec fixes (research/routing.md, sources and ledger): the UP
advertises and withdraws its prefixes (4.4.7, R-135); a prefix is
carried by the SGRP with per-prefix active and backup policy and an
advertise-when-backup flag (4.4.10, 6.7.7, 6.7.6), even without
resilience (4.4.11); the UP holds both states' actions irrespective
of its current state (4.4.7); in an independent switchover both UPs
update their advertisements with no CP involvement (4.5.47.4); the UP
reports logical port and network instance status as they change
(R-35, R-36, R-117, R-118, 6.7.5.4). ADR 0003 requires the UP to keep
serving while the CP is unreachable; ADR 0022 makes VPP outlive the
agent; ADR 0028 already carries `SrgPrefix` with `vrf_id`,
`advertise_when_backup`, `active_policy` and `backup_policy` on the
Srg entity.

What v0 did and got wrong (research/routing.md, v0 defects): FRR per
node in the dataplane netns with one rendered configuration applied
by frr-reload, which was right; HA's SRG networks written by
imperative vtysh outside that file, so a later reload removed them and
the withdraw left the Null0 static behind; no per-prefix policy; all
routing state polled through vtysh JSON every ten seconds; FRR
restarted after every VPP restart to replay netlink; the VRF table id
shared between config and VPP.

What the sources settle that the parity plan assumed otherwise: ZAPI
is FRR's internal protocol with a header that changed at every major
version and no stability promise; FRR's gRPC northbound is compiled
out of the packaged daemons (`debian/rules`) and localhost-only;
frr-reload applies a changed `network P route-map M` as a delete then
an add (a withdraw and re-announce), with an exception only for
`neighbor ... route-map`; VPP 26.06 linux-cp opens its netlink socket
when the first pair is created and dumps the kernel tables then, maps
kernel table ids 1:1 onto VPP tables (254 and 255 to table 0), skips
kernel-protocol routes and table 255, and mirrors blackhole statics
as drop paths; BGP graceful restart keeps a dead member's routes at
the core for the restart time unless BFD tears the session down.

## Decision

**Routing runs per UP in FRR beside the dataplane; the subscriber
prefix is the Srg's prefix and nothing else; routing intent crosses
the SCi as typed, capability-gated entities that a routing driver on
the UP renders; the rendered FRR configuration is the only source of
truth on the UP; the agent reads the kernel RIB over netlink and
nothing from FRR's internals.**

1. **Placement.** FRR runs on every UP, in the dataplane network
   namespace next to the linux-cp mirror interfaces, as v0 did. The
   CP never talks to FRR. Centralized routing in the CP was rejected
   because a CP-originated route dies with the CP's BGP session and
   because 4.4.7 and 4.5.47.4 make the UP the advertising party; a
   Go BGP speaker in the agent was rejected because v0 parity needs
   OSPF, IS-IS, LDP and BFD.
2. **Packaging.** FRR's packages ship in the UP image; the daemons
   are started by the image's entrypoint under watchfrr and are never
   owned by the agent (the ADR 0022 pattern VPP follows), so an agent
   restart leaves routing untouched. The agent reaches FRR over local
   unix sockets and a local `frr-reload.py`. "Sidecar" in the parity
   plan meant colocated in the UP pod; the chart decides containers
   at M4 behind the same interface.
3. **The wire.** A `routing` group of contract entities:
   RoutingInstance (per VRF: router id, ASN, the instance-level
   knobs), BgpNeighbor and BgpPeerGroup, RoutePolicy (prefix sets,
   community sets, as-path sets, route maps), StaticRoute, and one
   IGP entity per protocol as v0's templates render OSPF, OSPFv3,
   IS-IS and LDP. The UP advertises the protocols it runs in
   Capabilities; the CP refuses an entity the UP cannot hold. A UP
   without a routing stack advertises none and the CP places no
   neighbors and no prefix policy on it.
4. **The prefix.** There is no PoolRoute entity. An IPAM pool is
   bound to a resilience group by a `resilience-group` leaf, and the
   CP projects the pool's prefix as that group's `SrgPrefix` to every
   member; a lone UP has a one-member group (4.4.11). A pool used by a
   group that does not own it is a verifier error. Dynamic per-UP
   prefix allocation and pull-back (SRG-20) stay with the load-
   balancing ADR. Framed routes are installed in the UP FIB and reach
   the core only when an advertised prefix covers them; an uncovered
   framed route is refused at the install with the reason (rule 8a:
   no invented fallback).
5. **The advertising protocol.** BGP only: each SrgPrefix is `network
   P route-map <policy>` in the BGP instance of its VRF plus a
   blackhole static for the prefix (import-check satisfied, traffic
   to unassigned addresses dropped). The IGP carries infrastructure
   (links, loopbacks, redistributed connected). A prefix with a policy
   on an instance without BGP is a verifier error.
6. **The apply path.** The routing driver renders the whole FRR
   configuration from its entity set and applies it with `frr-reload
   --reload`, coalesced per reconcile. A group state flip is the one
   exception: the driver applies the in-place `network P route-map`
   lines over vtysh, which bgpd replaces without a withdraw, and
   writes them into the rendered file in the same step, so that
   `frr-reload --test` afterwards shows an empty delta. The lab
   asserts that delta after every switchover. Patching frr-reload was
   rejected.
7. **VRFs.** Linux VRF-lite in the one dataplane namespace: the driver
   creates a VRF device per Vrf entity with the UP-local table id it
   chose for VPP and enslaves the mirrors of that VRF's
   CoreInterfaces; the id never leaves the UP (rule 5). A namespace
   per VRF is not needed until EVPN needs L2 separation.
8. **Feeds.** The agent needs routing state only for the network
   instance status report, the prefix error conditions, gNMI
   operational state and EVPN VTEP learning at M3; forwarding needs
   none, since the BGP sessions ride the mirror taps and a dead
   dataplane drops its own sessions. At step 8 the agent reads the
   kernel RIB over netlink: an instance is connected while its table
   holds a route from a dynamic protocol, isolated otherwise, reported
   in NetworkInstanceStatus on change and recorded by the CP with no
   automatic action. Peer-level detail is an on-demand show behind
   the routing driver interface (vtysh JSON for the FRR driver). No
   ZAPI client; no BMP decoder until EVPN needs peer detail, and BMP
   (rfc7854, spoken by every stack) is the choice then.
9. **Tracking and independent action.** TRACK_LOGICAL_PORT means
   active while the tracked port's link is up and backup otherwise,
   decided in the driver where the port event lands, reported in
   SrgStatus, documented as requiring an access network that brings
   up one member's port at a time. Under ACTIVE with logical ports
   tagged, the active member on its port's failure reports and
   withdraws its prefixes and stops offloaded echoes without waiting
   for the CP (4.4.7). Whether the CP then promotes the backup is a
   per-group leaf, default on.
10. **Dataplane epoch.** On a VPP restart the driver recreates the
    linux-cp pairs with `lcp-sync` on and the agent touches FRR not
    at all; linux-cp re-dumps the kernel tables on the first pair and
    zebra re-installs routes when a tap of the same name returns.
    tests/02-recovery's VPP-kill case asserts the core routes back in
    the UP's FIB and the prefix back at the core with no FRR restart.
    If the lab disproves zebra's re-install, the bounded fallback is
    restarting zebra under watchfrr from the epoch handler, recorded
    as an FRR defect to chase, never the default.
11. **Rendered defaults.** BGP graceful restart off by default (fail
    toward the backup, never toward a dead dataplane), an instance
    leaf to enable it; BFD per neighbor off by default, a neighbor
    leaf, the design doc recommending it; `no bgp default
    ipv4-unicast` with explicit per-family activation; FRR's
    import-check untouched.
12. **Configuration.** Routing lives under the network-instances
    module in the openconfig-network-instance shape (protocols with
    BGP, OSPF and STATIC), each neighbor and IGP interface placed on
    a UP with a `user-plane` leaf as uplinks are; a `osvbng-routing-
    policy` module in the openconfig-routing-policy shape, defined
    once and named by SrgPrefix policies.
13. **The lab.** The core router becomes FRR, iBGP to both members'
    loopbacks and OSPF on the links; `Move Core Route` is deleted
    from tests/03 and tests/10, which assert the core's best path and
    the downstream flow by routing in both directions; v0 suites 01,
    20 and 24 are ported; 25 (MPLS mirror, `mpls_enabled`) and 53
    (CGNAT, M3) are deferred with that reason.

## Consequences

- Step 8 is four issues in order, one session each: the contract and
  the YANG; the UP (FRR in the image, kernel_mirror and VRF devices,
  the routing driver, the epoch handling); the lab; tracking and
  independent action. Each closes its RT and SRG ledger rows.
- `CoreUplink.kernel_mirror`, refused today, becomes real; the Vrf
  entity gains nothing on the wire (the table id is the driver's).
- The UP image grows FRR and python (frr-pythontools); the lab UP
  image and the production image carry the same pinned FRR.
- The parity plan's "Routing architecture" section is superseded on
  three points: no ZAPI client, no BMP at step 8, no PoolRoute entity.
  Everything else in it stands.
- EVPN at M3 brings BMP for VTEP learning and may bring the namespace
  VRF backend; neither reopens this ADR.
- The CGNAT outside prefixes (TR-459.2 R-27, R-28) ride the same
  SrgPrefix path at M3 with a route type added.
- A prefix's advertisement is only as alive as the dataplane it rides
  on: a VPP crash drops the member's BGP sessions within the hold
  time. That is the chosen failure semantics; BFD shortens it.

## Alternatives considered

- **Routing centralized in the CP:** rejected; dies with the CP, and
  the spec's independent UP actions become impossible.
- **GoBGP in the agent:** rejected; no IGP, LDP or BFD parity.
- **FRR as a separate sidecar container with a shared socket volume:**
  rejected for now; two images to keep in step for vtysh and
  frr-reload, and the gRPC northbound that would make it clean is
  compiled out of the packages.
- **The agent speaking the vty protocol and computing its own deltas:**
  rejected; a rewrite of frr-reload's ordering special cases.
- **Rendered FRR text or a YANG JSON blob over the SCi:** rejected;
  forecloses a non-FRR UP (rule 9).
- **A PoolRoute entity, or per-session host routes:** rejected; two
  owners of one advertisement, or a fragmented core table.
- **Tagged blackhole statics redistributed into every protocol:**
  rejected; subscriber prefixes as OSPF externals and policy in three
  daemons.
- **Everything through frr-reload, accepting the flap; a patched
  frr-reload:** rejected.
- **A ZAPI client; BMP now; vtysh polling:** rejected for step 8.
- **A netns per VRF:** rejected until EVPN needs it.
- **Restart FRR on every epoch (v0); taps that outlive VPP:** rejected.
- **Graceful restart on by default; BFD on by default:** rejected.
- **A routing tree per user plane:** rejected.
- **Keep the static stand-in; port suite 25 now:** rejected.
- **Two issues or one for step 8:** rejected.

## Amendment (2026-11-11, vbng #369): the framed route's cover rule is the CP's, at Admit

Point 4 says an uncovered framed route is refused "at the install".
The install the point meant is the UP's FIB, but the UP cannot judge
cover without reading its own routing entities, and a per-member
refusal would leave a session installed on some members and not
others. Decided with Brandon (research/framed-route.md, every
recommendation taken): the CP checks the rule at stage 3, after the
Accept, where an Accept naming an unknown pool is refused today; an
uncovered route refuses the whole admission by name (the log line
"framed route refused", the counter `framed-routes-refused`), never
the route alone, since a session forwarding a block the core cannot
reach is the silent half-service rule 8a forbids. The session's
instance is resolved as the Address stage resolves it (the pool the
Accept names, else the profile's). The advertised aggregate a static
block is carved from is a pool bound to the group that nothing
selects, the pool being the one source of SrgPrefix this ADR allows.
The UP installs what the entity carries: each framed prefix is an
entry of the session's table to the session's DPO, the delegated
prefix's shape (bng_ipoe 1.4, bng_pppoe 1.5), and the filters admit a
source inside one by the same lookup; a plugin without the capability
refuses by name. A prefix a live session holds already refuses the
second admission in the CP and the add in the plugin. Framed-IPv6-Route
(rfc3162 2.5) is built in the same shape. Nothing moves at a
switchover: both members hold the route and the core's path follows
the SrgPrefix.

## Amendment (2026-12-07, vbng #639): graceful restart's Forwarding State bit is truthful per restart

Point 11 turned graceful restart on with the instance leaf and said
nothing of the Forwarding State bit (rfc4724 section 3), which bgpd
never set, so the core removed a member's stale routes the moment its
restarted bgpd's session came back (section 4.2) and the pool left the
core for about a second on every bgpd restart while VPP forwarded
throughout (the nightly 47725124756, tests/12). Brandon decided (the
question tool, 2026-12-07) that the bit is truthful per restart.

A bgpd that watchfrr restarts alone after the one before it died on
its own (killed or crashed, so it withdrew nothing and zebra kept its
routes as a graceful restart client's) sets it: the UP image's
watchfrr restart command (/usr/bin/frr-restart) tells such a restart
apart, and the daemons file starts that bgpd with FRR's -K, its flag
for a bgpd-only graceful restart, which sets the bit and runs the
restarting speaker's procedures of section 4.1. VPP forwarded
throughout and zebra held the routes, so the claim holds, and the core
keeps the member's stale paths through the new session until the
member's End-of-RIB instead of removing them at once.

A bgpd that watchfrr stops because it still runs (unresponsive) exits
on SIGINT and withdraws its routes from zebra (bgp_cleanup_routes), so
the bgpd that replaces it does not set the bit; the restart command
records the pid it signals, so a later clean exit of that pid is not
taken for a death. No other start sets it either: the container's
start of FRR (watchfrr's `restart all`), the phased restart after zebra
dies, and any UP start, so a UP that may have lost its forwarding
state has its stale routes removed at the core as soon as its session
returns (section 4.2). `bgp graceful-restart preserve-fw-state` is not
rendered: it would claim the bit at every start.

Limits, recorded (Brandon accepted the last one, 2026-12-07): the bit only matters with the instance leaf on (a
bgpd with graceful restart off lists no family in its capability).
FRR keeps -K for the life of the bgpd process, so a bgpd once
restarted alone sets the bit on every later session until it next
restarts; the core then holds stale paths until the member's
End-of-RIB rather than dropping them at the session's return, which it
does through the down period anyway. A bgpd that an operator stops by
hand with SIGINT or SIGTERM exits cleanly with its routes withdrawn
but leaves a pid the restart command did not record, so the restart
that follows would claim the bit; nothing in the product signals
bgpd, and a container stop takes watchfrr down too, so no restart
follows it.
