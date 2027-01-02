# Routing (phase 1 step 8)

Living design for ADR 0038 (routing per UP in FRR, the prefix on the
Srg, typed entities over the SCi), built from research/routing.md.
Four issues land it in order: vbng #173 (this document's first cut:
the contract and the CP), #174 (the UP: FRR in the image, the mirror,
the routing driver), #175 (the lab), #176 (tracking and independent
action). Each extends this document with what it closes.

## The pieces

| Piece | Where | Ledger |
| --- | --- | --- |
| The routing entities on the SCi and the protocols a UP advertises | `api/proto/osvbng/up/v1/routing.proto`, `capability.proto` | RT-1, RT-8 |
| The routing tree under network-instances (BGP, OSPF, static routes) with per-UP placement | `osvbng-routing`, `internal/cp/routing` | RT-18, RT-19 |
| Routing policy, defined once and named everywhere | `osvbng-routing-policy`, `internal/cp/routing` | RT-4, RT-6 |
| The pool bound to a resilience group, its two policies, the group's advertise-when-backup and promote-on-port-down | `osvbng-ipam`, `osvbng-access`, `internal/cp/ipam`, `internal/cp/access` | RT-1, RT-5, RT-15, RT-18, SRG-7 |
| The SrgPrefix projection to every member | `internal/cp/access` (the Srg entity's owner) | RT-1, RT-8, SRG-7 |
| The routing driver on the UP, the mirror, the epoch | #174 | RT-2 to RT-7, RT-9, RT-13, RT-14, RT-16 |
| The lab and the ported suites | #175 | RT-3, RT-13 |
| Tracking and independent action: the port's link at the driver edge, the group following it, the CP's promotion | `internal/dataplane/vpp/links.go`, `srg.go` (decide, followPort), `internal/kernelnet` (WatchLinks), `internal/cp/access/promote.go`, `osvbng-access` track-logical-port | RT-2, RT-7, RT-9, RT-10, RT-19, SRG-14, SRG-19 |

## The contract

`routing.proto`, DRAFT v0.3 (a minor addition under up-contract.md
modeling rule 7; `make proto-breaking` advisory on the v0 draft). Every
entity carries CP-allocated string ids and names interfaces by their
CoreInterface id, VRFs by their id (empty for the default instance,
as CoreInterface does), policies and sets by name; no FRR vocabulary
and no handle (rule 5). The UP's routing driver renders them; a UP
whose Capabilities list no routing protocol receives none.

- `RoutingInstance` (id = the network-instance name on this UP;
  `vrf_id`; `router_id`; `bgp` with `asn`, `graceful_restart` and the
  address families, each with its redistribute sources and policy).
  One per instance per UP that the instance's BGP lists. Point 11 of
  the ADR: graceful restart off unless set.
- `BgpPeerGroup` (id = `<instance>/<name>`; `instance_id`, `name`,
  `remote_asn`, `password`, `bfd`, `description`, the per-family
  `next_hop_self`, `send_community`, `import_policy`,
  `export_policy`).
- `BgpNeighbor` (id = `<instance>/<address>`; `instance_id`,
  `address`, `peer_group`, `remote_asn`, `update_source_interface_id`,
  `password`, `bfd`, `description`, the same per-family block). An
  unnumbered neighbor (an interface, no address) is not modeled at
  step 8; no yardstick suite peers that way.
- `PrefixSet`, `CommunitySet` (standard, extended or large),
  `AsPathSet`, `RoutePolicy` (statements with a match block and a set
  block as v0's route maps carry them). Global on the UP: placed on
  every UP that holds a RoutingInstance.
- `StaticRoute` (id = `<instance>/<prefix>`; `vrf_id`, `prefix`, a
  `next_hop` address or an `interface_id` or `blackhole`, `distance`,
  `tag`). The blackhole static the driver installs under every
  SrgPrefix is the driver's own (ADR 0038 point 5), never an entity.
- `OspfInstance` (id = the network-instance name; `vrf_id`,
  `router_id`, the global knobs, areas with their interfaces by
  CoreInterface id and the interface knobs v0's template renders,
  redistribute, default information). One per instance per UP that
  the instance's OSPF lists; a loopback placed on every UP appears in
  every member's instance.
- `Ospf6Instance` (id = the network-instance name; `vrf_id`,
  `router_id`, the process knobs without a default metric, areas with
  their id alone and their interfaces by CoreInterface id with the
  OSPFv2 knobs and the rfc7166 trailer's key id, hash and key). One
  per instance per UP that the instance's OSPFV3 lists, projected as
  `OspfInstance` is (ADR 0059; "OSPFv3 in the network instance"
  below).
- `IsisInstance`, `LdpInstance`: the shapes v0's templates render,
  carried in the contract so the driver's renderer is written once;
  IS-IS's YANG lands with the suite that needs it, LDP's landed with
  suite 25.
- `Capabilities.routing_protocols`: STATIC, BGP, OSPF, OSPFV3, ISIS,
  LDP, what the UP's routing driver runs. The VPP driver advertises
  none until #174; the mock advertises all six.

Entity ids: an entity is placed per UP, so `<instance>/<name>` is
unique on the UP and readable in `show` output; the instance id is
also a field so the driver never parses the id.

## The YANG

`osvbng-routing` augments every network instance with the
openconfig-network-instance shape: `protocols/protocol[identifier,
name]` with `identifier` one of BGP, OSPF, STATIC and the protocol's
own containers. Placement per UP follows the interfaces: a protocol
lists the UPs it runs on, with that UP's router id; a neighbor names
its UP and is keyed by it together with the address, because every
member of a group peers with the same core address (a route
reflector's loopback) from its own loopback, and openconfig's address
key alone would let one UP hold it (found when the FRR core lab was
built, #175); an OSPF interface names a network-instance interface,
which already carries its UP (an uplink) or every UP (a loopback); a
static route is keyed by its UP and its prefix, as the neighbor is,
so each member holds its own next hop for one prefix (its default
route by its own core link, the far PE's IPv6 loopback by its own P
link); a route meant for every member is written once per member
(decided 2026-10-23, landed with vbng #403, which needed it).

```
network-instances/network-instance[name]
  protocols/protocol[identifier][name]      osvbng-routing, by augment
    config: identifier, name
    bgp
      global/config: as, graceful-restart
      user-planes/user-plane[user-plane]/config: user-plane, router-id
      address-families/address-family[afi-safi]/config:
        afi-safi, redistribute (CONNECTED, STATIC, OSPF), redistribute-policy
      peer-groups/peer-group[name]
        config: name, remote-as, password, bfd, description
        address-families/address-family[afi-safi]/config:
          afi-safi, next-hop-self, send-community, import-policy, export-policy
      neighbors/neighbor[user-plane][address]
        config: address, user-plane, peer-group, remote-as, update-source,
                password, bfd, description
        address-families/...                    as the peer group
    ospf
      user-planes/user-plane[user-plane]/config: user-plane, router-id
      global/config: log-adjacency-changes, reference-bandwidth, maximum-paths,
                     default-metric, distance, redistribute (CONNECTED, STATIC, BGP),
                     redistribute-policy, default-information-originate,
                     default-information-always, default-information-metric,
                     default-information-metric-type
      areas/area[id]
        config: id, authentication
        interfaces/interface[id]/config: id, passive, cost, network-type, bfd,
          hello-interval, dead-interval, mtu-ignore, priority,
          authentication-mode, authentication-key, authentication-key-id
    ospfv3                                    ADR 0059
      user-planes/user-plane[user-plane]/config: user-plane, router-id
      global/config: the ospf global leaves without default-metric
      areas/area[id]
        config: id
        interfaces/interface[id]/config: id, passive, cost, network-type, bfd,
          hello-interval, dead-interval, mtu-ignore, priority,
          authentication-key-id (1..65535), authentication-hash (MD5,
          HMAC_SHA_1, HMAC_SHA_256 default, HMAC_SHA_384, HMAC_SHA_512),
          authentication-key
    static-routes/static-route[user-plane prefix]/config:
      prefix, user-plane, next-hop, interface, blackhole, distance, tag

routing-policy                              osvbng-routing-policy
  defined-sets
    prefix-sets/prefix-set[name]
      config: name
      prefixes/prefix[sequence]/config: sequence, prefix, action, ge, le
    community-sets/community-set[name]/config: name, type, member
    as-path-sets/as-path-set[name]
      config: name
      entries/entry[sequence]/config: sequence, regex, action
  policy-definitions/policy-definition[name]
    config: name
    statements/statement[sequence]/config:
      sequence, action, match-prefix-set, match-community-set,
      match-as-path-set, match-metric, match-tag, set-local-preference,
      set-metric, set-weight, set-community, set-community-additive,
      set-community-delete, set-large-community, set-large-community-additive,
      set-as-path-prepend, set-origin, set-tag, set-next-hop

subscriber-management/ipv4-pools/ipv4-pool[name]/config
  + resilience-group, active-policy, backup-policy     osvbng-ipam

access/resilience-groups/resilience-group[name]/config
  + advertise-when-backup (default false)              osvbng-access
  + promote-on-port-down (default true)
```

Leafrefs are typed, not referentially checked by the datastore, so
the references that matter are verified:

- `routing-user-plane`: every UP a protocol, a neighbor or a static
  route names is a configured user-plane; a neighbor's UP is one the
  instance's BGP lists; a neighbor's update-source and an OSPF or
  OSPFv3 interface are interfaces of the same instance; a neighbor's
  peer group exists in the same protocol; an OSPFv3 interface's
  authentication key id and key go together (one security
  association, rfc7166 3).
- `routing-policy-ref`: every policy, prefix set, community set and
  as-path set named anywhere (a neighbor or peer group family, a
  redistribute, a statement's match or delete, a pool's active or
  backup policy) exists; a prefix set holds one address family.
- `pool-resilience-group` (ipam, the pool's leaf): the group exists;
  the pool's instance has BGP on every member of the group (ADR 0038
  point 5: a prefix with a policy on an instance without BGP is
  refused); a circuit whose subscriber profile allocates from the
  pool sits on a logical port of that group (a pool used by a group
  that does not own it is the verifier error of ADR 0038 point 4).

Impact classes (ADR 0022): a BGP `as` or a user-plane's `router-id`
change recreates the BGP process on that UP, so it is
entity-disruptive naming the instance and the UP; an OSPF or OSPFv3
router-id change likewise, and the UP's driver clears that process
after the reload, since ospfd and ospf6d hold the old id until then
(ADR 0059 point 5); a pool's `network-instance` change was already
disruptive (6.7.7.2, the prefix is deleted and created in the new
instance); a pool's policies (6.7.7.1), the group flags, neighbors,
peer groups, policies and static routes apply in place. The
datastore's own identity classifications of the pool stand.

## The projection

The access reconciler owns the Srg entity and projects the prefixes:
for every pool bound to a group, one `SrgPrefix` on that group's Srg
on every member, with `prefix` the pool's prefix, `vrf_id` the pool's
instance (empty for the default instance), `advertise_when_backup`
the group's flag and the pool's `active_policy` and `backup_policy`.
The access package reads the pools by path (no Go import of ipam,
whose tests import access). A one-member group is the non-resilient
case (4.4.11, RT-18): the prefix is advertised with the active policy
by the lone member.

## The routing reconciler

`internal/cp/routing`, a sci-render reconciler beside netinst's and
access's. It renders per UP: for every instance whose BGP lists the UP
a RoutingInstance, its peer groups and the neighbors on that UP; for
every instance whose OSPF lists the UP an OspfInstance with the areas
and the interfaces present on that UP, and whose OSPFV3 lists it an
Ospf6Instance the same way; a StaticRoute per route on the
UP (or on every UP); the four policy entity kinds on every UP that
holds an instance. The capability gate: a UP whose advertised
Capabilities lack a protocol that the configuration places on it is
refused with an error naming the UP and the protocol, so the
component does not converge and the operator sees why; a UP not yet
associated (no capabilities known) is placed and the apply result
says the rest. Ownership: `routing_instance`, `bgp_peer_group`,
`bgp_neighbor`, `prefix_set`, `community_set`, `as_path_set`,
`route_policy`, `static_route`, `ospf_instance`, `ospf6_instance`.

## The UP (#174)

FRR runs in the UP image, the daemons started by the entrypoint under
watchfrr in the `dataplane` namespace (`docker/frr-daemons`:
`watchfrr_options="--netns=dataplane"`; bgpd, ospfd, ospf6d, isisd,
ldpd, bfdd, staticd; bgpd without the BMP module) and never by the
agent. FRR is pinned in `docker/Dockerfile.up` (10.7.1 from
deb.frrouting.org, `frr` and `frr-pythontools`). The entrypoint
writes the bare header the renderer starts every file with, so the
first reload of an agent life has nothing to undo.

The kernel mirror (ADR 0038 point 7) is the VPP driver's
(`internal/dataplane/vpp/mirror.go`), with the `netns=` driver
setting loading linux_cp and linux_nl with `default netns` and
`lcp-sync`:

- Every CoreInterface the network-instances reconciler places carries
  `kernel_mirror` (uplinks, and loopbacks through
  `CoreLoopback.kernel_mirror`, added at contract v0.3): the routing
  stack peers over the uplinks, sources iBGP from the loopbacks and
  sees the instance's connected routes. A driver without the
  namespace refuses the mirror by name.
- The tap is named for the CoreInterface id (`kernelnet.DeviceName`,
  15 bytes at most, refused otherwise, never shortened), created after
  the interface carries its table, addresses and admin state, and
  enslaved to the VRF device of its instance; it is deleted before the
  interface. Adoption claims the pairs of a live VPP and skips
  linux-cp's own taps.
- A Vrf entity makes a Linux VRF device named for its id with the
  table id the driver numbered the VPP table with (linux-cp maps
  kernel table N to VPP table N). The numbering skips the kernel's 253
  to 255, and a new VPP life takes the table the kernel's VRF device
  already has, since the device outlives VPP.
- An id longer than the 15 bytes Linux gives a device's name keeps
  its device apart (ADR 0152, `kernelnet.VrfDevice`): the device is
  `_vrf<table>` with the id as its alias, the listing of VRF devices
  is by VRF id, and the FRR driver names the VRF to FRR by the device
  and reports it by the id.
- The pair is made after the table binding and before the addresses
  and the admin state: lcp-sync copies to the tap only what changes on
  a paired interface. A pair added to an interface that already holds
  addresses removes and re-adds them. VPP 26.06 builds the TAP driver
  as its own plugin (`tap_plugin.so`, loaded with linux-cp), and its
  `lcp_itf_pair_get_v2` answers a dump of every pair with the v0
  reply, so adoption uses `lcp_itf_pair_get` with the EAGAIN cursor.
  All three were found on the first lab deploy.
- ping stays loaded beside linux-cp, against lcp.rst's advice: the
  subscribers' circuits are never mirrored and VPP answers their
  gateway pings (tests/09). The ARP, ND and IGMP plugins are off by
  the startup conf's default.

The routing driver (`internal/routing`, the selector, `-routing
none|mock|frr`; `internal/routing/frr`) sits behind `agent.Routing`:

- The agent dispatches routing-class entities to it and the rest to
  the dataplane; an Srg's prefixes follow the Srg the dataplane took,
  and before every commit the agent hands it the operational state of
  each group from the dataplane. Entity calls store; the commit is
  once per Apply, per sync end, per restore and per group change. A
  routing entity's EntityStatus waits for the commit, and a failed
  commit leaves the batch in error and pending for the retry tick.
  Nothing is committed before the first dataplane epoch, so an agent
  restart never renders a file without the groups' state and
  withdraws the prefixes.
- The renderer writes every line as FRR's running-config prints it
  (sequences, the static's tag before its distance, interface-mode
  OSPF only, community lists with seq), so frr-reload's delta is
  empty for an unchanged configuration. Golden files:
  `internal/routing/frr/testdata` (lab.conf, backup.conf, igp.conf).
- Per prefix: `network P route-map <tag>` in the BGP process of its
  VRF under the state in force (active tag; backup tag when
  `advertise_when_backup`, none otherwise; none while the dataplane
  has not reported the group), a plain network for an empty tag, and
  `ip route P blackhole` in every state. A family a prefix needs is
  rendered whatever the state, so a flip changes network lines only.
- A commit whose only change is a prefix's tag runs the new network
  lines over vtysh in one session and writes the file, no reload; any
  other change is `frr-reload.py --test` then `--reload` on a
  candidate file, renamed over `/etc/frr/frr.conf` once FRR took it.
- `no bgp default ipv4-unicast` with per-family activation of the
  peers that list the family; graceful restart and BFD only when the
  entity asks; sending communities is FRR's default, a narrower
  choice is the negation of the other kinds.
- Refused at apply with the reason: a VPN or EVPN family (suite 25),
  an interface or VRF id that cannot name a device, redistributing a
  protocol into itself, an LDP transport interface (suite 25).
- Prefix conditions (RT-14): 0x8 a prefix that does not parse, 0x9 no
  BGP process for the prefix's instance on this UP, 0xA and 0xB a tag
  naming no RoutePolicy; the group's SrgStatus is CONDITION_ERROR
  with the detail, reported on change.
- Network instance status (RT-13): the driver watches the kernel RIB
  of the namespace over netlink; an instance with a BGP or OSPF
  process is connected while its table (main for the default
  instance, the VRF device's otherwise) holds a route whose protocol
  is above RTPROT_STATIC (linux-cp's own dynamic line), reported in
  NetworkInstanceStatus on the edge.
- Capabilities: the Hello's `routing_protocols` is what `show daemons`
  lists. The driver re-reads it every 5 s while Run watches the RIB
  and calls back on its first read and on every change (a read that
  fails is no change, so a vtysh timeout never re-associates); the agent
  re-associates when the stack answers for a protocol its Hello left
  out, as for a dataplane change, so a Hello sent while watchfrr
  restarted a daemon does not keep that UP's routing refused (tests/12,
  the CP restart landing during the bgpd kill). A protocol lost since
  the Hello is no reason: re-associating while bgpd restarts reloads
  FRR mid-restart and breaks graceful restart (tests/12's GR case). The mock stack advertises all six (its
  `demo-daemons` setting toggles BGP for scripts/cmd-runs.sh) and the
  mock dataplane none.
- On-demand show (point 8): `RoutingShowQuery` and `RoutingShowReply`
  on the SCi (contract v0.3, additive); the CP's `RoutingShow` waits
  for the reply by id; gNMI serves it on the `osvbng-show` origin, one
  element naming the show with `user-plane` and `network-instance`
  keys: `osvbng-show:/bgp-summary[user-plane=up-lab-1]`, `bgp-neighbors`,
  `ospf-neighbors`, `ospfv3-neighbors` (ADR 0059 point 6). The value
  is vtysh's JSON, interpreted by nobody.

Epoch (point 10): a new VPP life recreates the pairs from the
mirror's re-apply; the agent's commit after the restore renders what
FRR already holds and runs nothing. tests/02's VPP-kill cases (CP up
and CP down) assert the core's routes back in the UP's VPP table, the
pool back at the core and zebra's and bgpd's pids unchanged (#175);
zebra's re-install held, the bounded fallback was not needed.

Two defects the FRR core lab found on its first run (#175), fixed in
the same session:

- VPP's binary API socket reader (`vl_socket_read_ready`) drops a
  client's registration on a zero-byte read only when errno is not
  EAGAIN, and a zero read leaves errno alone; with linux-nl reading
  netlink in the main loop errno is EAGAIN nearly always, so the
  agent's connect-and-close liveness probe of the API socket left VPP's
  main thread spinning on the closed descriptor the moment OSPF came
  up (CLI, API and punt dead on both members). osvbng-vpp
  `patches/0001-socket-api-eof-closes-client.patch` ends the
  registration on a zero read whatever errno holds; upstream master has
  the same code and the patch is to be proposed there. An agent restart
  closes its API connection the same way, so the recovery suite's agent
  kill depended on the same luck.
- A new VPP never learned what the kernel already held (osvbng #585's
  report, in 1.0.0 too). linux-cp mirrors the kernel from change
  notifications alone. Most routes come back by themselves after a VPP
  restart: they ran through taps that died with VPP, and FRR installs
  them again. A route through a device VPP does not own survives in
  the kernel and is never announced again: the per-VRF VPN label
  (`80 dev cust proto bgp`, patch 0005) and a route leaked between
  VRFs, both through the VRF device. Every labelled packet for the
  VRF was dropped until bgpd restarted. osvbng-vpp
  `patches/0011-linux-cp-kernel-resync-on-request.patch` adds the API
  message `lcp_kernel_resync`, which starts linux-cp's own
  synchronization (the one it runs after a netlink socket error: a
  dump of each kind, the missing added, the stale swept). The agent
  sends it through `Dataplane.ResyncKernelRoutes` once a new dataplane
  life is restored, never on an adoption. After the restore and not at
  the socket's opening: a label read before its VRF's tables exist is
  installed on a drop, and a pair made during a synchronization can
  lose its link state (VyOS T9481). VyOS carries the same trigger as
  `lcp resync`. Session routes never had the gap: they are the session
  plugins' own, replayed from the agent's mirror (ADR 0022). Proven by
  tests/25 "A Restarted VPP Holds The VPN Labels Again And Forwards
  For The VRF"; tests/20 runs with it on every VPP kill.
- The af_packet port's MTU was VPP's 9000 default, not the link's, and
  the mirror tap inherited it, so OSPF stuck in ExStart against the
  core's 1500 (DBD MTU check). Decided (Brandon, 2026-10-23): the
  driver gives a host port the kernel interface's MTU at creation and
  fails the epoch when it cannot read it (vbng #187,
  `createHostPort`); a port entity `mtu` leaf overrides it when
  DataplanePort programming lands (the deferred item of ADR 0034 and
  0036). The lab configs set nothing; the suites prove the default.

The framed routes of a session (RADIUS Framed-Route and
Framed-IPv6-Route; ADR 0038 point 4 and its amendment of 2026-11-11,
vbng #369; research/framed-route.md) are not this component's: they
ride the session entity and are installed by the session plugins to
the session's DPO. What is this component's is the cover rule's other
half: the advertised aggregate a static block is carved from is a pool
bound to the group that no profile or Accept selects, projected as an
SrgPrefix like any pool, so the core attracts the block to the active
member under the aggregate and the /26 itself is never announced
(tests/13 "The Core Routes The Framed Prefix Under The Advertised
Aggregate"). The CP refuses an admission whose route lies under no such
prefix in the session's instance; design/pppoe-and-radius.md "Framed
routes" has the pieces.

## Tracking and independent action (#176, ADR 0038 point 9)

The port's link is a driver fact. This driver's ports are af_packet
interfaces over kernel interfaces, and VPP's link flag on such an
interface is its admin state (af_packet's device.c sets LINK_UP from
admin up and never reads the carrier), so neither VPP's interface
events nor a bng_srg hook on them can see a host port's cable or, in
the lab, the bridge port set down; the kernel's IFF_RUNNING on the
interface under the port is the truth (RFC 2863 operational up: a
veth whose peer is down, a bridge port set down and a pulled cable all
clear it). `links.go` reads it when a host port is established
(created or adopted; a port whose link cannot be read fails the epoch)
and follows it over netlink for the life of the attachment
(`kernelnet.WatchLinks`, in the agent's own namespace, where af_packet
opened the ports). A port with no kernel interface under it (the
static Parents stand-in) has no link source: it is not reported and a
group that must track it is refused with the reason (rule 8a). A port
VPP owns outright (a DPDK device) takes its link from VPP's interface
events the day such a port exists; the driver's link table is where
that second source lands, and nothing above the driver changes.
bng_srg is unchanged by this issue: the group follows the port through
the same `set_state` a CP-managed switchover makes, and the osvbng-vpp
pin does not move.

`decide` in `srg.go` is the one place a group's operational state
comes from, for the apply and for a link event alike:

- TRACK_LOGICAL_PORT: active while the tracked port's link is up,
  backup otherwise, reported Up-active or Up-backup (6.9.18 values 3
  and 4: CONDITION_UP with the operational state). The CP requests it
  of every member at once (4.5.47.3 steps 1 and 5; the switchover
  order is the CP's and does not apply) and the verifier refuses more
  than one logical port per member (6.7.6; R-140 keeps several for the
  CP-driven switchover). The access network must bring up one member's
  port at a time (6.7.6: the members are assumed linked by an
  active-backup connection on the access side); with both ports up
  both members are active, which the lab shows in its up-then-down
  order and the YANG description states. A port with no link source
  cannot be tracked.
- ACTIVE: active while every tagged port's link is up. A tagged port
  down holds the group backup on the member's own decision (4.4.7
  second paragraph, RT-7), reported Down with the port named (6.9.18
  value 1, the new CONDITION_DOWN) until the link returns or the CP
  asks BACKUP; with the request unchanged the member is active again
  when the link returns. With several tagged ports any one down is the
  group unservable here: the group is the unit of switchover (4.4.3).
- BACKUP: backup; its port moves nothing but the port status.

Where the event lands (`portLinkChanged`): the port callback first, so
the CP hears the port status before anything follows (R-35, R-117;
4.4.7 has the member notify the CP before it acts), then `followPort`
transitions every group on the port through `setActive`, the same
three steps a CP-managed switchover takes: bng_srg's flag (the virtual
MAC and the responder; a backup drops a pacing announce, ADR 0037
point 5), the ADR 0037 announce on an activation, and the echo rule's
gate on the group's ports (ADR 0032 point 8; the ADR 0035 PPPoE
announce fires when the gate opens). The agent's group callback asks
for the report before it commits the routing stack, so the report
precedes the withdraw or the in-place flip (RT-7); the prefix goes
under the decided state's policy exactly as under a requested one. A
transition the dataplane refused leaves the group where it was,
reported CONDITION_ERROR with the reason until the mirror's next apply
converges it. A group adopted from a live VPP whose request the mirror
has not re-applied yet is left alone by a link event. One mutex
(`groupMu`) serializes the writers of group state: the agent's apply
and delete, the circuit paths' membership refresh and the link watch.

The CP's half is `promote-on-port-down` (default true), acted on by
the access package's Promoter from the bus topic `TopicUpStatus`,
which the SCi server publishes on every StatusReport: when a report
from the group's `active-member` names a logical port of the group
down, and another member's last report names every one of its ports in
the group up, the Promoter commits `active-member` to that member as a
generation of its own (principal `cp:access`, frontend `cp`, the
message naming the group, the member promoted, the member that
reported and its ports), and the sci-render reconciler runs the
4.5.47.2 switchover from it. The change is configuration: it survives
CP failover with the rest of the tree, the history shows who moved the
group and why, and it does not revert when the port returns (v0
preempted on recovery, research/routing.md v0 defect 3). A report
without ports says nothing about the link, nobody is promoted on a
guess (a member whose ports are not reported up is not a candidate),
the leaf cleared leaves the decision to the operator, and under
track-logical-port the Promoter stays out. The StatusReport's ports
are the driver's link table (`PortStatuses`, `StatusReport.ports`,
R-35), rendered on the CP's "up status" line as `ports="access0=up
core0=up"` beside the groups.

What the lab proves (tests/03, with advertise-when-backup off from the
earlier case so a withdraw is complete): with the leaf cleared, up1's
bridge port down makes up1 report `access0=down` and `BACKUP/DOWN`,
bng_srg holds the group backup, the pool leaves the core and the CP
commits nothing; the port back, up1 is active by itself, announces and
advertises again. With the leaf set, the same failure has up1's port
report (`access0=down`, the one the Promoter acts on) and up1's own
flip logged before the CP's `promoted on port down` line, with the
`BACKUP/DOWN` report following the flip; the switchover runs to up2
(best path, upstream and downstream on up2) and up1's port returning
changes nothing. Under
track-logical-port, with up1's port down and up2's up, up2 finds
itself active and up1 Up-backup; the bridge ports swapped down then
up and up then down move the group to the member whose port is up,
with the core's best path and the traffic following and the CP
committing and promoting nothing.

## The lab (#175)

The core router is `quay.io/frrouting/frr` at the release
`docker/Dockerfile.up` pins (10.7.1; Docker Hub's `frrouting/frr`
stopped at 8.4.1), pulled by `tests/build-images.sh`, started by
`tests/lib/frr-core.sh` with a suite's `config/core/frr.conf` and the
shared `tests/lib/frr-core-daemons`. Its observations are
`tests/frr.robot` (vtysh JSON: peer state, OSPF neighbors, BGP paths
with peer, local preference and best flag, RIB entries); the UP's are
`Vtysh On UP`, `UP RIB`, `UP BGP`, `UP FIB` and `FRR Reload Delta
Should Be Empty` in `tests/osvbng.robot`. The one-UP topologies (01, 02,
06-dhcpv4-client, 13-routing-policy) and the two-UP ones (03, 10, 12,
13-radius-switchover) peer iBGP from per-UP /32 loopbacks to the
core's loopback with OSPF point-to-point MD5 on the uplinks (hello 1 s,
dead 4 s); 05 peers iBGP over the links in each VRF; 13-routing-policy
peers eBGP. The switchover budget asserted in 03, 10 and
13-radius-switchover is 2 s from the group reading active on the new
member to the core's best path and the downstream counted there
(measured 0.07 to 0.1 s), with at most a second of loss either way per
session; `frr-reload --test` is asserted empty on both members after
every flip. The show on the `osvbng-show` origin is read once over gNMI
in tests/12 (`tests/lib/show-cp.sh`).

## MPLS, LDP and L3VPN (ADR 0057, vbng #399)

The core interface carries MPLS, LDP distributes the transport labels
and a VRF's BGP instance exports its routes to the VPN family, so a
member is a provider edge (research/mpls-l3vpn.md, ADR 0057). Nothing
about the subscriber prefix changes: ADR 0038 points 5 and 6 hold in
the VPN family because the export copies the unicast route's
attributes (rfc4760 3 carries LOCAL_PREF in iBGP).

The contract (routing.proto, interfaces.proto, capability.proto):

- `CoreInterface.mpls_enabled` is real: the VPP driver enables MPLS on
  the interface with `sw_interface_set_mpls_enable`, one call per
  change (rule 12); at the first such interface of a dataplane life it
  creates VPP's default MPLS table (`mpls_table_add_del`, which VPP
  never creates on demand and without which the enable is refused with
  "No such FIB"; read at adoption, so a re-assert makes no call) and
  writes `/proc/sys/net/mpls/platform_labels` to 1048575 in the
  dataplane namespace, refusing the interface by name when either
  fails (MPLS-20); and it leaves the
  tap's `input` sysctl to linux-cp's MPLS sync under lcp-sync.
- `BgpAddressFamily` gains `route_distinguisher`,
  `import_route_targets` and `export_route_targets` (rfc4364 4.1,
  4.3.1). The renderer writes `rd vpn export`, `rt vpn import`, `rt
  vpn export`, `label vpn export auto`, `export vpn` when the RD and
  an export target are set and `import vpn` when an import target is.
- `AddressFamily` IPV4_VPN and IPV6_VPN are placed on the default
  instance's peer groups and neighbours (`address-family ipv4 vpn`,
  `neighbor X activate`, rfc4760 8); the renderer's family loop covers
  the four families in FRR's order.
- `LdpInstance` is placed, one per UP the LDP process lists, from the
  tree below; `renderLdp` is the shape.
- `Capabilities.mpls`: set by the VPP driver when its namespace holds
  a writable `platform_labels`; the netinst reconciler refuses an
  `mpls-enabled` interface on a UP without it by name, the routing
  reconciler an LDP process the same way (an LDP process also needs
  the LDP routing protocol, as before).

The YANG:

```
network-instances/network-instance[name]
  interfaces/interface[id]/config
    + mpls-enabled (default false)               osvbng-network-instances
  protocols/protocol[identifier=BGP]
    bgp/address-families/address-family[afi-safi]/config
      + route-distinguisher, import-route-target*, export-route-target*
    bgp/peer-groups and neighbors: afi-safi may be IPV4_VPN, IPV6_VPN
  protocols/protocol[identifier=LDP]               osvbng-routing
    ldp
      user-planes/user-plane[user-plane]/config:
        user-plane, router-id, ipv4-transport-interface, ipv6-transport-interface
      global/config: ordered-control, dual-stack-prefer-ipv4,
                     hello-holdtime, hello-interval
      address-families/address-family[afi-safi]
        config: afi-safi (IPV4_UNICAST, IPV6_UNICAST)
        interfaces/interface[id]/config: id
      neighbors/neighbor[address]/config: address, password, session-holdtime
```

Verifiers: LDP sits on the DEFAULT_INSTANCE only (ldpd has no VRF);
every LDP interface is an uplink of the instance whose UP the process
lists and carries `mpls-enabled`; a transport interface is a loopback
or uplink of the same UP; either unicast family of a VRF may carry a
`route-distinguisher`, the same value as the other's or another, with
nothing relating the two (rfc4659 2, V6VPN-2; the ADR 0057 amendment
for vbng #403 closed point 3's refusal); the VPN families are legal on
the default instance's peers only; a neighbor activating IPV6_VPN, by
itself or by its group, sources from an interface carrying an IPv6
address (bgpd computes the session's IPv6 next hop from the
update-source and sends Cease for the whole session without one,
bgp_packet.c 2229 to 2243; that address is the VPN-IPv6 next hop,
rfc4659 3.2.1.1); an import or export target without a route
distinguisher is refused (FRR exports nothing without the RD). Impact classes: the LDP
router-id recreates the process on that UP (entity-disruptive naming
the instance and the UP); everything else applies in place.

The UP: the egress VPN label is a kernel MPLS route whose next hop is
the VRF device (`80 dev cust proto bgp`, measured on FRR 10.7.1),
which linux-cp drops since it resolves next hops to paired interfaces
only. bgpd allocates one such label per address family (`81 dev
cust` for the IPv6 family) in the same shape, and the kernel reads
the payload's family per packet from the IP version nibble when it
pops; a VPP label carries one payload protocol. osvbng-vpp's patch 0005
therefore makes such a route the end-of-stack entry on an exclusive
path carrying a DPO of the plugin's own (`lcp_mpls_vrf.c`, the ADR
0057 amendment for vbng #403): its node, `linux-cp-mpls-vrf-demux`,
reads the version nibble of the popped packet and hands it to VPP's
own ip4 or ip6 pipe-mode disposition over a lookup in the VRF's VPP
table of that family (`lcp_router_table_k2f`, the mapping the IP
routes use; both tables exist for every VRF the driver makes), a drop
with its own counter for a payload that is neither (rfc3032 2.2,
V6VPN-7, V6VPN-8), per-family counters beside it. The VRF links are
learned from the link messages (`rtnl_link_is_vrf`,
`rtnl_link_vrf_get_tableid`) or asked of the kernel once. The demux
is one graph dispatch per labelled packet into a VRF; tests/25 reads
its Clocks/Packet from `show runtime` beside the dispositions it
feeds (the numbers below). The ingress side needed no change in
either family: bgpd's imported VPN route lands in the VRF table as an
IP route with `encap mpls <vpn>/<transport>` on a paired next hop,
which linux-cp already turns into the path's label stack. The
transport for VPN-IPv6 is an IPv6 LSP (rfc4659 3.2.1.1, 4; the second
ADR 0057 amendment for vbng #403): the VPN-IPv6 next hop is the
member's IPv6 loopback, the update-source of the core session, and
LDP's IPv6 family (rfc7552) distributes the labels to the loopbacks
over the same TCPv4 session as the IPv4 FECs (`dual-stack-prefer-
ipv4`). The IPv4-mapped form of 3.2.1.2 was measured and cannot
work through the mirror: the Linux kernel refuses an IPv6 route via
an IPv4 gateway (net/ipv6/route.c, "IPv6 does not support RTA_VIA
attribute"), so zebra's install of the imported VPN-IPv6 route fails
and linux-cp never sees it; bgpd's `--v6-with-v4-nexthops` only lets
the session up. `mpls.api` joins the binapi allowlist for the enable
and the interface dump (adoption reads what is enabled).

The renderer waits for the VRF device. bgpd creates a `router bgp
vrf X` it is handed before zebra has told it of X's kernel device and
binds the instance later; a VPN label it asks the label pool for in
between carries the VRF id unknown, the pool's callback cannot find
the instance by that id, releases the label and drops the request
(bgp_labelpool.c `lp_cbq_docallback`, FRR 10.7.1), and a family with
no later route event never asks again: tests/25 lost the IPv4 pool's
export in one run of four when the routing batch reached the UP
before the Vrf entity's. The FRR driver therefore renders nothing of
a VRF whose device the dataplane namespace does not hold
(`state.missingVrfs`, read from the namespace before every render:
the BGP, OSPF and OSPFv3 instances, the static routes and the placed
prefixes of that VRF are left out, logged as not rendered yet) and
stays dirty, so the batch that brings the device, the Vrf entity the
dataplane applies, commits again and renders it. The zebra to bgpd
announcement of a device that exists takes milliseconds against
frr-reload's start; nothing else is waited for.

MTU: a labelled packet is four bytes per label longer; a subscriber
at 1500 behind two labels needs a core link of at least 1508, the
uplink's `mtu` leaf. Not verified (ADR 0057 point 8).

The lab: tests/25-l3vpn, the two-UP group of tests/03 with a P router
between each member and the core PE so the member pushes a real
transport label (popped at the P: MPLS-5, MPLS-14), dual-stack IPoE
subscribers in VRF `customer-a` whose IPv4 pool, IPv6 pool and PD
pool ride the group, the blaster's network side in the PE's VRF in
both families, six flows per session both ways, a switchover both
ways with the PE's best paths following in both VPN families. The
IPv6 transport: IPv6 on the members' loopbacks and uplinks, the LDP
IPv6 family on the uplinks with the loopback as its transport
interface, and the loopbacks and links in OSPFv3 on the members, the
P and the PE (per-member static routes until #420; "OSPFv3 in the
network instance" below).

Measured in tests/25 "The Demux Node's Cost Is Read Beside The
Disposition's" (release build, 2026-11-16; the blaster's 30 pps give
one-packet vectors, so each number is a frame's fixed cost per node
and comparable only among the three, not a line-rate figure):

| Node | Clocks/Packet | Vectors |
| --- | --- | --- |
| linux-cp-mpls-vrf-demux | 655 | 116 |
| ip4-mpls-label-disposition-pipe | 975 | 39 |
| ip6-mpls-label-disposition-pipe | 458 | 82 |

The demux costs what one of VPP's own disposition nodes costs at
this vector size; a `make vpp-perf` run at full vectors is the number
rule 4 asks for and is open (handoff).

### Ledger mapping (MPLS rows, research/mpls-l3vpn.md)

| Row | Where | Test |
| --- | --- | --- |
| MPLS-1 | VPP's mpls nodes (the uniform TTL model), nothing of ours; the captures show it | tests/25 "Two Labels Leave The Active Member", "One Label Arrives From The P" |
| MPLS-2, MPLS-4 | VPP's mpls nodes (ttl_expired, no_label), nothing of ours | n/a: the layer below the driver |
| MPLS-3 | not exposed; the uplink `mtu` leaf | deferred, ADR 0057 point 8 |
| MPLS-5, MPLS-14 | ldpd and VPP's label push; the P pops | tests/25 "Two Labels Leave The Active Member", "One Label Arrives From The P", "The Members Import The PE's VRF Network" |
| MPLS-6, MPLS-7 | the per-UP transport address and the neighbor password in `LdpInstance`, `renderLdp` | TestRenderLdp, TestRenderIgpsGolden; tests/25 "LDP Sessions Are Operational On Both Members" |
| MPLS-8, MPLS-9 | ldpd | n/a |
| MPLS-10 | ldpd's downstream unsolicited mode | tests/25 "LDP Sessions Are Operational On Both Members" |
| MPLS-11, MPLS-12 | the `route-distinguisher` and route target leaves, `verifyVPN`, `vpnExportLines` | TestRenderVpnExport, TestRenderVpnExportLines, TestVerifyVpnLeaves; tests/25 "The Pool Is A VPN Route With The Instance's RD And RT" |
| MPLS-13 | the linux-cp patch's lookup path (osvbng-vpp 0005) | tests/25 "VPP Holds The VPN Label As A Lookup Into The VRF", "Traffic Flows Both Ways" |
| MPLS-15 | the member's loopback in the IGP (the operator's, as tests/12) | tests/25 "OSPF Adjacencies Form Across The Core", "The Members Hold The Transport Labels In VPP" |
| MPLS-16 | MPLS only on core interfaces; no circuit carries it | TestCoreInterfaceMplsEnabled |
| MPLS-17 | the VPN families activated on the default instance's peers, `familyOrder` | TestRenderVpnFamilies, TestRenderLabGolden; tests/25 "The VPN Family Is Established From Both Members" |
| MPLS-18, MPLS-19 | the pool's network line under the VRF's export, the group flip | tests/25 "The Pool Is A VPN Route With The Instance's RD And RT", "The Core PE Follows The Switchover To up2", "And Back To up1" |
| MPLS-20 | the driver's `platform_labels` write and the MPLS table, the refusals; linux-cp's sync | TestCoreInterfaceMplsEnabled, TestMplsRefusedWhenNotWritable, TestMplsFailures, TestAdoptClaimsMplsInterfaces; tests/25 "The Member's Namespace Holds The Label Table" |
| ADR 0057 point 7 (the gates) | `needsMpls` in netinst, `gate` in routing, `mplsAvailable` in the VPP driver | TestMplsGateRefusesAnInterfaceTheUPCannotHold, TestLdpNeedsTheMplsCapability, TestMplsRefusedWhenNotWritable |
| ADR 0057 point 3 as amended (the RD on either family) | `verifyVPN` | TestVerifyVpnLeaves (the IPv6 RD accepted, with the IPv4 family's value or another) |

### Ledger mapping (V6VPN rows, research/vpnv6.md)

| Row | Where | Test |
| --- | --- | --- |
| V6VPN-1 | `vpnExportLines` per family (`label vpn export auto`, the RD and targets under `address-family ipv6 unicast`), bgpd's VPN-IPv6 NLRI | TestRenderVpnExport, TestRenderLabGolden; tests/25 "The IPv6 Pools Are VPN-IPv6 Routes With The IPv6 Loopback Next Hop" |
| V6VPN-2 | the `route-distinguisher` leaf per family, `verifyVPN` relating nothing | TestVerifyVpnLeaves, TestRenderLabGolden (a VRF with a different RD per family); tests/25 (the same RD in both) |
| V6VPN-3 | n/a: IPv4 transport is not taken; the kernel holds no IPv6 route via an IPv4 gateway, so the mapped next hop could never reach the mirror (measured 2026-11-16) | - |
| V6VPN-4 | the IPV6_VPN family on the default instance's peers, `familyOrder`; the update-source's IPv6 address, `verifyBGP` | TestRenderVpnFamilies, TestRenderLabGolden, TestVerifyVpnLeaves; tests/25 "The VPN Families Are Established From Both Members" |
| V6VPN-5, V6VPN-6, V6VPN-12 | bgpd and the IPv6 LSP by LDP's IPv6 family (`renderLdp`, `dual-stack-prefer-ipv4`); the per-member static to the PE's IPv6 loopback; linux-cp's mirror of the labelled IPv6 route | TestRenderLdp, TestRenderIgpsGolden; tests/25 "The Members Hold The IPv6 Transport Labels In VPP", "The Members Import The PE's VRF Networks", "Traffic Flows Both Ways In Both Families" |
| V6VPN-11 | bgpd's next hop self from the update-source's IPv6 address; nothing rendered | tests/25 "The IPv6 Pools Are VPN-IPv6 Routes With The IPv6 Loopback Next Hop", "The Core PE Follows The Switchover To up2" |
| V6VPN-7, V6VPN-8 | the demux DPO and node of osvbng-vpp 0005 (`lcp_mpls_vrf.c`): the nibble, the two children, the drop with its counter | tests/25 "VPP Holds Each VPN Label As A Demux Into Both Families' Tables", "The Demux Counts Both Families And Drops Nothing" |
| V6VPN-9 | bgpd advertises what the VRF's unicast RIB holds; the pools are global unicast prefixes | n/a: no link-local prefix exists to export |
| V6VPN-10 | the demux's ip6 child: VPP's ip6 disposition over the lookup in the VRF's IPv6 table | tests/25 "VPP Holds Each VPN Label As A Demux Into Both Families' Tables", "Traffic Flows Both Ways In Both Families" |

## VRF route leaking through the VPN RIB (ADR 0058, vbng #416)

A VRF reaches the default instance and another VRF on the same
member, and is reached from them, by the leak bgpd performs through
the VPN RIB whenever two instances export and import matching route
targets (rfc4364 4.3.1, 4.3.6; research/vrf-leaking.md, LEAK-1 to
LEAK-12). Nothing new is modelled: the three leaves ADR 0057 point 1
gave a VRF's family, `route-distinguisher`, `import-route-target` and
`export-route-target`, are legal on any instance's unicast family, the
default instance's included (ADR 0058 point 1). The shortcut `import
vrf` is never rendered: it cannot coexist with a VRF's L3VPN export
and its derived RD and RT are node-local (measured, LEAK-7).

The shapes, each one the same leaves:

- Two VRFs leaking into each other: each imports the other's export
  target.
- A VRF reached from the default instance: the default instance
  imports the VRF's export target, with no RD (an import needs the
  target alone, LEAK-6). The VRF's pools, exported to the core PE by
  ADR 0057 point 1 already, land in the default instance's RIB and go
  to its unicast peers with the group policy's local preference
  (LEAK-11). The same target imports what the core's VPN peers
  advertise under it, and a reflector hands each member the other's
  export: the backup member, whose VRF exports no network line while
  backup, holds the pool as the active's labelled route and would
  re-advertise it in unicast with the active's preference (LEAK-13,
  found on the lab). The operator's export policy on the core peers'
  unicast families therefore denies the routes whose source is the
  default instance by the `match-source-network-instance` condition
  (bgpd's `match source-vrf`, a leaked route's source instance, the
  default instance named `default` whatever the tree calls it, a
  route that was not leaked matching nothing; the ADR 0058 amendment
  of 2026-11-16): a local leak passes, a remote import stays home, and
  the PE holds each pool from the active member alone.
- A VRF reaching the default instance: the default instance exports,
  `route-distinguisher` and `export-route-target` on its family, and
  the VRF imports that target. Whatever the default instance's BGP RIB
  holds for the family is leaked: a default route from the core, or a
  member's own default (the per-UP static of the list keyed by
  user-plane since #403, or the IGP's) brought in by the family's
  `redistribute` leaf. The leaked copy keeps weight 32768 and its
  local origin, so each member's VRF leaves by that member's own
  default even when a reflector delivers the other member's (LEAK-12);
  no static-into-another-instance leaf exists (ADR 0058 point 3).

Verifiers (`verifyVPN`): an `export-route-target` needs the
`route-distinguisher` on the same family (bgpd exports nothing without
it); an `import-route-target` alone is legal; the default instance is
admitted on the same terms as a VRF (ADR 0058 point 2, LEAK-6). The
VPN families stay on the default instance's peers alone.

The renderer (`vpnExportLines`): an import-only family writes `rt vpn
import` and `import vpn` and no `rd vpn export`; the default instance
writes its export without `label vpn export auto`, so its routes reach
the VPN peers under its RD with implicit null, label 3, and a remote
VRF importing that target installs a plain route via the member over
the transport LSP (measured over LDP, LEAK-10): the member's default
table receives IP, and no `<label> dev lo` route that the mirror could
not resolve is ever installed (ADR 0058 point 4).

The UP: a leaked route of a `network` or redistributed source reaches
the importing table as a kernel route whose only output device is the
source VRF's device (`192.168.123.0/24 dev customer-a proto bgp`;
bgpd rewrites the next hop interface of such a route to the VRF's
loopback for the kernel's double lookup, bgp_mplsvpn.c
`vpn_leak_to_vrf_update_onevrf`), which linux-cp dropped with "no
paths". osvbng-vpp's patch 0005 gains the IP branch (ADR 0058 point 5,
LEAK-8): in `lcp_router_route_path_parse`, a next hop that resolves to
no VPP interface and names a VRF device (the record the label branch
keeps, or the kernel asked once; a device found to be no VRF is
remembered as such so routes via unpaired links cost one exchange per
device) becomes a `FIB_ROUTE_PATH_DEAG` path whose `frp_fib_index` is
the VRF's VPP table of the route's own family, VPP's `via
ip4-lookup-in-table`, one `lookup-ip4-dst` or `lookup-ip6-dst` node per
packet into the leaked table, where the session's host route is what
the second lookup finds; added and removed with the route as any path
is. A route leaked from the default instance keeps its own next hop on
a core interface, a paired interface the mirror resolves as it
resolves any route (LEAK-9).

Measured in tests/31 "The Lookup Node's Cost Is Read Beside The
Demux's" (release build, 2026-11-16; the blaster's rates keep the
vectors small, so each number is a frame's fixed cost per node and
comparable only with the others read the same way):

| Node | Clocks/Packet | Vectors |
| --- | --- | --- |
| lookup-ip4-dst | 576 | 160 |
| lookup-ip6-dst | 484 | 298 |

The second lookup costs what the demux of ADR 0057 costs at this
vector size (655, tests/25); the demux itself does not run on the
active member of tests/31, whose VRFs receive nothing labelled while
active.

The lab: tests/31-vrf-leaking, tests/25's shape (the two-UP group, the
P, the PE, LDP, the VPN families) with the blaster's network side in
the PE's default instance, the PE advertising a default route in
unicast and reflecting the unicast and VPN families between the
members and the P (the P forwards the leaked pools unlabelled, so it
holds them as a reflector client). VRF customer-a with dual-stack
IPoE subscribers, exported to the PE with RD and target 65000:100 and
imported by the default instance; the default instance exporting with
RD and target 65000:1, imported by customer-a; VRF customer-b with its
own subscribers, exporting 65000:101, importing 65000:100 and imported
by customer-a alone; the core peer group's unicast families carrying
the `core-unicast-out` policy that denies routes from the default
instance; each member's own default routes as per-UP statics to its P
link, redistributed; and, since a member now imports the other's
VPN-IPv6 export, a per-UP static to the other member's IPv6 loopback
beside the one to the PE's (a VPN route's next hop must resolve over
a labelled path, and an IPv6 loopback reached only by the default
route is no LSP: the second run lost the IPv6 pools between the
members until the statics were added). Proved: the leaked pools via the VRF device in the active
member's kernel and as lookups in VPP, both families, and on the
backup as the active's labelled export through the reflector; the
VRF's default via the core interface and each member's own; the two
VRFs holding each other's pools; the default instance holding nothing
of customer-b and customer-b no default route; the PE seeing label 3
on the default instance's export and no `dev lo` label on the members;
the PE's one unicast path for every pool the active member's with the
policy's preference; flows both ways in both families between
customer-a's subscribers and the internet, none for customer-b's; a
customer-b subscriber's packets reaching a customer-a session on the
access port in both families (the blaster sends the streams but
verifies a raw stream on its own session's MAC alone); the switchover
both ways with the PE's unicast and VPN paths following, the leak
moving with the network line and each member's VRF keeping its own
default; the reload delta empty after each. tests/25 is unchanged, the
pure L3VPN control.

### Ledger mapping (LEAK rows, research/vrf-leaking.md)

| Row | Where | Test |
| --- | --- | --- |
| LEAK-1 | the import and export target leaf-lists on any instance's family, `verifyVPN`, `vpnExportLines` | TestVerifyVpnLeaves, TestRenderVpnExportLines; tests/31 "The Pools Of customer-a Leak Into The Active Member's Default Instance Via The VRF Device" |
| LEAK-2 | n/a: bgpd's `bgp retain route-target all` | - |
| LEAK-3 | the same leaves between two VRFs; the mirror | tests/31 "customer-a And customer-b Leak Into Each Other", "A customer-b Subscriber Reaches A customer-a Subscriber Across The VRFs" |
| LEAK-4, LEAK-5 | the operator's target assignment; nothing rendered beyond the leaves | tests/31 "The Default Instance Holds Nothing Of customer-b And customer-b No Default Route", "customer-b's Sessions Reach No Network Side" |
| LEAK-6 | `verifyVPN` (an export target needs the RD, an import does not), `vpnExportLines` (import-only without `rd vpn export`) | TestVerifyVpnLeaves, TestRenderVpnExportLines; tests/31 "Configuration Commits Over gNMI" |
| LEAK-7 | no `import vrf` leaf or line | TestRenderVpnExportLines (the explicit lines alone); tests/31 "The Rendered Configuration Is What FRR Runs" |
| LEAK-8 | osvbng-vpp patch 0005's IP branch (`lcp_router_route_path_parse`, the DEAG path) | tests/31 "VPP Holds The Leaked Pools As Lookups Into The VRF's Tables", "Traffic Flows Both Ways In Both Families Between customer-a And The Internet" |
| LEAK-9 | nothing of ours: the leaked route's next hop is on a paired interface | tests/31 "The Default Instance's Routes Leak Into customer-a Via The Core Interface" |
| LEAK-10 | `vpnExportLines` (no label line on the default instance) | TestRenderVpnExportLines; tests/31 "The PE Sees The Default Instance's Export As Implicit Null" |
| LEAK-11 | the pool's network line and the group flip (ADR 0038 points 5 and 6), copied by the leak | tests/31 "The PE Routes Pool A To The Active Member With The Active Policy", "The Backup Member's Default Instance Reaches The Pools Through The Active", "The PE Follows The Switchover To up2", "And Back To up1" |
| LEAK-12 | the member's own default redistributed (the operator's `redistribute` leaf); bgpd's weight and local route check | tests/31 "Each Member's VRF Leaves By Its Own Default", "The PE Follows The Switchover To up2" |
| LEAK-13 | the `match-source-network-instance` condition (osvbng-routing-policy, `RoutePolicyStatement.match_source_network_instance`, `renderRouteMap`'s `match source-vrf`, the default instance named `default` by the projection), the operator's export policy on the core peers' unicast families | TestPolicySourceInstanceIsNamedForBgpd, TestRenderLabGolden, TestVerifiersRefuse (an unknown instance); tests/31 "The PE Routes Pool A To The Active Member With The Active Policy" (one path), "The PE Follows The Switchover To up2", "And Back To up1" |

## OSPFv3 in the network instance (ADR 0059, vbng #420)

The problem: the IPv6 transport of the label switched core had no
IGP, so every IPv6 loopback a member must reach (the PE's, and the
other member's, since a VPN route's next hop resolves over a labelled
path only) was a per-UP static route, two in tests/25 and four in
tests/31, one more per member for every router a core adds.

The shape (research/ospfv3.md, ADR 0059): a second protocol
identifier OSPFV3 with its own `ospfv3` container of the OSPF
container's shape, reusing the OSPF groupings where rfc5340 inherits
rfc2328 (the process knobs, the interface timers, network type,
passive, cost, bfd, mtu-ignore, priority) and differing where it
differs: no default metric (ospf6d has none), an area with its id
alone (rfc5340 2.6 removed authentication from the area and interface
data structures) and an interface carrying the rfc7166 trailer's
manual key (`authentication-key-id` 1 to 65535, `authentication-hash`
defaulting to HMAC_SHA_256, the MUST of rfc7166 4.1, and the sensitive
`authentication-key`; the verifier refuses one without the other). The
Instance ID is not modeled (every interface is instance 0, rfc5340
4.1.2's default); the keychain form and IPsec are not offered.

The projection is OSPF's: `ospf6Entity` renders one `Ospf6Instance`
per UP the process lists with that UP's router id and the interfaces
present there (an uplink on its own UP, a loopback placed on every
UP), the hash in the stack's spelling (`hmac-sha-256`); the gate
refuses a UP whose capabilities lack OSPFV3 by name; the renderer
prints `router ospf6 [vrf X]` and the `ipv6 ospf6` interface lines
(igp.conf golden), whose order frr-reload reads as an empty delta
against ospf6d's running configuration (measured). OSPFV3 is admitted
on any instance as OSPF is; the labs prove the default instance.

The driver's clear (ADR 0059 point 5, OSPF6-13): ospfd and ospf6d
keep the old router id after a reload and print "run the clear ...
process command" (ospf6d/ospf6_top.c 820, ospfd/ospf_vty.c 267), so
an OSPFv2 router-id change never took effect on a UP before #420. The
FRR driver remembers the router id of every OSPF and OSPFv3 process it
last reloaded (`appliedRouterIDs`) and, after a reload that changed
one, runs `clear ip ospf [vrf X] process` or `clear ipv6 ospf6 [vrf X]
process` for that process alone; a process first seen in this agent
life is not cleared; a failed clear leaves `applied` as it was, so the
next commit reloads again (an empty delta) and clears again. The clear
drops the process's adjacencies, which is what the entity-disruptive
class the CP already assigned the change promised the operator.

The show: `KIND_OSPFV3_NEIGHBORS` on the contract (`show ipv6 ospf6
[vrf X] neighbor json`), `ospfv3-neighbors` on the gNMI show origin.

The labs: the P and the PE of tests/25 and tests/31 run OSPFv3 beside
OSPFv2 on every link (point-to-point, the trailer with hmac-sha-256 and
key id 1, hello 1 and dead 4) and passive loopbacks, the PE's blaster
side passive in tests/31; ospf6d joins `tests/lib/frr-core-daemons`.
The IPv6 loopback statics are gone from both CP configs and both
routers; tests/31's per-UP default routes stay (the member's default,
redistributed for the leak, ADR 0058 point 3). A member's route to a
far loopback is an OSPFv3 route via the P's link-local address on its
uplink (rfc5340 2.5, 4.8.2), which LDP's IPv6 family binds a label to
by that next hop and interface (rfc7552 7.2) and linux-cp mirrors as
any IPv6 next hop with an interface; a backup member's leaked pools
resolve to the same address, so the suites read the P's link-local
address from the lab (`Core Link Local Address`) instead of carrying
a link address. tests/25 also commits a new OSPFv3 router id on up1,
acknowledged entity-disruptive, and reads it on the P as a Full
neighbor, then puts it back.

### Ledger mapping (OSPF6 rows, research/ospfv3.md)

| Id | Where | Test |
| --- | --- | --- |
| OSPF6-1 | the `ospfv3` container: areas with interfaces, `ospf6Entity` per UP | TestRenderPlacesProtocolsPerUP; tests/25 "OSPFv3 Adjacencies Form Across The Core" |
| OSPF6-2 | `router-id` and the area `id` as dotted quads in the YANG; `state.apply` refusing a router id that is not one | TestApplyRefusals; tests/25 "A Router Id Change Takes Effect After The Driver Clears The Process" |
| OSPF6-3 | the lab's routes via the P's link-local address | tests/25 "OSPFv3 Adjacencies Form Across The Core"; tests/31 "OSPFv3 Adjacencies Form Across The Core" |
| OSPF6-5 | no area authentication leaf; the trailer per interface | TestRenderPlacesProtocolsPerUP (the loopback without a key, the uplink with one) |
| OSPF6-7 | `authentication-hash` defaulting to HMAC_SHA_256, rendered as hmac-sha-256 | TestRenderPlacesProtocolsPerUP; tests/25 "OSPFv3 Adjacencies Form Across The Core" (the P's key is hmac-sha-256) |
| OSPF6-9 | no instance-id leaf, every interface instance 0 | tests/25 "OSPFv3 Adjacencies Form Across The Core" (ospf6d's default on both ends) |
| OSPF6-10 | the per-interface hello and dead leaves | tests/25 "OSPFv3 Adjacencies Form Across The Core" (1 and 4 on both ends) |
| OSPF6-11 | the global `reference-bandwidth` leaf, unset in the labs | TestRenderIgpsGolden (auto-cost reference-bandwidth) |
| OSPF6-12 | LDP's IPv6 family over the OSPFv3 routes | tests/25 "The Members Hold The IPv6 Transport Labels In VPP" |
| OSPF6-13 | `clearChangedRouterIDs` | TestRouterIdChangeClearsTheProcess; tests/25 "A Router Id Change Takes Effect After The Driver Clears The Process" |
| OSPF6-14 | the interface `passive` leaf | tests/25 "OSPFv3 Adjacencies Form Across The Core" (the PE's /128 by its passive loopback) |
| OSPF6-15 | the members' loopbacks in OSPFv3, the statics gone | tests/25 "The IPv6 Pools Are VPN-IPv6 Routes With The IPv6 Loopback Next Hop", "The Core PE Follows The Switchover To up2"; tests/31 "The Backup Member's Default Instance Reaches The Pools Through The Active" |
| verifier | `verifyOSPFV3` | TestVerifiersRefuse (ospfv3 on no UP, unknown UP, interface elsewhere, a key without an id and an id without a key, an unknown policy) |
| gate | `gate` on `Entity_Ospf6Instance` | TestCapabilityGateRefusesAProtocolTheUPLacks |
| impact | `classify` | TestImpactClasses |
| show | `Driver.Show`, `cp.Shows` | TestShow |

## Subscriber routes for active/active (ADR 0118, osvbng #585)

The problem: a pair whose sessions land on either member (LNSes
behind load-balancing LACs, any active/active group) cannot serve a
subscriber whose address or routed block belongs to no pool of the
group, because nothing advertises it from the member that holds the
session. ADR 0118 hands the group's session routes to FRR as kernel
routes when the group asks for it, and leaves what is advertised to
the operator's policy. ADR 0117 supplies an FRR that reads a kernel
route's realm as its tag; osvbng-vpp patch 0010 keeps those routes out
of VPP's FIB (`skip-route-protocol`, rendered by `launch.go`).

### The YANG

`osvbng-access`, the resilience group's config, gains one leaf:

- `subscriber-routes` (boolean, default false): "Set, every session of
  the group hands its address, its IPv6 prefixes and its framed routes
  to the user planes' routing stack, covered by a prefix of the group
  or not, for the operator's policy to advertise (redistribute
  SUBSCRIBER in the network instance); a framed route outside the group's
  prefixes is accepted. Unset, nothing reaches the routing stack and
  an uncovered framed route is refused (ADR 0118)." Changing it is
  hitless: it changes only what the members hand their stack.

No verifier rule: any group may set it. A member whose routing stack
cannot hold subscriber routes refuses the Srg entity by name (below).

### The contract (v0.29, additive)

- `Srg.subscriber_routes` (bool): the leaf, projected with the group.
- `SubscriberAddressing.framed_route_tags` (map<string, uint32>):
  the route tag of a framed route, keyed by the route as it stands in
  `framed_routes`; absent for a route without one. The distance is not
  carried (FR-15).
- `Capabilities.subscriber_routes` (bool): the UP's routing stack
  takes subscriber routes. A UP without it refuses an Srg with
  `subscriber_routes` set, `APPLY_RESULT_UNSUPPORTED` with the reason,
  which the group's status shows.

### The CP

- RADIUS (`internal/cp/aaa/radius/accept.go`, `framedRoute`,
  `framedRoute6`): after the gateway, the metrics are read by the Cisco
  convention (FR-14): `tag N` is the tag, once, and every number is a
  metric, none of them used (the RFC examples' "1 2 -1 3 400" parses as
  before); any other token refuses the route by FR-3 (counted,
  skipped, the session still comes up). The parsed tag rides the
  AuthResult with its route.
- The pipeline's cover rule (`internal/cp/pipeline/framed.go`,
  `coverFramedRoutes`): skipped for a session whose group has
  `subscriber-routes` set (FR-13); the one-owner rule (FR-12) stays.
  The static address needs no change: it is served outside the pools
  today.
- The projection fills `framed_route_tags` next to `framed_routes`.

### The UP

- The agent (`internal/agent`): the `Routing` interface gains
  `SetSubscriberGroup(group, on)` (from the Srg's
  `subscriber_routes`), `SetSessionRoutes(session, group, routes)` and
  `WithdrawSubscriberRoutes()`. A route is a
  `contract.SubscriberRoute`, an instance, a prefix and a tag, derived
  by `contract.SubscriberRoutes` from any access protocol's session
  entity (the IPv4 /32, the IPv6 /128, the delegated prefix, the SLAAC
  /64 and the framed routes). The agent hands over one session at a
  time, after the dataplane accepted it and before it deletes it, so a
  full sync costs one entry per session and the batch's one commit
  realizes it (point 6); a session in a group without the setting
  leaves the stack clean, and its batch commits nothing. A new
  dataplane life calls `WithdrawSubscriberRoutes` before the restore,
  outside the commit gate, since an agent and a VPP restarted together
  find the last life's routes still in the kernel.
- `osvbng-routing` gains the redistribute source `SUBSCRIBER`; the FRR
  driver renders it as `redistribute kernel` (ADR 0118 point 4 as
  amended).
- `kernelnet.IsDynamic` leaves the subscriber route protocol out: a
  table holding only the UP's own sessions has learned nothing from
  the core, and the network instance status must not read it as
  connected (ADR 0066's readiness gate reads that status).
- The FRR stack (`internal/routing/frr`): on Commit, the routes of a
  group that is active here, and of no group backup here (ADR 0118
  point 7 as amended), are the kernel's subscriber routes of their VRF's table, and nothing
  else is. Written by `kernelnet` as `blackhole <prefix> proto 230
  realm <tag>` (`kernelnet.SubscriberRouteProtocol`), in the VRF
  device's table or the main table for the default instance; the
  difference against what the kernel holds under protocol 230 is
  applied in place (a replace, never a delete and an add; rule 12),
  so an unchanged commit writes nothing. The blackhole is only a
  carrier: linux-cp skips the protocol, and VPP forwards the prefix
  through the session's own route.
- Batching: one netlink request per route changed, in the commit's
  goroutine; the spike's 2,000 routes took 0.65 s to a route reflector.
- Capability: the FRR stack advertises `subscriber_routes`; the mock
  stack too, recording the list it is given.

### Restarts and group state (ADR 0118 point 8)

| Event | What the UP does |
| --- | --- |
| Agent restart | The mirror's entities are applied, the list rebuilt, the Commit reconciles against the kernel in place: nothing changes in FRR |
| CP restart or failover | The full sync is a batch like any other; a route leaves only with its session |
| FRR restart | Nothing on its own: the routes are the kernel's, and zebra reads them when it starts. On a pair the restart cuts the instance off for a moment, the CP promotes the other member (ADR 0066) and the routes follow the group |
| VPP restart (a new dataplane epoch) | Before the epoch's reprogramming the agent sets every group's list empty and commits, removing the routes; the lists come back with the entities reprogrammed from the mirror, so no route is advertised before its session forwards |
| Group active here | The group's routes are written at the Commit of the state change |
| Group backup here | Removed, whatever `advertise_when_backup` says |

### The lab

tests/13-radius-switchover's members redistribute `SUBSCRIBER` through
a policy that sets local preference 50 on tag 100, user2's Framed-Route
carries `200 tag 100` and its static address 198.51.100.7 is in no
pool, and after the case that refuses it with the setting unset (FR-8),
the setting is set and the cases are:

- "With Subscriber Routes The Uncovered Framed Route Is Admitted"
  (FR-13; the FIB entry is bng-pppoe's alone, patch 0010)
- "The Active Member Hands The Session's Routes To FRR With The Tag"
  (OFR-1, OFR-6, FR-15)
- "The Core Learns The Framed Route From The Active Member With The
  Tag's Local Preference" (OFR-1, FR-14, FR-15)
- "The Subscriber Routes Move To The New Active And Back" (OFR-2)
- "An Agent Restart Withdraws Nothing", "An FRR Restart On The Active
  Member Moves The Routes With The Group", "A VPP Restart On The Active
  Member Moves The Routes With The Group" (point 8 as amended)
- "With Subscriber Routes Off The Routes Leave The Core" (point 1)

Three more suites carry one case each:

- tests/43-load-balancing "Each Member Advertises The Address Of Every
  Session It Is Active For": two balanced groups, IPoE and PPPoE
  sessions, every /32 from its own group's active member and from no
  other (the active/active case #585 asked for; OFR-1, OFR-2).
- tests/25-l3vpn "Each Session's Addresses Are VPN Routes From The
  Active Member": dual-stack IPoE in a VRF, each /32, /128 and
  delegated prefix a VPN-IPv4 or VPN-IPv6 route under the instance's
  RD from the active member only (OFR-4, OFR-5).
- tests/48-l2tp-switchover "The LNS Call's Address Follows srg-lns To
  Each Member": an LNS session's /32 from the active member, across a
  switchover and back (OFR-1, OFR-2).
- tests/48-l2tp-switchover "The LNS Advertises A RADIUS Static Address
  And Tagged Framed Route From The Member Holding The Call" (#585's own
  case, osvbng #731): every LNS call authenticates through FreeRADIUS,
  and user2's Accept carries Framed-IP-Address 198.51.100.7 and
  Framed-Route "192.0.2.64/29 0.0.0.0 200 tag 100"; the core holds the
  /32 and the /29 (local preference 50 by `match-tag 100`) from the
  active member alone, across a switchover and back (OFR-1, OFR-2,
  FR-13 to FR-15).

The sessions covered are IPoE (tests/25, 43), PPPoE (tests/13, 43) and
the L2TP LNS (tests/48). A LAC's session has no routes of its own: its
address is the LNS's.

### Ledger mapping (subscriber routes)

| Row | Where | Test |
| --- | --- | --- |
| OFR-1 | `contract.SubscriberRoutes`, the agent's hand-over, the FRR stack's kernel writer (`internal/routing/frr/subroutes.go`) | TestSubscriberRoutesOfASession; tests/13 "The Active Member Hands The Session's Routes To FRR With The Tag", "The Core Learns The Framed Route ..." |
| OFR-2 | the group's state in `wantedSubscriberRoutes` | TestSubscriberRouteKernelWrite; tests/13 "The Subscriber Routes Move To The New Active And Back"; tests/43 "Each Member Advertises The Address Of Every Session It Is Active For"; tests/48 "The LNS Call's Address Follows srg-lns To Each Member" |
| OFR-3, FR-14 | `framedRoute`, `framedMetrics` | TestFramedRouteMetrics, TestFramedRouteParsing |
| OFR-4 | `framedRoute6`, `framedMetrics`; the /128 and delegated prefix of `contract.SubscriberRoutes` | TestFramedRouteMetrics, TestFramedIPv6RouteParsing; tests/25 "Each Session's Addresses Are VPN Routes From The Active Member" |
| OFR-5 | the VRF's kernel table | TestSubscriberRouteKernelWrite (a VRF table); tests/25 "Each Session's Addresses Are VPN Routes From The Active Member" |
| OFR-6 | protocol 230, the realm, patch 0010 | TestSubscriberRouteKernelWrite; tests/13 "With Subscriber Routes The Uncovered Framed Route Is Admitted" |
| OFR-10 | osvbng-frr, ADR 0117 | tests/12 and tests/25 on the build |
| FR-13 | `coverFramedRoutes` | TestFramedRouteUncoveredAcceptedWithSubscriberRoutes |
| FR-15 | `framed_route_tags`, the realm, `match-tag` | TestRenderSubscriberSourceIsKernel; tests/13 local preference case |
| OFR-7, OFR-8, OFR-9 | later work (tracking, IS-IS), not #585 | - |

## Resilience contract (rule 10)

- Projected to backup members: the whole routing entity set of the UP
  (it is per UP, never per group) and every SrgPrefix of every group
  the member holds, with both policies and the flag.
- On SGRP state change: nothing in this component's entities changes;
  the member re-renders its prefixes under the new state's policy
  (#174, RT-4), whether the CP requested the state or the member's
  port decided it (#176: under TRACK_LOGICAL_PORT, and for an ACTIVE
  member whose tagged port failed, the member reports and withdraws
  before any CP instruction; the CP's promotion is a configuration
  change like an operator's).
- What survives CP failover: everything, as configuration in the
  datastore; the members hold their rendered FRR configuration and
  re-report on re-association.

## Ledger mapping

| Id | Where | Test |
| --- | --- | --- |
| RT-1 | the pool's `resilience-group` leaf, the projection in access | TestPoolPrefixesProjectToEveryMember |
| RT-8 | both policies on every member's SrgPrefix | TestPoolPrefixesProjectToEveryMember |
| RT-15 | ipam classify, access classify | TestPoolAdvertisementChangesAreHitless |
| RT-18 | a one-member group with a pool | TestOneMemberGroupAdvertises |
| RT-19 | `logical-port` repeated on the member, placed on the Srg | TestRenderPlacesCircuitsAndGroupsPerUP |
| SRG-7 | SrgPrefix with vrf_id, advertise_when_backup, active_policy, backup_policy | TestPoolPrefixesProjectToEveryMember |
| RT-4 | `placePrefixes` (the dataplane's state picks the tag), the in-place flip | TestRenderGroupStates, TestGroupFlipIsInPlace, TestRoutingEntitiesCommitOncePerBatch |
| RT-5, RT-6 | `placePrefixes` | TestRenderGroupStates |
| RT-13 | `kernelnet.Tracker`, `frr.Driver.InstanceStatuses`, the agent's StatusReport | TestTrackerConnectedWhileADynamicRouteIsPresent, TestInstanceStatuses, TestStatusCarriesRoutingConditions |
| RT-14 | `placePrefixes` codes, the agent's `srgStatuses` | TestPrefixConditions, TestGroupErrorsReported, TestStatusCarriesRoutingConditions |
| RT-16 | the prefix removed from the Srg when the pool unbinds; the group's network and blackhole withdrawn on the next commit | TestPoolPrefixesProjectToEveryMember, TestGroupFlipIsInPlace |
| kernel mirror | `vpp/mirror.go`, netinst's flag | TestKernelMirrorPairsAndVrfDevices, TestVrfTablesFollowTheKernel, TestAdoptClaimsMirrors |
| renderer | `internal/routing/frr/render.go` | TestRenderLabGolden, TestRenderIgpsGolden |
| on-demand show | agent, `cp.RoutingShow`, gNMI `osvbng-show` | TestRoutingShowAnswered, TestRoutingShowRoundTrip, TestGetShows |
| capability gate | the routing reconciler | TestCapabilityGateRefusesAProtocolTheUPLacks |
| verifiers | routing, ipam | TestVerifiersRefuse (routing), TestPoolBindingVerifier (ipam) |
| RT-3, RT-5 observed | the FRR core, the pool as the group's prefix | tests/03 "The Core Prefers The Active Member's Path", "The Core Follows The Move To up2", "Without Advertise-When-Backup The Backup's Path Is Absent"; tests/10, 13-radius-switchover; tests/12 "The Pool Is Advertised By The Active Member Only" |
| RT-13 observed, point 10 | the mirror's routes, the epoch | tests/12 "The Members Learn The Core's Routes Into VPP"; tests/02 "VPP Kill With The CP Up", "VPP Kill With The CP Down" |
| RT-18 observed | a lone UP's pool at the core | tests/01 "The One-Member Group Advertises The Pool"; tests/13-routing-policy |
| point 6 | the empty reload delta after every flip | `FRR Reload Delta Should Be Empty` in tests/03, 10, 12, 13 |
| RT-2, RT-9, RT-10, SRG-19 | `decide`, `followPort`, `setActive` (vpp driver), `switchoverStates` under tracking (access) | TestTrackedGroupFollowsItsPortLink, TestGroupAppliedWithItsPortDown, TestTrackingNeedsALinkSource, TestFollowFailureIsReported, TestTrackingRequestsEveryMember; tests/03 "Under Track Logical Port The Members Swap On Their Ports Alone", "Tracking Off Hands The Group Back To The CP" |
| RT-7 | `decide` under ACTIVE, the port callback before the group's, `GroupsChanged` reporting before the commit | TestActiveMemberHoldsBackupWhileItsPortIsDown; tests/03 "Active Member Holds Its Group Backup When Its Port Fails And Needs No CP" |
| RT-19 | `verifyTracking` | TestTrackingRefusesSeveralPortsPerMember |
| SRG-14 | `links.go` (seedLink, watchLinks, PortStatuses), `kernelnet.WatchLinks`, `StatusReport.ports` | TestWatchLinksMapsHostInterfacesToPorts, TestHostPortWithoutAKernelLinkFailsTheEpoch, TestWatchLinksListsExistingAndStopsWithContext, TestPortStatusesReachTheCp |
| point 9, the promotion | `access.Promoter`, `TopicUpStatus` | TestPromoteOnPortDown; tests/03 "The CP Promotes The Healthy Member When The Active Member Reports Its Port Down" |
| point 11 | graceful restart off by default, the leaf | tests/12 "bgpd Killed Without Graceful Restart Withdraws The Prefix Until It Returns", "bgpd Killed With Graceful Restart Keeps The Prefix At The Core" |
| point 12 | the policy module on a real session | tests/13-routing-policy (v0 20) |
| point 7, per-VRF BGP | a BGP process per instance | tests/05 "BGP Peers In Both Instances", "Each Pool Is Advertised In Its Own Instance Only", "The Core's Networks Land In The Right Tables On The UP" (v0 24) |

## Open until the implementation issues

- The first lab proof of the renderer's IS-IS shape when its suite
  comes (OSPFv3's came with #420).
- The port entity `mtu` leaf, with DataplanePort programming (the
  kernel default landed, above).
- The osvbng-vpp socket API patch proposed upstream.
- A VPP-owned port's link (a DPDK device) from VPP's interface events
  into the driver's link table, when such a port exists.
- IS-IS YANG with its suite; unnumbered BGP neighbors; an OSPFv3
  instance-id leaf, the keychain form and a VRF's OSPFv3 on a lab
  (ADR 0059, deferred by name).
