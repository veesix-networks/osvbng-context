# Research note: OSPFv3 in the network instance (rfc5340, rfc7166, ospf6d)

Written before implementation, per ADR 0024.

- Issue: vbng #420
- Phase 1 step or work package: the routing work package of
  design/v0-parity-plan.md; the IPv6 transport of ADR 0057's second
  amendment for #403 (the VPN-IPv6 next hop is the member's IPv6
  loopback over an IPv6 LSP that LDP's IPv6 family distributes)
- Feeds ADRs: a new ADR for the tree's and the contract's shape,
  grilled and written in the session

## Question

The label switched core's IPv6 transport has no IGP. OSPFv2 carries
every member's IPv4 loopback and links with no static route, but
every IPv6 loopback a member must reach is a per-UP line in the
static-route list: three in tests/25, four in tests/31 (each member's
route to the PE's loopback and, because a member imports the other
member's VPN-IPv6 export and a VPN route's next hop resolves over a
labelled path only, to the other member's loopback; the default route
is no LSP). Every PE, P and member a core adds is another per-UP line
on every member, which is what v0's static-only IPv6 would have been
at scale. This note reads rfc5340 and the authentication trailer of
rfc7166, measures FRR 10.7.1's ospf6d in a container against the
lab's P and PE shape, and settles what the tree, the contract and the
driver carry so tests/25 and tests/31 lose their IPv6 statics.

## Sources read

- rfc5340 (`research/specs/rfc/rfc5340.txt`, fetched 2026-11-17): 2.1
  (per-link, not per-subnet: an interface connects to a link, lines
  256 to 271), 2.2 (addressing semantics removed; Router ID, Area ID
  and Link State ID stay 32 bits and are not IPv6 addresses; neighbors
  identified by Router ID, 273 to 302), 2.4 (Instance ID: multiple
  instances on one link, 323 to 351), 2.5 (packets are sent from the
  interface's link-local address; a router learns its neighbors'
  link-local addresses and uses them as next hops; link-local
  addresses MUST NOT appear in inter-area-prefix, AS-external, NSSA or
  intra-area-prefix LSAs, 353 to 377), 2.6 (authentication removed
  from the protocol: no AuType, no authentication fields in the area
  or interface data structures; integrity by IPsec AH and ESP per
  rfc4552, 379 to 402), 2.11 (neighbors by Router ID; 0.0.0.0 is
  reserved and SHOULD NOT be used, 587 to 600), 4.1.1 (the area data
  structure), 4.1.2 (the interface data structure: Interface ID,
  Instance ID "should default to 0", the link-local source address,
  one metric per interface, AuType and key gone, interface states and
  the DR election unchanged from rfc2328 9.1 to 9.4, 806 to 876),
  4.2.1.1 (hello: Interface ID copied in, no network mask, 993 to
  1031), 4.2.2 (receiving: destination one of the interface's unicast
  addresses or AllSPFRouters or AllDRouters; next header 89; the Area
  ID and Instance ID must match the receiving interface's or the
  packet is discarded; neighbors looked up by Router ID, 1046 to
  1160), 4.8.2 (the next hop is the neighbor's link-local address from
  its link-LSA or its hello's source, 2586 to 2609), 5 (security: IPsec
  per rfc4552, 2863 to 2885).
- rfc7166 (`rfc7166.txt`, fetched 2026-11-17): 2.1 (the AT-bit MUST be
  set in Hello and Database Description packets when the trailer is in
  use, lines 275 to 303), 3 (the security association: key id, the
  algorithm, the key; key storage, 420 to 460), 4.1 (HMAC-SHA-256 MUST
  be supported and MUST be the default; HMAC-SHA-1 SHOULD, HMAC-SHA-384
  and HMAC-SHA-512 MAY, 630 to 648), 4.1.1 (the 64-bit sequence number
  MUST increase and a received one MUST be greater than the saved one,
  525 to 545), 4.5 (a trailer that does not verify: the packet MUST be
  discarded and an error SHOULD be logged; the sequence number stored
  per packet type, 850 to 870).
- rfc4552 (`rfc4552.txt`, fetched 2026-11-17), read for rfc5340 2.6's
  reference: AH or ESP in transport mode with manual keying per link.
  ospf6d offers none of it (ospfv3.md below); recorded as not chosen.
