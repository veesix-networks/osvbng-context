# ADR 0153 - A live session is forwarded in another instance with its address kept

- Status: Accepted (Brandon, 2027-01-02, in a grilling session on
  osvbng #1106; the leaf's name in point 3, the PPP address in point
  6 and points 11 and 12 added the same day, on his asking whether it
  holds for PPPoE, a LAC and addresses RADIUS returns)
- Date: 2027-01-02
- Deciders: Brandon
- Amends: ADR 0124 (point 2: a session's instance is its pool's)

## Context

An operator walls a subscriber who has not paid: DNS and a payment
portal and nothing else, and full access the moment the bill is paid.
osvbng cannot do it without changing the subscriber's address twice
(osvbng #1106). A session's instance is its pool's (ADR 0124 point
2), so the only walled garden is a second pool in a walled VRF and a
Disconnect, and an IPoE subscriber is then offline until its client
next speaks DHCP. Operators work round the same gap on other
equipment by clearing the session, changing the VRF in RADIUS and
bouncing the ONT's port.

What other vendors document is one of two things
(research/forwarding-instance.md, "Oracles and real equipment"):
filters and an HTTP redirect on the box, with the subscriber left in
its instance, or a move to another VRF after which the subscriber
must take a new address. None documents a move with the address kept.

Three facts of our own code decide what is possible. A session entity
carries one instance, and each session plugin forwards the session's
upstream in that table and holds its routes there. The IPoE plugin's
add of a session that exists is already its new shape, applied in one
handler under the barrier, and the table is no part of a session's
key. And DHCP does not follow the session's table: a session's DHCPv4
is punted before any lookup, and a relayed or proxied message is sent
to its server in the circuit's instance.

The packet walk that settles the direction is Brandon's. A walled
subscriber's traffic leaves by the walled VRF's default route to a
firewall or portal box, which may translate it to reach the payment
page. The reply comes back to that box and then to the BNG in the
walled VRF, perhaps under an L3VPN label for it, and is looked up
there. The route to the subscriber must be in the walled VRF. An
override of the upstream lookups alone, which the issue proposed,
leaves the return to a leak the operator must build.

## Decision

**A session has two instances: the one its address belongs to and the
one it is forwarded in. They are the same unless a service profile or
RADIUS sets the second, at login or on a live session, and setting it
changes no address, no lease and no PPP session.**

1. **The address instance and the forwarding instance.** The address
   instance is the pool's, as ADR 0124 and ADR 0151 have it: the
   lease, IPAM, the gateway, and where DHCP is relayed or proxied all
   stay in it, so the lease is renewed as before and the address is
   never free for someone else. The forwarding instance holds every
   upstream lookup of the session and every route to it: its IPv4
   address, its IPv6 address, its delegated and SLAAC prefixes and
   its framed routes. Accounting is unbroken: no Stop, no Start.
2. **The address instance no longer reaches it.** A packet arriving
   there for a session forwarded elsewhere is dropped and counted. A
   subscriber that is walled is not reachable from the internet.
3. **Two ways to set it.** A leaf on the service profile,
   `forwarding-network-instance`, names the forwarding instance, so a CoA that selects a profile moves a live
   session and an Accept that selects it admits one already moved.
   Veesix-Forwarding-Instance (13), in an Accept or a CoA, sets it for
   one session over the profile's, as Veesix-Nat-Pool is over the
   profile's pool. The attribute puts a session back by naming its
   address instance, the default instance by its name in the
   configuration. Veesix-Network-Instance keeps its two meanings: a
   check at login, the session's identifier in a CoA.
4. **The return path is today's two mechanisms, in the forwarding
   instance.** Where each group has its own pools, the operator lists
   the pools' prefixes under the group's `advertised-prefixes` for the
   walled instance, which the group's active member advertises; that
   list takes IPv6 prefixes from this change on. Where a pool is
   shared by groups active on different user planes an aggregate
   cannot say which holds a subscriber, in the walled instance as in
   the home one, and the answer is the same: `subscriber-routes`,
   under which a session's routes are handed to the routing stack in
   its forwarding instance and redistributed there by `SUBSCRIBER`.
   Nothing is leaked into the address instance, and nothing is
   advertised that an operator did not configure.
5. **It fails closed.** A CoA is NAKed with an Error-Cause and a
   login is rejected, each counted and logged, when: the instance
   named is not in the configuration; a member of the session's
   resilience group does not hold it; a member does not advertise the
   capability, so that no session is ever placed where the field
   would be ignored; or the address, a prefix or a framed route of
   the session is already another session's in that instance, which
   the control plane checks before it sends anything. A login that
   asked for a forwarding instance never comes up in its address
   instance in its place. Two address instances with overlapping
   prefixes need a walled instance each.
6. **The gateway answers while walled.** ARP, ND and an echo request
   to the session's gateway address work as they did, and for a PPP
   session an echo request to the address IPCP gave as ours. Some
   CPEs use the ping as a link check.
7. **It is the session's, so resilience has it.** The forwarding
   instance is on the session's journalled record and on the session
   entity projected to every member of its group. A backup member
   holds the session already moved, a switchover in either direction
   keeps it moved, and a control plane failover restores it.
8. **On-box CGNAT is left alone, and nothing is closed off.** A
   session with a mapping keeps it and its port block, unused, while
   it is forwarded in an instance that is no pool's inside instance:
   the portal sees the subscriber's own address, no NAT log record is
   written for the move, and the subscriber returns to the same
   outside address and ports. A forwarding instance that is a pool's
   inside instance is refused as not built. That refusal is not a
   rule of the model. Two things are kept possible: a walled instance
   that translates to another public pool, and a walled garden on the
   box that still uses the subscriber's existing allocation.
