# Research note: subscriber circuits inside VXLAN, EVPN type-3 discovery and the layer 2 wholesale gateway (work package 11)

Written before implementation, per ADR 0024, and sized to the
decisions (the vbng #591 gotcha): the requirement rows the build
issues need first are here, and each build issue completes its own
rows before its code where this note says so.

- Issue: vbng #631
- Phase 1 step or work package: design/v0-parity-plan.md work package
  11; ADR 0088 point 1 (all of it before v1.0.0)
- Feeds ADRs: 0091

## Question

osvbng v0 lets an operator take subscribers from an access network
that arrives as a VXLAN service instead of a port (its "pseudowire
headend"): IPoE, PPPoE and the L2TP LAC terminate on VLANs inside the
tunnel. It learns the far end of such a tunnel by EVPN type-3 routes
from a fabric instead of configuration. And it is a layer 2 wholesale
gateway (l2gw): it cross-connects a wholesale line from an access
operator's NNI to a retail ISP's handoff with VLAN rewrite, from
static S-VLAN maps or per line on its first frame after AAA. None of
it exists here. The contract has drafts and nothing else
(`VxlanTransport`, `Handover.vxlan_terminator`, `L2gwCircuit`,
`TriggerRange`, `PUNT_PROTOCOL_ANY_TRIGGER`). An operator who runs
any of the three on v0 cannot move to v1.0.0 without them, which ADR
0088 point 1 rules out.

The plan's row also names the MPLS mirror and L3VPN: both are done
(ADR 0057, its amendments, tests/25-l3vpn), so they are not part of
this note.

## Sources read

- rfc7348 (VXLAN): 4.3 (no fragmentation, the underlay MTU), 5 (the
  frame format: flags, VNI, reserved fields, the UDP ports, the
  checksum, the outer source), 6 and 6.1 (inner VLAN tags).
- rfc8365 (EVPN as an NVO solution): 5.1.2.1 (RT auto-derivation),
  5.1.3 (the VNI in the label fields, the Ethernet Tag of the
  VLAN-based service, the BGP Encapsulation extended community, the
  next hop), 9 (the IMET route and its PMSI Tunnel attribute,
  ingress replication).
- rfc7432 (EVPN): 7.3 (the IMET route), 7.9 (the RD), 7.10 (RT
  auto-derivation is the operator's option).
- rfc8214 (EVPN-VPWS), sections 1 and 3: the standard E-LINE service
  uses Ethernet A-D per EVI routes, which FRR does not originate; read
  to record why type-3 is used for a point-to-point service.
- FRR (research/specs/frr/evpn.md and bgp.md "Ethernet Virtual
  Network - EVPN"): `advertise-all-vni` in the underlay instance, the
  traditional VXLAN device enslaved to a bridge with learning off,
  dynamic VTEP learning off, `flooding head-end-replication`, the
  per-VNI `rd` and `route-target import|export` under `vni N`.
- VPP v26.06 (refs/vpp, src/plugins/vxlan): `vxlan.h`
  foreach_vxlan_input_next (error-drop and l2-input only);
  `decap.c` vxlan4_find_tunnel (the key is local address, remote
  address, UDP destination port, FIB index and the VNI word with its
  reserved octet; a frame whose flags are not exactly 0x08 is
  dropped as bad flags); `encap.c` (the tunnel is found through the
  sup hw interface, so a sub-interface of a tunnel transmits through
  it; the UDP source port is the inner flow hash, any 16-bit value;
  IPv4 checksum zero, IPv6 computed); `vxlan.c` (an L2 tunnel
  registers an Ethernet interface, so sub-interfaces can be made on
  it; the rewrite leaves DF clear; `vxlan_add_del_tunnel_v3` takes
  src and dst ports, the encap VRF and a decap next index).
- osvbng-vpp plugins: every BNG path enters through ethernet-input
  (bng_punt's PPPoE ethertypes), a UDP port (bng_punt's DHCP,
  bng_l2tp's 1701) or the ip4-unicast and ip6-unicast arcs of the
  circuit (bng_ipoe, cgnat); none hooks device-input.
- osvbng: ADR 0028 (the composed handover, the parent kinds), ADR 0069
  point 2 (a group's local address, "not named for L2TP"), the
  driver's `srgLocals` (bng_srg holds the address, no kernel interface
  address), the pipeline's `Frontend` and `HandoffProvider`
  (internal/cp/pipeline/pipeline.go, handoff.go), the QoS port tree
  (internal/dataplane/vpp/porttree.go, rooted at a DataplanePort).
- v0 at bbcf9e00: docs/examples/pwhe-access.md, evpn-fabric.md,
  l2gw-wholesale.md, docs/configuration/l2gw.md, pkg/evpnmgr
  (manager.go, watcher.go), tests/42 to 50 and 38 to 40 (topologies
  and case names), contrib/freeradius/dictionary.osvbng; osvbng-vpp
  plugins/osvbng_tunnel (osvbng_tunnel.h, osvbng_tunnel_pw.c, README)
  and plugins/osvbng_l2gw (sizes and FEATURE.yaml).

- Added by vbng #634, before its code: TR-101 Issue 2, 2.5 (the V
  interface an 802.1ad provider network port, S-Tag and C-Tag), 2.5.1
  (the 1:1, N:1 and business TLS principles), 2.10 (Layer 2 VPN for
  business), 3.1.2 R-51 and R-52 (the N:1 and 1:1 paradigms), 4.1
  R-168 (the aggregation node C-Tag unaware), 5.1 R-190 to R-195 (the
  BNG's VLAN support); TR-459 Issue 2, 4.5.2 (the first control packet
  of a subscriber, "a data trigger packet" among them), 4.5.11 (IPoE
  data trigger), 6.1's R-46, R-47, R-52 and R-54 (redirection with the
  access interface information, per match criteria, rate limited,
  "control packets include data-trigger packets"), A.3 (the
  data-trigger service).

## Requirement ledger

L2GW-1 to L2GW-10 are v0's behaviour that an operator relies on.
L2GW-11 to L2GW-20 are TR-101's VLAN handling and TR-459's
packet-triggered establishment, added by vbng #634 before its code.
TR-101's N:1 and 1:1 rows are the access node's (R-51, R-52, R-58 to
R-63) and the aggregation node's (R-168): what they give a gateway is
the shape of what arrives, a line keyed by one S-VID or one S-C pair
that is unique (L2GW-11, L2GW-15), and an inner tag that is the
customer's own on a business service (L2GW-13). An N:1 S-VLAN shared
by many users is one line of the gateway: the users inside it are the
retail BNG's to tell apart, which is why a gateway never keys on a
MAC (L2GW-3).

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| VXL-1 | The I flag MUST be 1 on transmit; the other seven flag bits and both reserved fields MUST be zero on transmit | rfc7348 sec 5 | done | tests/51-vxlan-access "The Encapsulation Follows rfc7348" (flags 0x08 on every frame captured at the leaf) |
| VXL-2 | The seven R flag bits and both reserved fields MUST be ignored on receipt (VPP drops any flags but 0x08 and keys on the reserved octet: the patch masks both) | rfc7348 sec 5 | deferred | patch 0009 item 3, read by the reviewer against v26.06; no oracle on the rig sets the R bits or the reserved octet (Linux, bngblaster and FRR send zeros), so no test drives the branch; reopened by an oracle that can |
| VXL-3 | Destination UDP port 4789 by default, and the port SHOULD be configurable | rfc7348 sec 5 | done | `TestVxlanTerminatorCreatesTheTunnelAsAParent` (the port both ways), `TestTheTerminatorVerifierRefusesByName` ("T3 the same VTEP, VNI and port" and the same VNI on another port accepted) |
| VXL-4 | The UDP source port SHOULD be a hash of the inner frame's headers, RECOMMENDED in 49152 to 65535 (VPP uses the hash over all 16 bits: the patch sets the top two bits) | rfc7348 sec 5 | done | tests/51-vxlan-access "The Encapsulation Follows rfc7348" (every captured source port in 49152 to 65535) |
| VXL-5 | The UDP checksum SHOULD be zero on transmit; a received zero MUST be accepted; a non-zero one that is verified and fails MUST be dropped (IPv6 computes it, rfc8200 8.1) | rfc7348 sec 5 | done | tests/51-vxlan-access "The Encapsulation Follows rfc7348" (a zero checksum on every frame sent over IPv4) and "Subscribers Come Online Inside The Tunnel" (the leaf's Linux device sends udpcsum, verified and accepted) |
| VXL-6 | A VTEP MUST NOT fragment VXLAN packets: the outer IPv4 header carries DF, and a circuit's MTU is the underlay's less the encapsulation | rfc7348 sec 4.3 | done | tests/51-vxlan-access "The Encapsulation Follows rfc7348" (DF on every frame); the underlay requirement documented and counted, ADR 0091 amendment point 3 |
| VXL-7 | The outer source address is the VTEP's address: the group's local address in the terminator's network instance | rfc7348 sec 5; ADR 0069 point 2 | done | `TestATerminatorAndItsCircuitArePlacedOnEveryMemberOfItsGroup`; tests/51-vxlan-access "Both Members Hold The Terminator" (src 10.254.1.1 on both) |
| VXL-8 | A decapsulated frame with an inner VLAN tag SHOULD be discarded unless configured otherwise, and the encapsulation SHOULD NOT add one unless configured otherwise: a tagged inner frame is accepted only by a circuit whose stack names its tags, and leaves with that circuit's tags | rfc7348 sec 6.1 | done | `TestCircuitInsideATerminatorIsASubinterfaceOfTheTunnel`; tests/51-vxlan-access "Subscribers Come Online Inside The Tunnel" (tags 100, 200.7 and 300.7 and the untagged circuit, each its own circuit) |
| VXL-9 | A circuit inside a terminator is a circuit: IPoE, PPPoE and the LAC on it unchanged, its sessions installed as on a port | ADR 0028 point 1; rule 9 | done | `TestCircuitInsideATerminatorIsASubinterfaceOfTheTunnel`, `TestVxlanArrivalNamesTheTerminator`; tests/51-vxlan-access "Subscribers Come Online Inside The Tunnel", "Traffic Crosses The Tunnel Both Ways", "The LAC Session Rides A Tunnel From The Group's Address To The LNS" |
| VXL-10 | Every member of the terminator's group holds the terminator, its circuits and their sessions; the VTEP address moves with the group's state only, also under `redistribute connected` | ADR 0069 point 2; rule 10 | done | `TestATerminatorCircuitJoinsAGroupAsAPortCircuitDoes`; tests/51-vxlan-access "The Core Prefers The Active Member's Path To The VTEP", "Switchover To up2 Moves The VTEP And Keeps Every Session", "Switchover Back To up1 Moves The VTEP Back" |
| VXL-11 | A changed remote VTEP is one call that keeps the tunnel, its sub-interfaces and its sessions (the patch's in-place update) | rule 12 | done | `TestVxlanTerminatorKeyChangeIsOneUpdateInPlace`; tests/51-vxlan-access "A New Remote Keeps Every Session And Its Tunnel" (the tunnel's instance unchanged) |
| VXL-12 | A QoS port tree on a terminator is refused at commit by name; per-session QoS that needs no port tree works on its circuits | ADR 0091 point 6 | done | `TestAPortTreeOnATerminatorIsRefused` |
| EVPN-1 | Each PE MUST advertise an IMET route for the multicast tunnel type it uses, ingress replication here, for each VNI | rfc8365 sec 9 | done | `TestRenderEvpn` (advertise-all-vni); tests/52-evpn-access "The Leaf Receives The VNI From The Group's VTEP" (the IMET route at the leaf) |
| EVPN-2 | The VNI is carried in the IMET route's PMSI Tunnel attribute label field, all 24 bits | rfc8365 sec 5.1.3 | done | tests/52-evpn-access "The Leaf Receives The VNI From The Group's VTEP" (PMSI Tunnel Type: Ingress Replication, label: 10101) |
| EVPN-3 | For the VLAN-based service the Ethernet Tag of the IMET route MUST be zero | rfc8365 sec 5.1.3 | done | tests/52-evpn-access "The Leaf Receives The VNI From The Group's VTEP" ([3]:[0]:[32]:[10.254.1.1]) |
| EVPN-4 | The BGP Encapsulation extended community (VXLAN) is included with every EVPN route advertised | rfc8365 sec 5.1.3 | done | tests/52-evpn-access "The Leaf Receives The VNI From The Group's VTEP" (ET:8) |
| EVPN-5 | The MP_REACH_NLRI next hop MUST be the NVE's address, and the IMET originating router's address is the NVE's address: both are the group's local address | rfc8365 sec 5.1.3, 9 | done | `TestCommitKeepsTheMirrors` (the mirror's local is the VTEP); tests/52-evpn-access "The Leaf Receives The VNI From The Group's VTEP" (next hop, originator and PMSI tunnel id 10.254.1.1) |
| EVPN-6 | The RD is auto-generated per rfc7432 and the RT auto-derived from the VNI unless the operator sets a VNI's RD and its import and export RTs; an RD MUST be unique across the MAC-VRFs of a PE, so the verifier refuses one RD on two VNIs of a UP | rfc7432 sec 7.9, 7.10; rfc8365 sec 5.1.2.1 | done | `TestRenderEvpn`, `TestTheTerminatorVerifierRefusesByName` ("E3 one rd twice"), `TestATerminatorLearnedByEvpnIsPlacedWithItsRDAndTargets`; tests/52-evpn-access "The Leaf Receives The VNI From The Group's VTEP" (RD 10.254.1.1:101, RT 65000:999, which neither side derives) |
| EVPN-7 | The remote VTEP of a VNI is the address of a received IMET route's PMSI tunnel with ingress replication; the UP sets it on the terminator | rfc8365 sec 9; FRR evpn | done | `TestFloodEvent`, `TestEvpnRemotesFollowTheFloodEntries`, `TestTheOneRemoteRule`, `TestVxlanRemoteLearnedByEvpn`; tests/52-evpn-access "Both Members Learn The Leaf As The Remote" |
| EVPN-8 | A VNI with more than one remote VTEP forwards to none and says so in the terminator's state; withdrawal of the last leaves the tunnel down, not deleted | ADR 0091 point 4; rule 8a | done | `TestTheOneRemoteRule`, `TestATerminatorsMembersStateIsTheirReports`, `TestTheLastRemoteIsHeldForGracefulRestart` (the withdrawal held for graceful restart, ADR 0091 amendment point 5); tests/52-evpn-access "A Withdrawn Remote Leaves The Tunnel With None And Every Session", "A Second Remote Forwards To None And Says So", "A bgpd Restart Under Graceful Restart Keeps The Remote" |
| EVPN-9 | Dynamic VTEP and MAC learning are off on the kernel mirror device, and it forwards nothing | FRR evpn "learning" | done | `TestEnsureEvpnMirror`; tests/52-evpn-access "The Mirror Forwards Nothing" |
| EVPN-10 | Both members of a group originate the IMET route with the same VTEP address and both learn the remote; a switchover moves only the route to the address | rule 10; ADR 0069 point 2 | done | `TestEvpnRemotesFollowTheFloodEntries` (the own VTEP is no remote), `TestAdoptKeepsTheRemoteLearnedByEvpn`, `TestNoRemoteIsGivenBeforeTheStackHasRead`; tests/52-evpn-access "Both Members Learn The Leaf As The Remote", "Switchover To up2 Moves The VTEP And Keeps Every Session", "Switchover Back To up1 Moves The VTEP Back" |
| L2GW-1 | A static map cross-connects every C-VLAN of an access S-VLAN (or range) to a handoff group, transparent or with the outer tag translated | v0 docs/configuration/l2gw.md | done | `TestAStaticCircuitIsItsTransparentLine`, `TestAnL2gwCircuitIsPlacedWithItsArming`; tests/53-l2gw "Every Subscriber Reaches The Retail BNG Through The Gateway" (S-VLANs 10 and 11 by the static map); tests/54-l2gw-vxlan "Every Subscriber Reaches The Retail BNG Through Both Tunnels" |
| L2GW-2 | A dynamic line is created by its first DHCP message or by its first frame of any ethertype, per range | v0 l2gw.md "trigger" | done | `TestATriggerIsReadFromItsFrame`, `TestAnL2gwCircuitIsArmedOnItsParent`; tests/53-l2gw "Every Subscriber Reaches The Retail BNG Through The Gateway" (DHCP lines on dh, PPPoE lines made by their PADI on pk) |
| L2GW-3 | The line's identity is its access circuit and S and C VLAN tuple, never its MAC | v0 l2gw.md "Line identity" | done | `TestCircuitVariableNamesTheAccessCircuit`; tests/53-l2gw "A Line Is Named By Its Circuit And Tags" |
| L2GW-4 | The handoff group comes from AAA, else the circuit's default, else the line is rejected; egress VLANs from AAA, else the group's allocator | v0 l2gw.md "How the exit interface is chosen" | done | `TestTheAllocatorGivesEachLineItsOwnPair`, `TestTheL2gwViewHoldsAnAAAAnswer`; tests/53-l2gw "Each Line Leaves With The Pair AAA Or The Allocator Gave It" |
| L2GW-5 | A first-frame punt is suppressed per tuple for a hold time, and a rejected line backs off before it may trigger again | v0 l2gw.md "Punt storm protection", "Teardown" | done | `TestARefusedLineBacksOff`; osvbng-vpp perf/l2gw-baseline.sh "held" (one punt per tuple per 5 s, the rest counted held) |
| L2GW-6 | A line's trigger frame is dropped, DHCP-triggered or packet-triggered alike; the protocol's own retransmission takes the installed line (v0 replayed a DHCP trigger; ADR 0091 amendment for #634 point 3) | v0 l2gw.md "Lifecycle"; rfc2131 4.1; rfc8415 18.2.1 | done | tests/53-l2gw "Every Subscriber Reaches The Retail BNG Through The Gateway" (each line established by its client's retransmission; the trigger is dropped, ADR 0091 amendment for #634 point 3) |
| L2GW-7 | Accounting Start, interims with per-line counters in both directions, Stop; the resolved handoff group and VLANs reported in accounting | v0 l2gw.md "AAA attributes", "Lifecycle" | done | tests/53-l2gw "Each Line Leaves With The Pair AAA Or The Allocator Gave It", "An Interim Carries Each Line's Counters"; `TestAnL2gwLineIsOneAddKeyedByItsTuple` (the per-line counters) |
| L2GW-8 | An idle timeout ends a line with no traffic in either direction; Disconnect and the operator end a line; no CoA | v0 l2gw.md "Idle timeout", "Lifecycle" | done | tests/53-l2gw "An Idle Line Ends After Its Idle Timeout", "A Disconnect Ends A Line", "A CoA On A Line Is Refused" |
| L2GW-9 | A line survives a CP restart and a switchover with no re-authentication and no second Start | v0 l2gw.md "Persistence"; rule 10 | done | tests/53-l2gw "Switchover To up2 Keeps Every Line", "Switchover Back To up1 Keeps Every Line", "A CP Restart Keeps Every Line"; tests/54-l2gw-vxlan the same three |
| L2GW-10 | An access circuit and a handoff may be a port or a VXLAN terminator, statically or EVPN signalled | v0 l2gw.md "VXLAN overlay NNIs" | done | tests/54-l2gw-vxlan "Both Members Hold The Static Access Tunnel And Learn The Handoff's Remote", "Every Subscriber Reaches The Retail BNG Through Both Tunnels" |
| L2GW-11 | A line is one S-VID, or one S-VID and C-VID pair, of an access circuit, mapped one to one to its line; the circuit's tag stack says which | TR-101 R-193; 2.5.1 (1:1 users: "The S-Tag/C-Tag pair must be unique") | done | `TestTheL2gwVerifierRefusesByName` (L2: one S, or an S and any C), `TestAnL2gwLineIsOneAddKeyedByItsTuple` |
| L2GW-12 | Toward the access, a line's frames leave with its S-Tag, or its S-Tag and C-Tag, whatever tags the handoff side carried | TR-101 R-190, R-191 | done | `TestAnL2gwLineIsOneAddKeyedByItsTuple`; tests/53-l2gw "Every Subscriber Reaches The Retail BNG Through The Gateway" (downstream verified on every line) |
| L2GW-13 | A static map passes the inner tag through as received, so a business user's 802.1Q tag stays the C-Tag end to end; only the outer is kept or translated | TR-101 2.5.1 (business TLS users: "The 802.1Q tag value must be preserved as the C-Tag"), 2.10 | done | `TestAStaticCircuitIsItsTransparentLine`; tests/53-l2gw "Every Subscriber Reaches The Retail BNG Through The Gateway" (C-VLAN 100 kept on the static map) |
| L2GW-14 | The outer tag toward a handoff is 802.1ad unless the handoff group says 802.1Q; toward the access it is the circuit's own | TR-101 2.5 (the V interface an 802.1ad provider network port); TR-459 R-139 | done | `TestTheLineIsBuiltFromItsRecord` (the handoff's TPID), `TestAnL2gwLineIsOneAddKeyedByItsTuple` |
| L2GW-15 | An egress S and C pair names one line on a handoff at a time: the allocator never hands out a pair a line holds, and an AAA pair another line holds is refused | TR-101 2.5.1 (1:1 uniqueness), R-52 | done | `TestTheAllocatorGivesEachLineItsOwnPair`, `TestTheL2gwViewHoldsAnAAAAnswer`, `TestTheL2gwVerifierRefusesByName` (L9, a handoff range over a static egress) |
| L2GW-16 | With no line on an armed tuple, the UP redirects its first frame to the CP: any ethertype on a packet-triggered circuit, a DHCPv4 or DHCPv6 message on a DHCP-triggered one; nothing else of an L2GW circuit is redirected | TR-459 4.5.2 steps 1 and 3 ("a data trigger packet"), R-46, R-52 | done | `TestATriggerIsReadFromItsFrame`; osvbng-vpp perf/l2gw-baseline.sh "held"; tests/53-l2gw "Every Subscriber Reaches The Retail BNG Through The Gateway" |
| L2GW-17 | A redirected trigger carries the access interface information: the circuit it arrived on and its tags | TR-459 R-47 ("control packets: DHCP, PPP, RA, data-trigger"), A.3 | done | `TestATriggerIsNamedByItsArmedCircuit` |
| L2GW-18 | Redirected triggers are rate limited at the UP: node wide by the punt policer, and per tuple by L2GW-5's hold | TR-459 R-54 and its note ("control packets include data-trigger packets") | done | `TestARefusedLineBacksOff`; osvbng-vpp perf/l2gw-baseline.sh "held" |
| L2GW-19 | A line forwards nothing until the CP has authenticated it and the UP has installed it | TR-459 4.5.11 steps 2 to 4 | done | tests/53-l2gw "Nothing Terminates Here And Every Line Is A Session"; osvbng-vpp perf/l2gw-baseline.sh "held" (nothing of an armed tuple crosses) |
| L2GW-20 | The Access-Request of a packet-triggered line identifies it by the arrival alone (the circuit, its tags, the NAS-Port-Id), with no DHCP option | TR-459 A.3 | done | `TestATriggerIsReadFromItsFrame` (no evidence from a packet trigger); tests/53-l2gw "A Line Is Named By Its Circuit And Tags" |

## Options the spec leaves open, and the choice

Six decisions, put to Brandon with the facts above and decided on
2026-12-07 (the question tool). ADR 0091 records them.

1. **The dataplane of a circuit inside VXLAN.** Stock VPP decapsulates
   into l2-input or a drop only, and its decap key holds the remote
   VTEP, so a remote that changes means deleting the tunnel and
   everything stacked on it. v0 put a loopback headend between the
   circuits and the tunnel (osvbng_tunnel: two nodes per packet, the
   tunnel re-created under it). Chosen: **a patch to VPP's vxlan
   plugin** in osvbng-vpp: a decap next into ethernet-input, the remote
   VTEP changed in place (one call, rule 12), and the receive and
   transmit fixes of VXL-2, VXL-4 and VXL-6. The circuits are
   sub-interfaces of the tunnel itself and no node is added to the
   path. Rejected: v0's headend (two nodes, about 500 lines) and a
   VXLAN plugin of our own (about 800 lines).
2. **How the UP learns a remote VTEP.** zebra needs a kernel VXLAN
   device per VNI to advertise it either way, and installs each
   remote VTEP on it as an FDB flood entry. Chosen: **netlink on the
   mirror device**, v0's mechanism on the agent's existing netlink
   reader (ADR 0038 dropped ZAPI and BMP for routes). Rejected: BMP
   from bgpd (a listener and an EVPN route parser for the same fact).
3. **The service type.** rfc8214's EVPN-VPWS is the standard
   point-to-point service; FRR does not originate it and the fabrics
   v0 met carry each NNI as a VLAN-based L2VNI. Chosen: the
   VLAN-based service with type-3 routes and ingress replication
   (rfc8365 9), as v0. Recorded as a choice, not decided by the
   question tool: no alternative is buildable on FRR.
4. **RD, RT and several remotes.** Chosen: **auto-derived by default,
   with an optional RD and import and export RTs per VNI** (v0's
   docs name the interop friction its auto-only rendering caused),
   and **one remote per VNI**: more than one forwards to none and is
   reported (rule 8a). Rejected: auto only; ingress replication to
   several remotes (a multipoint service no suite asks for).
5. **The L2GW.** Chosen: **a frontend of the admission pipeline whose
   entity is an L2gwCircuit, and a fresh osvbng-vpp plugin**. Identity,
   AAA, placement, accounting, Disconnect, the journal and the
   group's projection are the core's (v0 re-implemented them in
   about 2,000 lines of internal/l2gw). The plugin holds the circuit
   table, the S and C rewrite, per-worker counters and the dampened
   first-frame punt. Static maps are configuration rendered as the
   same entity. The RADIUS attributes are Veesix vendor types 5, 6
   and 7 (Veesix-L2GW-Handoff-Group, -SVLAN, -CVLAN; v0 used the
   documentation number 32473). Rejected: a component beside the
   pipeline as v0; VPP's l2 xconnect (two sub-interfaces per line,
   and the trigger still needs a node).
6. **QoS inside VXLAN.** The port tree (ADR 0060) is rooted at a
   DataplanePort. Chosen: **a port tree on a terminator is refused at
   commit by name**, per-session QoS works where it needs no tree.
   v0 had no HQoS on its headend.

And the order: the VXLAN terminator first, then EVPN, then L2GW, each
its own issue and suite.

Also chosen, from the sources and not put as a question: the VTEP
address is the group's local address (ADR 0069 point 2 was written
for "a later service that terminates on a group-owned address"), so
the terminator's underlay instance is that address's instance; the
destination UDP port is a leaf with 4789 as its default (VXL-3, the
RFC's SHOULD); a circuit's MTU is derived from the underlay, where v0
made the operator set 1508 by hand.

## v0 behavior and audited defects

What v0 did: a `vxlan:` interface (src-interface, dst, vni,
`signaling: evpn`) became a VPP vxlan tunnel (VxlanAddDelTunnelV3)
whose decap next was osvbng_tunnel's node; a `pseudowire:` loopback
was bound to it as the headend the subscriber groups parented on.
With EVPN, pkg/evpnmgr made a kernel vxlan device (`evpn-<vni>`,
nolearning) enslaved to an empty bridge (`evbr-<vni>`) in the
dataplane namespace, watched AF_BRIDGE neighbour updates for the
flood entries zebra installs, and re-created the VPP tunnel with the
learned destination; a withdrawal reverted it to a blackhole
placeholder. HA: the same VTEP loopback on both nodes, its /32 in
the SRG `networks`. l2gw: internal/l2gw (component, trigger,
allocator, static, restore, ha) and the osvbng_l2gw plugin.

Defects the rewrite must not reproduce:

1. The tunnel was re-created on every learned remote (rule 12): a
   delete and an add with the headend rebound in between.
2. One remote per VNI was assumed and whichever arrived was
   programmed; two remotes were not detected.
3. RD and RT were not configurable.
4. Underlays in the default VRF only.
5. The anycast VTEP broke if `redistribute connected` covered its
   loopback (v0's docs carry a warning). Here the address is held by
   bng_srg, not on a kernel interface, and advertised by the group's
   state alone (VXL-10 proves it under `redistribute connected`).
6. The headend's MTU was the operator's arithmetic (1508 for QinQ
   PPPoE).
7. l2gw duplicated AAA, accounting, persistence and HA beside the
   subscriber path, with its own restore from the operational
   database.

## Oracles and real equipment

- v0's suites put bngblaster 0.9.30 behind a Linux VXLAN device:
  `ip link add vxlan-acc type vxlan id 10101 local A remote B dstport
  4789`, bridged to a veth whose other end is bngblaster's access
  interface, on a 9000-byte link. Linux sends the frames bngblaster
  writes, tags included, as the inner frame, so the circuits' tag
  stacks are exercised by bngblaster's own VLANs.
- For EVPN the leaf is FRR with the same device as an L2VNI under
  `advertise-all-vni` (suites 46 to 50). FRR derives RD and RT on
  both sides, so the suites never exercised a vendor's derivation;
  the override is proven by setting values the auto-derivation would
  not produce on one side.
- The VPP behaviours above are from the source at v26.06 and are
  verified on the rig by the build issues.

## No-lock-in and resilience answers

- A second access protocol: a circuit inside a terminator is an
  ordinary circuit; IPoE, PPPoE, the LAC and the L2GW frontend use it
  with no code of their own.
- A second transport: the terminator is one parent kind of the
  composed handover (ADR 0028); an MPLS pseudowire headend is the
  other parent kind, its own entity, and tags inside either are the
  same stack.
- A non-VPP UP: the contract names the terminator (VNI, network
  instance, local address, remote or EVPN, UDP port) behind a
  transport capability; the patch, the mirror device and the
  sub-interfaces are the VPP driver's.
- Policy: the UDP port, the RD and RTs, the handoff group and the
  egress VLANs are the operator's or AAA's; the one-remote rule is a
  refusal, not a choice made for the operator.
- Resilience: the terminator, its circuits and their sessions or lines
  are projected to every member of the group; a group state change
  moves only the VTEP address's route; both members learn the remote
  and originate the IMET route; nothing protocol-specific runs on a
  switchover. A CP failover changes nothing on the UPs (the
  terminator is configuration, the sessions are in the journal).

## Exit

Three build issues, in order, each with its own suite and a two-UP
switchover both ways (vbng #632, #633, #634):

1. The VXLAN terminator with a static remote: the osvbng-vpp patch, the
   contract entity and capability, the YANG, the CP reconciler, the
   driver; IPoE, PPPoE and the LAC on circuits inside it. v0 suites
   42 to 45. VXL-1 to VXL-12.
2. EVPN type-3 discovery: the l2vpn-evpn family in the routing YANG
   and the FRR render, the mirror device, the agent's FDB watch, the
   one-remote rule. v0 suites 47 to 50. EVPN-1 to EVPN-10.
3. The L2GW: the osvbng-vpp plugin, the frontend, the YANG, the RADIUS
   attributes, static maps, both triggers, the idle timeout, on ports
   and inside VXLAN. v0 suites 38 to 40, 40-l2gw-vxlan and 46. L2GW-1
   to L2GW-10 and the rows its research adds.