- rfc5838 (`rfc5838.txt`, fetched 2026-11-17), read for the "one OSPF
  container with address families" option: address families by
  Instance ID ranges (section 2). FRR 10.7.1's ospf6d carries IPv6
  unicast only and ospfd carries IPv4; ospfv3.md says nothing of
  rfc5838. Recorded as the model we do not follow.
- rfc7552 (`rfc7552.txt`, fetched 2026-11-17; cited by ADR 0057's
  amendment and research/vpnv6.md without a copy in the corpus until
  now): 5.1 (LDP Link Hellos MUST be sent from the link-local address
  to ff02::2, hop limit 255, lines 467 to 476), 5.2 (targeted hellos
  MUST NOT use link-local addresses, 516 to 517), 7.1 (an LSR MUST NOT
  allocate or advertise FEC bindings for link-local or IPv4-mapped
  addresses, 866 to 869), 7.2 (the next hop to peer mapping uses the
  routing next hop address and the next hop interface, since IGPs use
  link-local next hops that may repeat across links, 925 to 943).
- rfc2328 (`rfc2328.txt`, fetched 2026-11-17), where rfc5340 inherits
  it: 9 (the interface data structure: HelloInterval,
  RouterDeadInterval, Router Priority, lines 3205 to 3250), 9.1 to 9.4
  (interface states and the DR election, unchanged per rfc5340
  4.1.2), 9.5 and 10.5 (a hello is accepted only when HelloInterval
  and RouterDeadInterval match the receiving interface's), 16.1.1 (the
  next hop calculation rfc5340 4.8.2 adapts).