9. **Every access protocol and both families, in one change.** IPoE,
   PPPoE and an L2TP LNS, IPv4 and IPv6. It does not merge for one
   protocol ahead of the others. A PPP session is not renegotiated:
   LCP, IPCP and IPv6CP are untouched by the move, and its in-band
   DHCPv6 goes on as before.
10. **Steering only.** What a walled subscriber may reach, and the
    HTTP redirect, are an external box's behind the walled instance's
    default route. Per-session ACLs, which the contract has fields
    for and nothing sets or reads, are their own issue; a walled
    garden with no external box is one of its uses.

11. **A session handed off to an L2TP tunnel has no forwarding
    instance.** A LAC routes nothing of that subscriber's: every
    frame goes into the tunnel and its addresses are the LNS's. It is
    walled at the LNS, by this same decision where the LNS is osvbng.
    On the LAC a CoA that asks for a forwarding instance, by the
    attribute or by a profile whose leaf names one, is NAKed and
    changes nothing, since an ACK would leave a subscriber with full
    access that billing believes is walled. At login an Accept that
    carries both a usable tunnel and a forwarding instance hands the
    session off as it would any other, counted and logged, as the
    address attributes of such an Accept are already ignored: the
    LNS is where that subscriber's access is decided.
12. **Where an address came from does not matter.** A session whose
    IPv4 address, IPv6 address, delegated prefix or framed routes
    RADIUS returned is moved as one whose addresses a pool gave. Its
    address instance is what ADR 0124 and ADR 0151 make it: a pool's
    where one applies, the instance Veesix-Network-Instance names for
    a static IPv4 address with its mask and no pool, and for IPv6
    outside every pool the instance of one of the session's pools,
    refused where none names one. An Accept may carry
    Veesix-Network-Instance and Veesix-Forwarding-Instance together;
    the first is the check it was, the second where the session is
    forwarded. An address outside every pool has no pool prefix for a
    group to advertise, so its return path in the walled instance is
    `subscriber-routes`, or an aggregate the operator lists under
    `advertised-prefixes`, as in its home instance today.

This is the service VRF variant of the SteeringPolicy direction in
design/up-contract.md, and the first of its three to be built. The
contract's shape must leave room for the other two.

## Consequences

- An operator walls and releases a subscriber with one CoA each, with
  no new address and no DHCP exchange, on every access protocol.
- The operator builds the walled instance: its default route to the
  portal box, a BGP family if it advertises anything, the group's
  prefixes under `advertised-prefixes` or `SUBSCRIBER` redistribution,
  and the instance on every member of each group whose subscribers
  may be walled.
- ADR 0124 point 2 now speaks of the address instance. Its check
  stands unchanged; "a session's instance" in ADR 0124, ADR 0151 and
  the documentation means the address instance wherever it is about a
  pool, a lease or a CoA's identification.
- The session plugins hold two tables where they held one. The IPoE
  plugin recognises a session's IPv6 sources and its framed IPv4
  sources by a lookup in the circuit's table that lands on the
  session's own routes; those routes move, so the check and the
  routes must be taken apart before anything else works
  (research/forwarding-instance.md, "What the design must solve").
  This is hot-path work and is measured before it merges (rule 4).
- The control plane needs to know whether an address is held in an
  instance other than its pool's.
- A user plane gains a capability, and a session that needs it is
  refused where it is absent.
- Walled subscribers under `subscriber-routes` are per-session BGP
  state in the walled instance. That is bounded by how many are
  walled, not by the subscriber base.
- One idle CGNAT port block per walled subscriber that has one.
- An operator of a LAC walls a wholesale subscriber at the LNS, and
  a billing system that sends the CoA to the LAC is told no.
- Addresses kept in RADIUS stay the operator's to keep unique in a
  walled instance: the control plane refuses one already held there
  by a session that is up, and cannot see one that is not.
- There is no other implementation to compare against. The lab is
  the only oracle.

## Alternatives considered

- **Override the upstream lookups only, leave the routes** (the
  issue's proposal): one store and no FIB change on a CoA, but the
  return must then be leaked from the walled instance back to the
  home one by the operator, the subscriber stays reachable from the
  internet, and two user planes sharing a prefix need the leak to
  pick the right one.
- **Move the session's one instance, relay and IPAM with it:** the
  simplest model, and the relay would then look for the DHCP server
  in the walled VRF, the lease would lapse at an external server, and
  the address would be given to a second subscriber.
- **Next-hop redirect** (policy routing to a next hop in another
  VRF, as some vendors document): says nothing of the return path,
  and needs an adjacency per policy. It remains a SteeringPolicy
  variant for a later need.
- **Filters and an HTTP redirect on the box first:** what most
  vendors do. Per-session ACLs are a larger hot-path feature, and an
  HTTP redirect needs something that terminates TCP. ACLs follow as
  their own issue.
- **Always advertise a walled session's own routes:** no aggregate to
  configure in the walled instance, and a /32 and a /128 in BGP for
  every walled subscriber whether or not the topology needs them.
- **The control plane advertising a group's pools in every instance a
  profile names:** less to configure, but it cannot see an instance
  that only RADIUS names, and it advertises without being asked.
- **An empty attribute value to put a session back:** needs no
  knowledge of the home instance in the billing system. Brandon chose
  the instance's name, which reads as what it does.
- **One issue per protocol:** smaller steps, and a release could then
  ship the feature for IPoE alone.
