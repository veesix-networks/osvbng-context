# ADR 0059 - OSPFv3 as a protocol beside OSPF: its own container, the rfc7166 trailer per interface, the driver clearing a process whose router id changed

- Status: Accepted (2026-11-17, Brandon, grilled in three rounds of
  ten questions on research/ospfv3.md; every recommendation taken)
- Date: 2026-11-17
- Deciders: Brandon

## Context

The label switched core's IPv6 transport has no IGP. OSPFv2 carries
every member's IPv4 loopback and links with no static route, but
every IPv6 loopback a member must reach is a per-UP line in the
static-route list: tests/25 carries two, tests/31 four, since a
member importing the other member's VPN-IPv6 export needs a labelled
route to that member's loopback and the default route is no LSP
(found on 2026-11-16 during #416). Every PE, P and member a core adds
is another per-UP line on every member (vbng #420).

What the sources fix (research/ospfv3.md, OSPF6-1 to OSPF6-15):
OSPFv3 runs per link and an interface joins an area (rfc5340 2.1);
the Router ID and Area ID stay 32-bit and are never IPv6 addresses,
0.0.0.0 is reserved (2.2, 2.11); packets leave from the link-local
address and a learned route's next hop is the neighbor's link-local
address (2.5, 4.8.2); authentication is removed from the protocol and
from the area and interface data structures, integrity coming from
IPsec (rfc4552) or the authentication trailer (rfc7166), which MUST
support HMAC-SHA-256 and MUST default to it (rfc7166 4.1); every
interface has an Instance ID defaulting to 0 (4.1.2); LDP binds
labels to an IGP route with a link-local next hop by the next hop
address and interface (rfc7552 7.2).

What was measured (2026-11-17, FRR 10.7.1 in a three-router
containerlab rig in the labs' shape): the authenticated point-to-point
adjacency forms in the renderer's spelling and `frr-reload --test`
shows an empty delta; the route to a remote loopback is `via fe80::...
dev eth1, label 19` in FRR and `proto ospf` in the kernel, and LDP's
IPv6 family lists it with labels in use; a wrong key leaves the
neighbor down with the interface's rxPktDrop counting; all five hash
algorithms are accepted; `router ospf6 vrf X` runs; and a router-id
change on ospf6d, and on ospfd alike, takes effect only after `clear
... process`, which the UP's driver never issues: an OSPFv2 router-id
change does not take effect on a UP today, a defect this ADR's
implementation fixes.

v0 rendered ospf6d from a template with the same knobs (per-VRF
instances, the trailer) but its BNG's loopback had no IPv6 address
and only the core link was in ospf6, so OSPFv3 proved an adjacency
and nothing depended on it; no clear followed a router-id change
there either.

## Decision

**OSPFv3 is a second protocol identifier, OSPFV3, with its own
`ospfv3` container in `osvbng-routing`, of the OSPF container's shape:
the user planes the process runs on with their router ids, the global
settings, the areas with their interfaces. The contract's
`Ospf6Instance` stands as drafted at step 8 and is projected per UP
as `OspfInstance` is.** In detail:

1. **The container reuses OSPF's groupings where the protocol is the
   same** (the user planes, redistribute and its policy, default
   information, the interface knobs: passive, cost, network type,
   bfd, hello and dead intervals, mtu-ignore, priority) **and differs
   where rfc5340 differs:** no `default-metric` (ospf6d has none), an
   area with its id alone (no authentication, rfc5340 2.6), and an
   interface carrying the rfc7166 manual key: `authentication-key-id`
   1 to 65535, `authentication-hash` one of MD5, HMAC_SHA_1,
   HMAC_SHA_256, HMAC_SHA_384, HMAC_SHA_512 defaulting to
   HMAC_SHA_256, and the sensitive `authentication-key`. A key id
   without a key, or a key without a key id, is a verifier error. The
   keychain form and IPsec are not modeled; a key chain tree does not
   exist and ospf6d offers no IPsec.
2. **The address-family model is rejected:** rfc5838's address
   families by instance id are not implemented by ospf6d; ospfd and
   ospf6d are two processes with two router ids, two reload contexts
   and two clear commands, so one container would be split in two by
   the projection anyway.
3. **The Instance ID is not modeled:** every interface is instance 0,
   rfc5340 4.1.2's default; a leaf lands when a link must carry two
   OSPFv3 communities.
4. **The verifier and the gate are OSPF's:** the process lists at
   least one known UP, each area interface is an interface of the
   instance, a redistribute policy exists; a UP whose capabilities
   lack OSPFV3 is refused by name. OSPFV3 is admitted on any network
   instance as OSPF is (`router ospf6 vrf X` measured); the labs prove
   the default instance and a VRF's OSPFv3 waits for a suite that
   needs it. A router-id change is entity-disruptive on that UP, as
   OSPF's.
5. **The driver clears a process whose router id changed:** after a
   reload in which an `ospf_instance` or `ospf6_instance` entity's
   router id changed, the FRR driver runs `clear ip ospf [vrf X]
   process` or `clear ipv6 ospf6 [vrf X] process` for that instance
   and nothing otherwise. The clear drops the process's adjacencies,
   which is what the entity-disruptive class promised the operator.
   Proven by a driver test and by a tests/25 case committing a new
   router id on a member and reading it on the P.
6. **The on-demand show gains KIND_OSPFV3_NEIGHBORS** (`show ipv6
   ospf6 [vrf X] neighbor json`), so the operator sees the IPv6
   adjacencies as the IPv4 ones (ADR 0044 point 5).
7. **The labs' P and PE run OSPFv3 with the trailer** (hmac-sha-256,
   key id 1) as they run OSPFv2 with message-digest, point-to-point
   with hello 1 and dead 4 on the links and passive loopbacks;
   ospf6d joins `tests/lib/frr-core-daemons`. The IPv6 loopback
   statics of tests/25 and tests/31 go; tests/31's per-UP default
   routes stay, since a member's default is operator policy
   redistributed into BGP for the leak (ADR 0058 point 3), not the
   IGP's.

## Consequences

- A member's IPv6 loopback and links ride the IGP on every member at
  once, so a VPN-IPv6 next hop resolves over the LSP with no static
  per PE, P or member; the lab suites lose six static routes and the
  P and PE their static comments.
- The found defect is closed for both IGPs: a router-id change the
  operator acknowledged as entity-disruptive now takes effect on the
  UP.
- One more protocol identifier, one more container of the same shape,
  one more entity kind in the reconciler's ownership and the gate, one
  more show kind: the cost of the second daemon, nothing shared is
  reshaped.
- Deferred by name: the instance id leaf, the keychain form, IPsec, a
  VRF's OSPFv3 on a lab, OSPFv3 graceful restart, `ipv6 ospf6
  advertise-prefix-list`, the area range and NSSA leaves (neither
  IGP has them).

## Alternatives considered

- **Address families under the OSPF container (rfc5838):** rejected,
  point 2.
- **A keychain reference instead of the manual key:** rejected; no
  key chain tree exists and the labs and v0 ran one key per interface.
- **An instance-id leaf now:** rejected, rule 1; a leaf nobody sets.
- **Default instance only until a VRF suite:** rejected; a refusal to
  lift later for a shape the stack runs today.
- **Fixing the router-id clear for OSPFv3 alone:** rejected; one code
  path, and OSPFv2 is the one in production use.
- **Replacing tests/31's default statics with the PE's
  default-information originate:** rejected; the IGP would carry
  policy and ADR 0058's leak shape would change, outside this issue.
- **Unauthenticated OSPFv3 in the labs:** rejected; the authenticated
  adjacency would be proven nowhere.