- FRR 10.7.1 user manual, `research/specs/frr/ospfv3.md`: `router
  ospf6 [vrf NAME]`, `ospf6 router-id`, `log-adjacency-changes`,
  `distance`, `auto-cost reference-bandwidth` ("MUST be consistent
  across all routers within the OSPF domain", line 97), `maximum-
  paths` (default 64), the interface commands (`ipv6 ospf6 area
  <A.B.C.D|(0-4294967295)>`, `cost`, `hello-interval` default 10,
  `dead-interval` default 40, `priority` default 1, `network
  (broadcast|point-to-point|point-to-multipoint)`, no NBMA for IPv6,
  `passive`, `mtu-ignore`, `ifmtu`, `instance-id (0-255)` in the
  sample at line 1022), `redistribute <...> [metric-type] [metric]
  [route-map]`, `default-information originate [always|metric|metric-
  type|route-map]`, and the authentication trailer section (lines 600
  to 840: "support for RFC7166"; MD5 and HMAC-SHA-256 internally, the
  rest through openssl; the manual key `ipv6 ospf6 authentication
  key-id (1-65535) hash-algo <...> key WORD` and the keychain form,
  mutually exclusive; the `authInfo` block of `show ipv6 ospf6
  interface X json` with its tx and rx drop counters).
- FRR source at the clone `~/osvbng-dev/frr` (03a9bf2b9a):
  `ospf6d/ospf6_interface.c` 215 and 2393 (the instance id defaults to
  0 and is an interface command); `ldpd/lde_lib.c` 266 to 293 (a FEC's
  next hop is keyed by address and ifindex, rfc7552 7.2);
  `ldpd/interface.c` 226 and 364 (the interface's link-local address
  is what IPv6 discovery needs); `tools/frr-reload.py` 274 (`router
  ospf6` is a context of its own, so the delta is computed per process
  as for `router ospf`).
- The lab's shape: `tests/25-l3vpn/config/{p1,pe}/frr.conf` and
  `tests/31-vrf-leaking/config/{p1,pe}/frr.conf` (OSPFv2 point-to-point
  with message-digest on the links, passive loopbacks, hello 1 and
  dead 4; the IPv6 loopbacks by statics), `tests/lib/frr-core-daemons`
  (no ospf6d today), `docker/frr-daemons` (the UP image starts ospf6d,
  so the VPP driver already advertises OSPFV3).
- v0 at osvbng HEAD: `templates/frr/ospf6.tmpl` (per-VRF instances
  since #348, the trailer since #345, the template since #71),
  `pkg/config/protocols/ospf6.go`, `pkg/config/validate_ospf_vrf.go`,
  `tests/01-smoke/config/bng1/osvbng.yaml` and
  `tests/01-smoke/config/corerouter1/frr.conf`.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| OSPF6-1 | OSPFv3 runs per link: an interface joins an area, and a router with several interfaces on one link is still one router | rfc5340 2.1, 4.1.1, 4.1.2 | done | TestRenderPlacesProtocolsPerUP; tests/25 "OSPFv3 Adjacencies Form Across The Core" |
| OSPF6-2 | Router ID and Area ID are 32-bit values written as dotted quads, never IPv6 addresses; the Router ID 0.0.0.0 is reserved and SHOULD NOT be used; neighbors are identified by Router ID | rfc5340 2.2, 2.11 | done | TestApplyRefusals (a router id that is not a dotted quad); tests/25 "A Router Id Change Takes Effect After The Driver Clears The Process" (the P knows the member by its new id) |
| OSPF6-3 | Protocol packets are sent from the interface's link-local address, and the next hop of a route learned over a link is the neighbor's link-local address on that link | rfc5340 2.5, 4.8.2 | done | tests/25 "OSPFv3 Adjacencies Form Across The Core", tests/31 "OSPFv3 Adjacencies Form Across The Core" (the far loopbacks via the P's link-local address) |
| OSPF6-4 | Link-local addresses MUST NOT be advertised in inter-area-prefix, AS-external, NSSA or intra-area-prefix LSAs | rfc5340 2.5 | n/a | ospf6d's own LSA origination; nothing of ours advertises a prefix |
| OSPF6-5 | Authentication is not in the protocol: no AuType, no authentication in the area or interface data structures; integrity comes from IPsec (rfc4552) or the authentication trailer (rfc7166) | rfc5340 2.6, 4.1.2, 5 | done | TestRenderPlacesProtocolsPerUP (an area with its id alone, the trailer on the uplink, none on the loopback) |
| OSPF6-6 | Routers using the trailer MUST set the AT-bit in Hello and Database Description packets | rfc7166 2.1 | n/a | ospf6d's; measured below, the adjacency with the trailer forms and a wrong key is dropped |
| OSPF6-7 | Implementations MUST support HMAC-SHA-256 and MUST use it as the default algorithm; HMAC-SHA-1 SHOULD, HMAC-SHA-384 and HMAC-SHA-512 MAY be supported | rfc7166 4.1 | done | TestRenderPlacesProtocolsPerUP (the default rendered as hmac-sha-256); tests/25 "OSPFv3 Adjacencies Form Across The Core" (the P and the PE keyed hmac-sha-256) |
| OSPF6-8 | A packet whose authentication data does not match MUST be discarded; the sequence number MUST increase and a received one MUST be greater than the stored one | rfc7166 4.1.1, 4.5 | n/a | ospf6d's; measured below (rxPktDrop counts, the neighbor never forms) |
| OSPF6-9 | Every interface has an Instance ID defaulting to 0; a packet whose Area ID or Instance ID does not match the receiving interface's is discarded | rfc5340 2.4, 4.1.2, 4.2.2 | done | no instance-id leaf (ADR 0059 point 3), every interface ospf6d's instance 0 on both ends: tests/25 "OSPFv3 Adjacencies Form Across The Core" |
| OSPF6-10 | A hello is accepted only when its HelloInterval and RouterDeadInterval match the receiving interface's | rfc2328 10.5 by rfc5340 4.2.2.1 | done | the per-interface `hello-interval` and `dead-interval` leaves, 1 and 4 on the members and the P: tests/25 "OSPFv3 Adjacencies Form Across The Core" |
| OSPF6-11 | The reference bandwidth MUST be consistent across all routers of the domain | FRR ospfv3.md `auto-cost reference-bandwidth` | done | the global `reference-bandwidth` leaf, one value for the process, rendered by TestRenderIgpsGolden; unset in the labs (the stack's default on every router) |
| OSPF6-12 | LDP binds labels to an IGP route whose next hop is a link-local address by matching the next hop address and interface against the peer's; link hellos are sent from the link-local address; no FEC binding is advertised for a link-local address | rfc7552 5.1, 7.1, 7.2 | done | tests/25 "The Members Hold The IPv6 Transport Labels In VPP" (the label on the OSPFv3 route to the PE's loopback) |
| OSPF6-13 | A router-id change on a running process takes effect only after the process is cleared (`clear ipv6 ospf6 process`; ospfd likewise `clear ip ospf process`) | FRR 10.7.1 measured; ospf6d/ospf6_top.c 820 and ospfd/ospf_vty.c 267 at 03a9bf2b9a | done | TestRouterIdChangeClearsTheProcess; tests/25 "A Router Id Change Takes Effect After The Driver Clears The Process" |
| OSPF6-14 | A passive interface's prefixes are advertised while no hello is sent on it | FRR ospfv3.md `ipv6 ospf6 passive` | done | tests/25 "OSPFv3 Adjacencies Form Across The Core" (the PE's /128 from its passive loopback; the P holds no neighbor on a loopback) |
| OSPF6-15 | Every member's IPv6 loopback, the VPN-IPv6 next hop, is reachable by a route LDP's IPv6 family bound a label to, so the IGP carries it | rfc4659 4; research/mpls-l3vpn.md MPLS-15; research/vpnv6.md V6VPN-11 | done | tests/25 "The IPv6 Pools Are VPN-IPv6 Routes With The IPv6 Loopback Next Hop", "The Core PE Follows The Switchover To up2"; tests/31 "The Backup Member's Default Instance Reaches The Pools Through The Active", with no IPv6 loopback static in either suite |

## Options the spec leaves open, and the choice

1. **The tree's shape.** (a) A second protocol identifier OSPFV3 with
   its own `ospfv3` container of the OSPF container's shape (user
   planes with their router ids, global, areas with interfaces); (b)
   one OSPF container with address families, rfc5838's model. Choice
   (a): the stack runs two daemons, each with its own process, router
   id, reload context (frr-reload.py 274) and clear command; rfc5838
   is an extension ospf6d does not implement; the contract already
   carries `Ospf6Instance` beside `OspfInstance` and the UP's renderer
   prints it (igp.conf golden); OSPFv2 and OSPFv3 on one interface are
   two interface entries in two protocols, as FRR has them. The
   grouping of the OSPFv2 container is reused where the leaves are the
   same (user planes, redistribute, default information, the interface
   knobs) and differs where the protocol differs (below). To the
   grill.
2. **The contract.** `Ospf6Instance` as drafted at step 8 (vrf_id,
   router_id, the process knobs, areas with interfaces, the trailer's
   key id, hash and key per interface) is what the measurements need;
   nothing is added. The gate: `Capabilities.routing_protocols` OSPFV3
   is advertised by the VPP driver from `show daemons` (docker/frr-
   daemons starts ospf6d) and by the mock.
3. **Authentication.** OSPFv3 has no area authentication (rfc5340
   2.6: removed from the area data structure), so the OSPFv3 area has
   its id alone, and the interface carries the trailer's manual key:
   key id (1 to 65535), hash algorithm, key. The keychain form is not
   modeled (no key chain in the tree; one key per interface is what
   the labs and v0 ran). IPsec is not offered by ospf6d. The hash
   enumeration is MD5, HMAC_SHA_1, HMAC_SHA_256, HMAC_SHA_384,
   HMAC_SHA_512 with HMAC_SHA_256 the default (OSPF6-7); all five are
   accepted by the pinned image (an openssl build, measured).
4. **Instance ID.** Not modeled: every interface is instance 0
   (rfc5340 4.1.2's default), which is what one OSPFv3 community per
   link needs. A leaf when a link must carry two.
5. **The lab's P and PE.** They run OSPFv3 with the trailer
   (hmac-sha-256, key id 1) as they run OSPFv2 with message-digest, so
   the suites prove the authenticated adjacency the operator will
   configure; `tests/lib/frr-core-daemons` gains ospf6d.
6. **The static-route list after the IGP.** The IPv6 loopback statics
   of tests/25 and tests/31 go (the members', the P's and the PE's
   loopbacks and links ride OSPFv3). The per-UP default routes of
   tests/31 (0.0.0.0/0 and ::/0 to the member's P link) stay: they are
   the member's default, redistributed into BGP for the leak (ADR 0058
   point 3), not the IGP's business.
7. **A router-id change (OSPF6-13).** Found while measuring: ospf6d
   and ospfd both keep the old router id after a reload and print
   "For this router-id change to take effect run the clear ... process
   command". The CP classifies the change entity-disruptive already
   (design/routing.md impact classes) but the UP's driver never
   clears, so today an OSPFv2 router-id change does not take effect
   on the UP: a defect fixed in this session. The driver runs `clear
   ip ospf [vrf X] process` and `clear ipv6 ospf6 [vrf X] process`
   after a reload in which that instance's router id changed, and
   nothing otherwise (the clear drops every adjacency of the process,
   which is what entity-disruptive promised).
8. **VRF instances.** `router ospf6 vrf X` with an interface of the
   VRF runs (measured); the YANG admits OSPFV3 on any network
   instance as it admits OSPF, the renderer skips an instance whose
   VRF device is not there yet (the existing `vrfMissing` path). The
   labs prove the default instance; a VRF's OSPFv3 waits for a suite.
9. **Network type and timers.** The operator's, as OSPFv2: the labs
   use point-to-point with hello 1 and dead 4 on the uplinks (the
   same values as OSPFv2, OSPF6-10), passive loopbacks; the stack's
   defaults otherwise (broadcast, 10 and 40).

## v0 behavior and audited defects

v0 at osvbng HEAD rendered `router ospf6 [vrf X]` from
`templates/frr/ospf6.tmpl` (router id, log-adjacency-changes,
auto-cost reference-bandwidth, maximum-paths, distance, redistribute
connected, static, bgp, default-information, and per interface area,
passive, cost, network, bfd, hello-interval, dead-interval,
mtu-ignore, priority and the trailer's key-id, hash-algo and key),
from `pkg/config/protocols/ospf6.go`; the osvbng contract's
`Ospf6Instance` carries that shape and the FRR driver's renderer
already prints it (igp.conf golden at #176, never on a lab until this
issue). Audited defects, not to reproduce:

1. The BNG's IPv6 loopback never rode OSPFv3: tests/01-smoke's bng1
   had no IPv6 address on loop0 at all and put only the core link in
   ospf6, so OSPFv3 proved an adjacency and nothing that depended on
   it (no IPv6 transport existed; v0 had no VPNv6); the core router
   ran `no ipv6 forwarding`. osvbng's loopback is in the IGP on every
   member because the VPN-IPv6 next hop needs it (OSPF6-15).
2. The interface set of MPLS and LDP was derived from the IGP's
   interfaces (ADR 0057 context, points 5 and 6): nothing in osvbng
   derives one protocol's interfaces from another's; OSPFv3 lists its
   own.
3. The per-VRF OSPFv3 instance (#348) landed with a render test and
   `validate_ospf_vrf.go` (an interface in both the global and a VRF
   instance refused by name) and was never on a lab.
4. No `clear ipv6 ospf6 process` after a router-id change: v0
   regenerated frr.conf and reloaded, the same gap as option 7, found
   now.
5. Interface names in the yaml resolved by name at apply time and
   skipped silently when absent (the step 8 audit): osvbng's verifier
   refuses an interface that is not the instance's.

## Oracles and real equipment

FRR 10.7.1 (quay.io/frrouting/frr:10.7.1, the lab's P and PE and the
UP image's own FRR) is the oracle and the stack at once; bngblaster
is not involved. Measured on 2026-11-17 in a containerlab rig of
three routers (r1 the member's shape in the renderer's spelling, r2
the P, r3 the PE; tests/lib/frr-core.sh as the entrypoint with ospf6d
added to the daemons; OSPFv2 with message-digest, OSPFv3 with the
trailer, LDP in both families with dual-stack prefer ipv4, as the
labs):

1. The adjacencies form Full in under ten seconds on point-to-point
   links with `ipv6 ospf6 authentication key-id 1 hash-algo
   hmac-sha-256 key ...`, hello 1 and dead 4 (OSPF6-6, OSPF6-10).
2. The route to the remote loopback on r1: `O>* 2001:db8:fe::100/128
   [110/20] via fe80::a8c1:abff:fe58:4358, eth1, label 19` in FRR and
   `encap mpls 19 via fe80::... dev eth1 proto ospf metric 20` in the
   kernel (OSPF6-3, OSPF6-12). The kernel protocol is `ospf` (188,
   above RTPROT_STATIC), so `kernelnet.IsDynamic` counts it and the
   instance's status reads connected (RT-13) with no change.
3. `show mpls ldp ipv6 binding` (that spelling; `binding ipv6` is not
   a command) lists every OSPFv3 route with a local and a remote
   label in use; discovery is `ipv6 10.254.0.3 Link eth1` over
   link-local hellos; the session is the IPv4 one (OSPF6-12). No
   binding for a link-local prefix is listed.
4. r2's passive loopback (/128) is reached by r1 as an intra-area
   route with no hello on lo (OSPF6-14).
5. A wrong key on r3: r2's adjacency to it is gone within the dead
   interval, `show ipv6 ospf6 interface eth2 json` reads `authInfo:
   {authType: manualkey, txPktDrop: 0, rxPktDrop: 8}` (OSPF6-8); the
   right key back, Full again in six seconds.
6. `hash-algo md5`, `hmac-sha-1`, `hmac-sha-384` and `hmac-sha-512`
   are all accepted by the pinned image (OSPF6-7).
7. `show running-config` prints the interface's OSPFv3 lines in the
   order area, authentication, dead-interval, hello-interval, network
   (passive after area on the loopback), and the process block as
   `ospf6 router-id`, `log-adjacency-changes`, `auto-cost reference-
   bandwidth`, `maximum-paths`, `redistribute ...`, `distance`,
   `default-information originate ...`. The renderer's order differs
   in the process block (redistribute, default-information, distance,
   maximum-paths); frr-reload compares sets per context, and
   `frr-reload.py --test` of the renderer's order against the running
   configuration shows an empty delta on r1 (the member's shape) and
   on r3 with every process knob set.
8. `show ipv6 ospf6 neighbor json` is `{"neighbors": [{"neighborId",
   "priority", "deadTime", "state": "Full", "ifState",
   "interfaceName", ...}]}`, the shape a lab keyword and the driver's
   show kind read.
9. `router ospf6 vrf blue` with `interface dummy0` in VRF blue and
   `ipv6 ospf6 area 0.0.0.0`: a second process runs, `show ipv6 ospf6
   vrf blue` answers; the running configuration prints the interface
   block without the VRF suffix (OSPF6-1 for a VRF).
10. `ospf6 router-id 10.254.0.11` on the running process: ospf6d
    prints "For this router-id change to take effect run the "clear
    ipv6 ospf6 process" command" and `show ipv6 ospf6` keeps
    10.254.0.1; after `clear ipv6 ospf6 process` the neighbor sees
    10.254.0.11 within six seconds. `ospf router-id` on ospfd answers
    "For this router-id change to take effect, use "clear ip ospf
    process" command" and keeps the old id the same way (OSPF6-13).
11. `redistribute static` on r3 reaches r1 as an E2 route;
    `default-information originate always metric 5 metric-type 1`
    reaches it as `E1 ::/0` with metric 25 (5 plus the path).
12. The veth's MTU is autodetected (9500 in the rig) and "MTU
    mismatch detection: enabled", as OSPFv2 checks it in Database
    Description; the lab's taps and veths agree today for OSPFv2, so
    no `mtu-ignore` is set.

## No-lock-in and resilience answers

Rule 9:

- A second access protocol: OSPFv3 is a protocol under
  network-instances beside BGP, OSPF, LDP and STATIC; no pipeline
  file, no frontend, no access code is touched.
- A second transport: the IGP names network-instance interfaces by
  id; a VXLAN, pseudowire or SR-MPLS transport adds interfaces, not
  OSPFv3 code. The link-local next hop is the kernel's and
  linux-cp's to mirror as any IPv6 next hop with an interface.
- A non-VPP UP: the contract's `Ospf6Instance` names interfaces by
  CoreInterface id and carries no FRR vocabulary; the FRR driver
  renders `ipv6 ospf6`, another driver renders its own stack. The
  router id, areas and keys are the operator's values.
- Hardcoded policy: none. The hash algorithm's default is rfc7166's
  MUST, the instance id is rfc5340's default, intervals and network
  types are the operator's with the stack's defaults.

Rule 10 (the resilience contract): the routing reconciler projects an
`Ospf6Instance` per UP that the process lists, with that UP's router
id and the interfaces present on it (an uplink on its own UP, a
loopback placed on every UP), exactly as `OspfInstance`. Nothing of it
changes on group state change: a loopback's reachability belongs to
the member, not the group; what the group flips is BGP's prefix
advertisement (ADR 0038 point 5), whose VPN-IPv6 next hop the IGP now
makes reachable on both members at once. CP failover: the committed
tree is the source and FRR on the UP keeps running without the CP (UP
survivability, ADR 0003); a switchover does not touch the IGP, which
the two suites' switchovers both ways prove with the loopbacks in
OSPFv3 and no static.

## Exit

- Unit: `internal/cp/routing` (the OSPFV3 process verified, gated,
  projected per UP, classified), `internal/routing/frr` (the clear
  after a router-id change, OSPF6-13, for ospfd and ospf6d).
- tests/25-l3vpn and tests/31-vrf-leaking with every IPv6 loopback
  static removed from the CP config, the P and the PE: OSPFv3
  adjacencies Full on the P and the PE, each member's RIB holding
  the PE's and the other member's IPv6 loopbacks as ospf6 routes with
  a link-local next hop and an LDP label, the VPN-IPv6 paths and the
  leak unchanged, the switchover both ways in both suites; suites 03
  and 21 green on the same images.
