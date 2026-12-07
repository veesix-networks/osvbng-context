# Design: the VXLAN terminator, subscriber circuits inside a VXLAN tunnel

Living document for vbng #632 (work package 11, 1 of 3), then #633
(EVPN) and #634 (the L2GW over VXLAN). Governing: ADR 0091, ADR 0028
point 1 (the composed handover), ADR 0069 point 2 (the group's local
address); research/wp11-vxlan-evpn-l2gw.md for the VXL ledger.

## The problem

An access network that hands subscribers over as a VXLAN service has
nowhere to land: no UP holds a VXLAN tunnel and no circuit can sit
inside one. osvbng v0 does it (its pseudowire headend), so its
operators cannot move without it.

## The shape in one paragraph

A **VXLAN terminator** is configuration in osvbng-access: a VNI, the
resilience group whose members hold it, one of that group's local
addresses as the VTEP, a static remote VTEP, the UDP port and the
MTU of the circuits inside. The CP renders it as a `VxlanTerminator`
entity to every member of the group. A UP makes it a VPP vxlan tunnel
(on osvbng-vpp's patched plugin) whose decapsulated frames enter
ethernet-input, and registers the tunnel as a **parent** under the
terminator's name, beside its ports. A circuit whose handover parent
is the terminator is then an ordinary circuit: a sub-interface of the
tunnel with its tag stack, carrying IPoE, PPPoE or the LAC with no
code of its own (VXL-9). The VTEP address is the group's, so the
active member's route draws the traffic and a switchover moves only
that route (VXL-10).

## The tree (osvbng-access)

```
access
  +--rw vxlan-terminators
  |  +--rw vxlan-terminator* [name]
  |     +--rw name     -> ../config/name
  |     +--rw config
  |     |  +--rw name?               vt:name
  |     |  +--rw vni                 uint32 {1..16777215}
  |     |  +--rw resilience-group    -> .../resilience-group/config/name
  |     |  +--rw local-address       union (ipv4 | ipv6)
  |     |  +--rw remote-address      union (ipv4 | ipv6)
  |     |  +--rw udp-port?           inet:port-number (default 4789)
  |     |  +--rw mtu?                uint16 {576..9000} (default 1500)
  |     +--ro state  (the same leaves)
  +--rw circuits/circuit/handover/config
        parent-type   identityref  (new identity VXLAN_TERMINATOR)
        vxlan-terminator?  -> /access/vxlan-terminators/.../name
```

- `local-address` is one of the group's `local-addresses`; the
  terminator's underlay is that address's network instance, so no
  instance leaf of its own (one source of truth).
- `remote-address` is mandatory until #633 adds the EVPN choice
  beside it (a `choice remote { static | evpn }`).
- `mtu` is the IP MTU of every circuit inside, whatever its tags: the
  operator states 1500, the UP adds the tags and the encapsulation
  (v0's defect 6, the 1508 arithmetic). The underlay must carry the
  result (rfc7348 4.3, RECOMMENDED); nothing is fragmented (VXL-6).
- A group member's `logical-port` may name a terminator of that
  group: a logical port is the parent (ADR 0028 point 2), so a
  circuit on a terminator falls in the groups whose members list it,
  exactly as a circuit on a port, and placement (ADR 0065) is
  unchanged.

## The verifier (osvbng-access, each refused by name)

| Rule | Refused |
| --- | --- |
| T1 | `local-address` is not a local address of `resilience-group` |
| T2 | `remote-address` of another family than `local-address`, or equal to it |
| T3 | two terminators with the same local address, VNI and UDP port (one decap key per remote is VPP's, one VNI per VTEP and port is ours: EVPN has one remote per VNI) |
| T4 | a terminator named as a port of any member of its group (the driver's parent names are one namespace) |
| T5 | a circuit of parent-type VXLAN_TERMINATOR with no `vxlan-terminator`, or with a `port` |
| T6 | a member's `logical-port` naming a terminator of another group |
| T7 | a QoS port tree (osvbng-qos) on a name that is a terminator (ADR 0091 point 6, VXL-12) |

## The contract (v0.16)

```
// attachment.proto
message VxlanTerminator {
  string id = 1;              // the terminator's name
  uint32 vni = 2;
  string local_address = 3;   // the group's local address
  string network_instance = 4;// its Vrf id, empty for the default
  string remote_address = 5;  // empty only under EVPN (#633)
  uint32 udp_port = 6;        // 0 means 4789
  uint32 mtu = 7;             // the IP MTU of the circuits inside
  string srg_id = 8;          // the group holding local_address
}
// sci.proto Entity: VxlanTerminator vxlan_terminator = 35;
```

The circuit names it by `Handover.vxlan_terminator` (exists since
v0.2). A punt from a circuit inside carries its `ac_id` as every punt
does; its arrival is `HandoverArrival` with `vxlan_terminator` set.
`TRANSPORT_VXLAN` (exists) is advertised by a UP whose vxlan plugin
answers the patch's message; a UP without it refuses the entity by
name, and the CP renders terminators only to members that advertise
it (refused otherwise, as tunnel groups are).

## The CP render (internal/cp/access)

- Each terminator goes to every member of its group that advertises
  TRANSPORT_VXLAN, with `network_instance` and `srg_id` filled from
  the group's local address and every address in its canonical form
  (a respelled address is no change). A member without the capability
  gets neither the terminator nor its circuits; the reconcile names
  the refusal and that member reads not ready for the terminator
  (Brandon, 2026-12-07).
- A circuit whose parent is a terminator goes to every member the
  terminator is placed on (as an LNS tunnel group's circuit goes to its
  group's members), with `Handover.vxlan_terminator` set.
- Each member's Srg lists as logical ports its ports and only the
  terminators placed on it: a UP refuses a whole Srg on a logical port
  it does not know, so a terminator withheld from a member must not
  take the group down there (the reviewer's first finding).
- A change of the key (VNI, local address, UDP port, instance) is one
  upsert, changed in place on the UP; only a change of address family
  is entity-disruptive, because a UP refuses it while circuits ride the
  terminator (a new tunnel). A change of resilience-group is
  entity-disruptive.
- Further refusals beside T1 to T7: a local or remote address that is
  not unicast (unspecified, limited broadcast, multicast, loopback,
  IPv6 link-local); two IPv6 terminators with one remote, VNI, port and
  instance (VPP's IPv6 decap key has no local address); a member of
  the group that does not list the terminator as a logical port (each
  member holds the tunnel on the same VTEP and only a listed port is
  gated); track-logical-port on a group with a terminator (the tunnel
  is up on every member at once). A terminator's name is at most 41
  octets and a circuit id at most 39, what VPP's 63-octet interface tag
  holds after "osvbng:vxlan_terminator:" and "osvbng:attachment_circuit:".
  Each kept by Brandon on 2026-12-07.

## The UP (driver, agent, mock)

- **Order.** Vrf and CoreInterface, then VxlanTerminator, then Srg and
  AttachmentCircuit, then NatMapping, then the sessions; deletes in
  reverse, and the restore, the sweep and the retry tick follow the
  same ranks. The terminator comes before the Srg because the Srg
  names it as a logical port and a UP refuses an Srg on an unknown
  one; it does not wait for the group's local address, which bng_srg
  holds as the Srg applies (the decap needs the address held, the
  tunnel's creation does not).
- **Create.** One `vxlan_add_del_tunnel_v3`: src the local address,
  dst the remote, `src_port` and `dst_port` both the UDP port (VPP's
  src_port is the port the tunnel listens on and part of its decap
  key, as Linux's dstport is one port both ways), the encap VRF the
  instance's table, `decap_next_index` the patch's ETHERNET_INPUT,
  `is_l3` false, `instance` ~0 (VPP numbers it; the number never
  leaves the driver, rule 5). Then a tag `osvbng:vxlan_terminator:<id>`
  (how adoption finds it) and the tunnel's L3 MTU; VPP's add brings
  the tunnel up itself. Then `addParent(tunnel sw_if_index, id, mac)`.
  A failed step deletes the tunnel under its own deadline. An add
  refused as TUNNEL_EXIST (a lost reply, an agent killed before the
  tag) claims the untagged tunnel with that decap key by tagging it.
- **Circuits.** `handoverOf` maps `Handover_VxlanTerminator` to the
  parent name; sub-interface creation, adoption and inject are
  unchanged. Each sub-interface's L3 MTU is the terminator's `mtu`
  (the tunnel transmits through the sup hw, so a sub-interface's
  frames are encapsulated by the tunnel's own output node).
- **Change.** A new remote, local address, VNI, port or instance is
  the patch's one `vxlan_tunnel_update` call (VXL-11, rule 12), with
  circuits inside or not, so a key changed while a UP was
  disconnected converges on the reconnect's full sync. A new MTU is
  one call per interface (the tunnel and each circuit inside). Only a
  change of address family is a delete and an add, refused by name
  while circuits ride the terminator. A delete of a tunnel VPP does not
  hold succeeds. An unchanged re-assert sends nothing.
- **Adopt.** After an agent restart under a running VPP, a
  `vxlan_tunnel_v2_dump` reads the tunnels and registers each one that
  carries our tag as a parent before circuits and groups are adopted;
  the mirror's re-apply claims it with no call when its key matches,
  or with one update when only the key differs.
- **Status.** Each terminator is reported in the per-logical-port
  status under its id, up when the tunnel is admin up and has a
  remote; readiness and promote-on-port-down read it as a port's. An
  untagged circuit inside is the tunnel interface itself, so
  disabling it takes the tunnel and its circuits down, as an untagged
  circuit on a port does (Brandon, 2026-12-07).
- **The plugin.** The BNG launch profile loads `vxlan_plugin.so`; the
  CGNAT profile does not. TRANSPORT_VXLAN is advertised only when
  VPP's message table holds `vxlan_tunnel_update`, so an unpatched VPP
  never advertises it.
- **Arrival.** A parent registered by a terminator is marked as one,
  so an unmatched frame's arrival is `HandoverArrival{vxlan_terminator}`
  and never a port.
- **The backup gate.** A logical port that names a terminator
  resolves to the tunnel's sw_if_index like a port, so bng_srg's
  backup gate stops a backup member transmitting into the tunnel: with
  one VTEP address on both members, a frame from the backup would
  reach the remote as if from the active.

## The osvbng-vpp patch (0009, the vxlan plugin)

1. `foreach_vxlan_input_next` gains ETHERNET_INPUT ("ethernet-input"),
   so decap index 2 is stable for IPv4 and IPv6.
2. `vxlan_tunnel_update` (sw_if_index, src_address, dst_address,
   src_port, dst_port, encap_vrf_id, vni; vxlan.api 2.2.0, CRC
   487dcbcc): the whole unicast key changed in place. The new decap key
   is added before the old is removed (another tunnel holding it is
   refused first), the local VTEP reference and the FIB tracking move
   with the source, destination or table, the rewrite is rebuilt, a
   new local port is registered as the add registers it; the tunnel's
   interface, its sub-interfaces and everything on them are untouched.
   The key it has succeeds and changes nothing (rule 12). Refused: an
   address of the other family (the one change that stays a delete and
   an add), a zero or multicast address, a VNI above 24 bits, an
   unknown table, an L3 or multicast tunnel, a tunnel with a NIC flow
   rule (osvbng offloads none). Widened from a remote-only message after
   the reviewer found a key changed while a UP was away could never
   converge (Brandon, 2026-12-07).
3. Receipt ignores the seven R flag bits and the reserved octet after
   the VNI (VXL-2): the flags test is the I bit alone and the key
   masks the reserved octet.
4. The UDP source port is the inner flow hash in 49152 to 65535
   (VXL-4).
5. The outer IPv4 header carries DF (VXL-6); IPv6 never fragments in
   transit. A frame that does not fit the underlay is dropped, not
   fragmented; VPP counts it in ip4-rewrite's mtu_exceeded error ("ip4
   MTU exceeded and DF set"; ip6-rewrite's "ip6 MTU exceeded"), node
   wide, not per terminator, which the errors show reads, and its
   ICMP goes to the VTEP itself. The underlay must carry the
   terminator's mtu plus 50 to 78 octets (rfc7348 4.3, RECOMMENDED);
   no commit check, since routing chooses the uplink (Brandon,
   2026-12-07: document and count).
6. The decap clears the outer UDP header's checksum flags, so the
   inner frame's UDP checksum (a DHCP message inside) is verified by
   ip4-local and ip6-local.

The patch also fixes three defects of VPP's plugin, each in its header:
ip6-vxlan-bypass found the VXLAN header at the IPv4 offset; deleting
an Ethernet tunnel never deleted its Ethernet interface; a flow
offload rule is refused on a tunnel whose decap is not l2-input. The
upstream test test_vxlan.py encap_big_packet, which expects the
outer packet fragmented, is left as it is and recorded.

Beside the patch, bng_punt's DHCPv4 and DHCPv6 punts rewind to the
frame's `l2_hdr_offset`, as the PPPoE discovery punt does, instead of
by a length computed from a fixed IP header and the VLAN depth flags:
IPv4 options broke that length, and ethernet-input sets the depth
flags only on tagged frames. A frame decapsulated from VXLAN was not
the case: the decap resets the depth from the inner frame
(`vnet_update_l2_len`). Brandon raised the DHCP path (v0's ADR 0004
recovered the inner VLAN and the MAC from the L2 header too); the
subscriber is never ARPed, its session is the neighbour entry and its
downstream writes the session's MAC and tags (ADR 0036 point 1).

## Ledger mapping

| Id | Code | Test |
| --- | --- | --- |
| VXL-1 | VPP's encap (flags 0x08, zero reserved), unchanged | the suite's capture case |
| VXL-2 | patch item 3 | the patch's test, the suite's capture case |
| VXL-3 | YANG `udp-port`, `dst_port` | driver unit test, verifier T3 |
| VXL-4 | patch item 4 | the suite's capture case |
| VXL-5 | VPP's encap and decap, unchanged | the suite (IPv4 zero) |
| VXL-6 | patch item 5, the `mtu` leaf | the suite's oversize case |
| VXL-7 | render: `local_address` from the group | access render test |
| VXL-8 | sub-interfaces by the circuit's stack | the suite's untagged-drop case |
| VXL-9 | `handoverOf`, the parent registry | the suite (IPoE, PPPoE, LAC) |
| VXL-10 | render to the group's members, the backup gate | the suite's switchover cases |
| VXL-11 | patch item 2, the driver's change path | driver unit test, the suite's remote edit case |
| VXL-12 | verifier T7 | access or qos verifier test |

The tests that prove each row, as built, are named in the research
note's ledger. VXL-2 is deferred: no oracle on the rig sets the R bits.

## The suite (tests/51-vxlan-access, v0's 42 to 45)

Two UPs in one group with a local address as the VTEP, advertised by
both members at the pools' active and backup policies (local
preference 200 and 50), so a switchover replaces the core's best path
rather than waiting for a withdrawal; an FRR core over 9000-octet
links; a leaf container holding bngblaster behind a Linux VXLAN device
whose remote is the VTEP, routed through the core; bngblaster's LNS
behind the core for the LAC. Fifteen cases: IPoE on VLAN 100, IPoE on
the untagged circuit (the tunnel itself), PPPoE on 200.7 and a LAC
session on 300.7, all inside the terminator; the three terminated
sessions' flows verified both ways, the LAC's bridge proven by its
counters both ways (bngblaster sends no IP flow into a session its LNS
holds for a LAC, ADR 0077 point 2); a capture at the leaf of the
encapsulation (the I flag, the VNI, the source port range, a zero UDP
checksum, DF); a commit of a new remote that keeps the tunnel's
instance and every session; a switchover to up2 and back with no
session flapped and at most 0.2 s of upstream lost.

Found on the rig: no suite had run an uplink on a VLAN, and a VLAN
uplink alone on its port is refused by linux-cp, which pairs a
sub-interface only under a paired parent (`lcp_interface.c`); fixed in
its own PR after vbng #632, and tests/51 runs an untagged underlay.

## EVPN type-3 (vbng #633, ADR 0091 points 3 and 4)

### The problem

A terminator's remote VTEP is configuration. In an EVPN-VXLAN fabric
the far end of each NNI is announced by the fabric's IMET routes
(rfc8365 9), and osvbng v0 learns it from them; here a fabric change
is a configuration change on every box.

### The shape

A terminator's remote is either `remote-address` or `evpn`. With
`evpn`, every member of the group keeps a kernel VXLAN mirror device
for the VNI in the dataplane namespace, which zebra advertises an IMET
route from (`advertise-all-vni`) and on which it installs the remote
VTEPs it learns as flood entries. The routing driver watches those
entries over netlink, as it watches the RIB (ADR 0038), and reports
them; the agent sets the one remote on the tunnel through the
dataplane driver, one `vxlan_tunnel_update` (VXL-11). No remote, or
more than one, is the tunnel with no remote: it decapsulates nothing,
its encapsulation drops, and the UP's status says why (EVPN-8). The
tunnel, its circuits and their sessions stay through every change of
remote.

The mirror is the routing stack's, not the dataplane's: zebra needs
it, VPP never sees it. A non-FRR stack learns the remote its own way
and a non-VPP dataplane takes it through the same driver call (rule 9).

### The tree

```
access/vxlan-terminators/vxlan-terminator
  +--rw config
  |  +--rw remote-address?             union (ipv4 | ipv6)
  |  +--rw evpn?                       boolean (default false)
  |  +--rw evpn-route-distinguisher?   vt:route-distinguisher
  |  +--rw evpn-import-route-target*   vt:route-distinguisher
  |  +--rw evpn-export-route-target*   vt:route-distinguisher
  +--ro state
     +--ro members/member* [user-plane]
        +--ro state: user-plane, remote-address,
                     learned-remote-address*, detail

routing: identity L2VPN_EVPN (base AFI_SAFI), on the default
instance's family list and its peers' families
user-planes: state/capabilities/vxlan-evpn
```

The leaves are flat in `config` and the remote's two sources are
refused together by the verifier (E0), because the schema's conventions
hold a `config` container to leaves only (YM-11): a YANG choice with an
`evpn` container did not load. `route-distinguisher` moved from
osvbng-routing to osvbng-types for both modules.

- No RD is the stack's rfc7432 7.9 type 1 RD (FRR: router id and a
  number of its own); no import or export list is rfc8365 5.1.2.1's
  auto-derived target (FRR: AS:VNI). Either list may be set alone.
  The override exists for the fabric whose derivation does not match
  (eBGP leaves with an AS each, a vendor's own type field): v0's
  defect 3.
- `L2VPN_EVPN` on the default instance renders `advertise-all-vni`;
  its peers activate it as any family. The family carries no RD or
  target of its own: those are per VNI, on the terminator.

### The verifier, beside T1 to T7

| Rule | Refused |
| --- | --- |
| E0 | both `remote-address` and `evpn`, neither, or an `evpn-*` leaf without `evpn` |
| E1 | an `evpn` terminator whose local address's instance is not the default (FRR has one EVPN underlay instance, bgp.md "advertise-all-vni"; Brandon, 2026-12-07: refused until an operator needs it) |
| E2 | two `evpn` terminators with the same VNI on a common member (zebra and the kernel hold one L2VNI per VNI per box) |
| E3 | two `evpn` terminators with the same RD on a common member (rfc7432 7.9: unique per MAC-VRF of a PE; EVPN-6) |
| E4 | `L2VPN_EVPN` on an instance other than the default, or on a peer of one |

### The contract (v0.17)

```
message VxlanEvpn {
  string route_distinguisher = 1;          // empty: the stack's own
  repeated string import_route_targets = 2; // empty: auto-derived
  repeated string export_route_targets = 3;
}
// VxlanTerminator: VxlanEvpn evpn = 9; set, remote_address is empty
message VxlanTerminatorStatus {
  string id = 1;
  string remote_address = 2;              // in force, empty for none
  repeated string learned_remote_addresses = 3;
}
// StatusReport: repeated VxlanTerminatorStatus vxlan_terminators = 9;
// Capabilities: bool vxlan_evpn, the routing stack learns remotes
```

The CP places an `evpn` terminator only on a member that advertises
`vxlan_evpn` beside TRANSPORT_VXLAN (refused by name and not ready
otherwise, as the static terminator); a UP of contract v0.16 refuses
it as it does today ("no remote address").

### The UP

- **The routing interface.** `SetEvpnVni(id, vni, local, port, evpn)`
  and `DeleteEvpnVni(id)`, called by the agent for each `evpn`
  terminator the dataplane accepted, as `SetGroupPrefixes` follows
  the Srg; `EvpnRemotes()` returns the remote VTEPs learned per
  terminator, and a change calls back.
- **The mirror (FRR driver), at Commit before the reload.** `evpn<vni>`
  (type vxlan, the VNI, `local` the VTEP, `dstport` the terminator's
  port, `nolearning`) enslaved to `evbr<vni>` (a bridge), the bridge
  port's learning off, IPv6 off on both (an address on either would
  send ND and MLD through the mirror to the remotes), both up; deleted
  with the VNI. Names derive from the VNI, unique per box by E2.
  Found by name after an agent restart, recreated when their
  attributes differ (EVPN-9).
- **The render.** The default instance's `address-family l2vpn evpn`:
  the activations, `advertise-all-vni`, then per VNI with an override
  `vni N`, `rd X`, one `route-target import|export X` line per target
  and `exit-vni`, FRR 10.7.1's running-config spelling (measured: a
  list of targets on one line is refused in the VNI node and vtysh
  then applies it to the family's IP-VRF targets).
- **The watch.** Run subscribes to the namespace's AF_BRIDGE neighbour
  updates and lists them at start. An entry on a mirror whose MAC is
  00:00:00:00:00:00 with a destination is a remote VTEP, zebra's
  head-end replication list (rfc8365 9, EVPN-7); a MAC entry (a
  type-2 route) is not. A destination equal to the terminator's own
  local address is the group's other member, which originates the
  IMET from the same VTEP (EVPN-10), and is not a remote.
- **The agent.** On the callback and after a terminator applies: one
  remote is `SetVxlanRemote(id, addr)`, none or several is
  `SetVxlanRemote(id, none)` with the reason in the status (EVPN-8).
- **The dataplane.** `SetVxlanRemote` holds the learned remote beside
  the entity, so a full sync's re-apply does not lose it; a change is
  one `vxlan_tunnel_update`, an unchanged one no call (rule 12). An
  `evpn` terminator is created with the remote learned so far, or
  none.
- **No remote (patch 0009, widened; Brandon, 2026-12-07, over v0's
  placeholder remote held admin down).** The add and
  the update take a zero remote on a unicast Ethernet tunnel: no
  decap key, the encapsulation stacked on a drop, no FIB tracking.
  The delete finds such a tunnel by the rest of its key. Its link
  reads its admin state alone (Brandon, 2026-12-07, ADR 0091's
  amendment point 4): no remote is the fabric's state, the same on
  every member, and as a link event it moved the group to whichever
  member learned the leaf first (tests/52's third run). The
  terminator's per-member state says it instead.

### Resilience

Both members hold the mirror, originate the IMET from the group's VTEP
and learn the remote: a switchover moves the VTEP's route and nothing
else (EVPN-10, VXL-10). A CP failover changes nothing on a UP. An
agent restart finds the mirrors by name and the watch's listing gives
the remotes again; a VPP restart re-creates the tunnel with the
remote the agent holds.

### Ledger mapping

| Id | Code | Test |
| --- | --- | --- |
| EVPN-1 | `advertise-all-vni`, the mirror per VNI | render test; the suite reads the IMET at the leaf |
| EVPN-2 | FRR's IMET (PMSI label = VNI) | the suite reads the leaf's route |
| EVPN-3 | FRR's VLAN-based service (Ethernet Tag 0) | the suite reads the leaf's route |
| EVPN-4 | FRR's encapsulation community (ET:8) | the suite reads the leaf's route |
| EVPN-5 | the mirror's `local` is the VTEP | the suite: originator and next hop at the leaf |
| EVPN-6 | the `evpn` leaves, the render, E3 | verifier and render tests; the suite's RD and RT case |
| EVPN-7 | the FDB watch, `SetVxlanRemote` | watch and driver tests; the suite learns the leaf |
| EVPN-8 | the agent's one-remote rule, the patch's zero remote | agent and driver tests; the suite's second leaf and withdrawal |
| EVPN-9 | the mirror's attributes | mirror test; the suite reads the device |
| EVPN-10 | both members' mirrors, the own-VTEP filter | watch test; the suite's switchovers |

### The suite (tests/52-evpn-access, v0's 47 to 50)

tests/51's rig with an FRR leaf: the leaf's VXLAN device (VNI 10101,
no remote, nolearning) bridged to bngblaster's access link, under
`advertise-all-vni`, iBGP with the core as the l2vpn-evpn route
reflector for the leaf and both members. A second leaf with the same
VNI, stopped until its case. Cases: the IMET read at the leaf (EVPN-1
to 5, the RD and RT set on our side and matched there); the remote
learned on both members (EVPN-7, 10); IPoE, PPPoE and the LAC inside
the learned tunnel, flows both ways; the mirror's attributes (EVPN-9);
the leaf's VNI withdrawn, the tunnel down with every session kept, and
back; the second leaf up, both members forwarding to none and saying
so, then down again (EVPN-8); a switchover to up2 and back with nothing
flapped.

### As built (vbng #633)

What the build settled beyond the sections above:

- **The capability gate is the patch's message.** The plan was to read
  vxlan.api 2.3.0 from `api_versions`; VPP 26.06 registers no module
  version (`vl_msg_api_add_version` has no caller), so the reply is
  empty. The no-remote tunnel ships in the same patch 0009 as
  `vxlan_tunnel_update`, which already gates TRANSPORT_VXLAN, and the
  UP image carries the osvbng-vpp build it is pinned to. `vxlan_evpn` is
  that, the stack's `Evpn()`, and BGP among the protocols the same
  Hello carries (one read, so the two never disagree).
- **A hitless agent restart.** Adoption seeds a terminator's remote
  from the tunnel VPP holds, and the agent gives no remote until the
  routing stack has listed its flood entries once (`EvpnRemotes`'s
  second value; the watch calls back at the end of every listing, so a
  withdrawal missed while the subscription was down is caught too). A
  refused remote is retried after the agent's retry interval as well
  as at the next callback.
- **E2 also refuses** a static IPv6 terminator and one learned by EVPN
  with one VNI, port and instance on a common member: VPP's IPv6 decap
  key has no local address, so the learned one could meet the static
  one's key.
- **The terminator's members state** is read from the user-planes the
  server placed it on (`PlacedUPs`): a Get of one terminator's state
  assembles that subtree alone, without the groups.
- **No remote is no link event** (ADR 0091's amendment point 4).
- **The reviewer** read the first diff and found five defects, all fixed
  with tests: the agent restart's no-remote gap, the resubscribed watch,
  the retry, the IPv6 key and the Hello's two reads.

- **A bgpd restart keeps the remote under graceful restart** (ADR
  0091's amendment point 5). zebra drops the flood entries when bgpd
  dies (measured: 80 ms after a SIGKILL with the session in Restart
  mode, the remote back 10 to 20 s later), so with graceful restart on
  the FRR driver holds a VNI's last remote for the restart time (120
  s) unless another arrives; tests/52 "A bgpd Restart Under Graceful
  Restart Keeps The Remote".

Recorded limit: an IPv6 underlay for EVPN is built and unit tested, not
run on the rig.
