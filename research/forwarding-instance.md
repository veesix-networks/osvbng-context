# Research note: a live session forwarded in another instance, its address kept (walled garden by steering)

Written before implementation, per ADR 0024.

- Issue: osvbng #1106
- Phase 1 step or work package: none; the first variant (service VRF)
  of the SteeringPolicy direction in design/up-contract.md
- Feeds ADRs: 0153

## Question

An operator wants a subscriber with an unpaid bill to reach only DNS
and a payment portal, and to have full access back the moment the
bill is paid, with no new address and no wait for a DHCP timer. Today
the only way is a second pool in a walled VRF and a Disconnect: the
address changes twice, and an IPoE subscriber is offline from the
Disconnect until its client next speaks DHCP, usually at T1 (osvbng
#1106, the reporter's account; the practice Brandon has seen in
production is the same with the ONT's port bounced to force the
client). Nothing in osvbng can change where a live session is
forwarded: a session's instance is its pool's (ADR 0124 point 2) and a
CoA that names an instance identifies the session by it (ADR 0124
point 3).

The decisions were taken with Brandon in a grilling session on
2027-01-02 and are ADR 0153. This note holds what was read to take
them, the requirement ledger, and what the design has to solve that
the decisions do not settle, one item above all: where a session's
routes live while its source is still checked in its circuit's table.

## Sources read

- rfc5176 (`research/specs/rfc/rfc5176.txt`): 2.2 (lines 255 to 270:
  a CoA-Request "contain[s] information for dynamically changing
  session authorizations. Typically, this is used to change data
  filters"; Filter-ID names a data filter list for the sessions the
  identification attributes map to), 3.5 (lines 861 to 1020: the
  Error-Cause values; 407 Invalid Attribute Value "is a fatal error
  sent if a CoA-Request or Disconnect-Request contains an attribute
  with an unsupported value"; 501 Administratively Prohibited is for
  a NAS "configured to prohibit honoring" the request for the session;
  506 Resources Unavailable is for "lack of available NAS resources").
  Nothing in rfc5176 names a routing instance; what a CoA may change
  is the NAS's to define.
- TR-459 4.2.4.1 (`research/specs/tr-459.md`, line 1966 on): the
  Traffic Steering Function steers a subscriber's session to a
  DBNG-UP, and its requirements on the DBNG are "FFS". It says nothing
  of which routing instance a session on a UP is forwarded in. It is
  the frame design/up-contract.md names for SteeringPolicy and it
  imposes no requirement here.
- design/up-contract.md, "SteeringPolicy entity" (fixed with Brandon
  2026-08-08): off-box steering has three capability-gated variants,
  service VRF, SR policy and next-hop redirect, selected by RADIUS, Mi
  or a policy plugin at establishment or by CoA, and never written to
  the UP by an external controller.
- ADR 0124 and ADR 0151: the instance RADIUS names is a check on the
  session's pool, and the instance a static address with no pool is
  routed in.
- ADR 0038 and docs/resilience/groups.md: a group's pools and its
  `advertised-prefixes` are advertised by its active member; with
  `subscriber-routes` the active member hands each session's /32,
  /128, delegated and SLAAC prefixes and framed routes to its routing
  stack, advertised by the `SUBSCRIBER` redistribution source.
  `advertised-prefixes/prefix` is keyed by network instance and
  prefix and its prefix is `vt:ipv4-prefix`: IPv4 only.
- osvbng at 19593214f:
  - `api/proto/osvbng/up/v1/session.proto`: `SubscriberAddressing.vrf_id`
    is the one instance a session entity carries; `ServiceBundle` has
    `ingress_acl_ids` and `egress_acl_ids` (fields 5 and 6) and
    `policy.proto` an `Acl` message, none of which the CP sets or a
    driver reads.
  - `internal/cp/ipoe/relay.go` lines 212 and 607, `relay6.go` line
    233: a relayed or proxied DHCP message is routed to its server in
    `d.NetworkInstance`, which `delivery.go` line 217 takes from the
    circuit's unnumbered interface. It is the circuit's instance, never
    read from the session.
  - `internal/cp/pipeline/dynauth.go` line 114: a CoA's
    Veesix-Network-Instance is compared with the session's instance to
    find the session.
  - docs/config/aaa.md: the attributes an Accept and a CoA carry;
    Veesix-Nat-Pool (4) overrides the service profile's pool, the
    shape a per-session override already has. Vendor attributes 1 to
    12 are taken.
- osvbng-vpp at 0368cd2:
  - `plugins/bng_ipoe/bng_ipoe.h` lines 129 and 130: a session holds
    `fib_index` and `fib_index6`, "the IPv4 table: upstream lookups and
    the host route".
  - `plugins/bng_ipoe/bng_ipoe.c`, `bng_ipoe_session_add` (line 699
    on, and its comment from line 688): an add whose circuit and
    addresses name an existing session "is that session's new shape
    ... the old keys and routes leave and the new ones arrive inside
    this one handler, under the barrier, on the same index with its
    counters". The session is found by (interface, address), lines 747
    to 758; the table is not part of its key. Its host route is a
    special DPO entry in `sess->fib_index` (lines 209 to 216), the
    /128 and delegated prefix in `fib_index6` (242 to 249), a framed
    route in the table of its family (283 to 329).
  - `plugins/bng_ipoe/bng_ipoe_input.c`: an IPv4 packet whose
    (interface, source) is a session's address is found in a bihash
    and forwarded with `sw_if_index[VLIB_TX] = sess0->fib_index` (line
    554). Any other source, a framed route's, "resolves in the
    circuit's table to this plugin's DPO with the session index ... as
    the IPv6 filter resolves every source" (lines 433 to 442): the
    lookup is in `fib_index_by_sw_if_index` of the receiving
    interface. A DHCPv4 client message of a session is handed to the
    punt "whatever its destination" (header comment, lines 35 to 38).
  - `plugins/bng_pppoe/bng_pppoe_input.c` lines 516 and 564 (IPv4),
    643 and 687 (IPv6), and `plugins/bng_l2tp/bng_l2tp_input.c` lines
    618, 658, 744 and 788: a session is found by its PPPoE or L2TP
    session id; a source that is not its address is checked with
    `framed_source4`/`framed_source6` in `decap_fib_index`, the same
    index then written to `sw_if_index[VLIB_TX]`.
  - `plugins/cgnat/cgnat_in2out.c` line 291 and its header: the node
    keys on the table the session's input node selected,
    `sw_if_index[VLIB_TX]`.
  - `plugins/bng_pppoe/bng_pppoe_input.c`, header, lines 14 to 55: a
    session is looked up by (source MAC, SESSION_ID); "every frame of
    a session handed off to an L2TP tunnel then goes to
    bng-l2tp-bridge-encap, whatever its protocol"; for any other
    session its own IPv4 address is compared directly and only "on a
    mismatch" is the source resolved in the session's table; LCP
    echoes are answered in the node and everything else of PPP
    control is punted; an IPv6 UDP datagram to port 547 is punted
    "whatever the session's state", the in-band DHCPv6.
- osvbng at 19593214f, for the two cases added on 2027-01-02:
  docs/config/aaa.md, "Tunnel attributes": "With a usable tunnel set,
  the address attributes above are ignored."
  `internal/cp/pipeline/dynauth.go`, `Change` (line 322 on): every
  check runs before anything is written, and a session whose frontend
  takes no change is refused with `ErrUnchangeable`. What a CoA does
  today with a handed-off session was not followed further and is the
  design's to read.
- Vendor documentation, read as search summaries of the vendors' own
  pages on 2027-01-02 and not yet page by page (see "Oracles and real
  equipment").

## Requirement ledger

None of these is a MUST of a standard: no standard describes this
feature. Each is a requirement Brandon set in the grilling session of
2027-01-02 (ADR 0153) or one a source above forces on it.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| FWDI-1 | A session has an address instance (its pool's: lease, DHCP relay and proxy, gateway, IPAM) and a forwarding instance, equal unless set apart; changing the forwarding instance changes no address, no lease and no PPP session | ADR 0153 point 1 | open | - |
| FWDI-2 | Every upstream lookup of the session and every route to it (IPv4 address, IPv6 address, delegated prefix, SLAAC prefix, framed routes) is in the forwarding instance | ADR 0153 point 1 | open | - |
| FWDI-3 | A packet arriving in the address instance for a session forwarded elsewhere is dropped and counted, never delivered | ADR 0153 point 2 | open | - |
| FWDI-4 | The session's DHCPv4 and DHCPv6 keep renewing as before while it is forwarded elsewhere, in server, relay and proxy mode, so its address is never free for another subscriber | ADR 0153 point 1; ipoe relay.go 212, relay6.go 233; bng_ipoe_input.c header 35 to 38 | open | - |
| FWDI-5 | The session's gateway answers ARP, ND and ICMP echo while the session is forwarded elsewhere | ADR 0153 point 6 | open | - |
| FWDI-6 | The service profile leaf `forwarding-network-instance` names the forwarding instance; a CoA that selects a profile moves a live session, and an Accept that selects it admits the session already moved | ADR 0153 point 3 | open | - |
| FWDI-7 | Veesix-Forwarding-Instance (13) in an Accept or a CoA sets the session's forwarding instance over its profile's; the name of the session's address instance puts it back | ADR 0153 point 3 | open | - |
| FWDI-8 | A forwarding instance the configuration does not hold is refused: a CoA is NAKed with Error-Cause 407, a login is rejected, both counted and logged | ADR 0153 point 5; rfc5176 3.5 | open | - |
| FWDI-9 | A forwarding instance that a member UP of the session's resilience group does not hold is refused the same way | ADR 0153 point 5 | open | - |
| FWDI-10 | A session with a forwarding instance is never placed on, or projected to, a UP that does not advertise the capability; a CoA for a session on such a UP is NAKed | ADR 0153 point 5; up-contract.md SteeringPolicy "capability-gated" | open | - |
| FWDI-11 | A session whose address another session already holds in the forwarding instance is refused, naming the holder; nothing is sent to a UP first | ADR 0153 point 5 | open | - |
| FWDI-12 | No refusal leaves the session forwarded in its address instance when the provider asked for another at login | ADR 0153 point 5 | open | - |
| FWDI-13 | The forwarding instance is on the session's journalled record: it survives a CP restart and failover and is projected to every backup member | ADR 0153 point 7; rule 10 | open | - |
| FWDI-14 | A switchover of the session's group in either direction while it is forwarded elsewhere keeps it forwarded there, with no packet forwarded in the address instance | ADR 0153 point 7; rule 10 | open | - |
| FWDI-15 | Under `subscriber-routes` the session's routes are handed to the routing stack in the forwarding instance and withdrawn from the address instance | ADR 0153 point 4; ADR 0038 | open | - |
| FWDI-16 | A group's `advertised-prefixes` takes an IPv6 prefix, so a group's IPv6 and delegated pools can be advertised in another instance by its active member | ADR 0153 point 4 | open | - |
| FWDI-17 | A session's on-box CGNAT mapping and its port block are kept, untouched and unused, while it is forwarded in an instance that is no pool's inside instance; no NAT log record is written for the move | ADR 0153 point 8 | open | - |
| FWDI-18 | A forwarding instance that is a CGNAT pool's inside instance is refused as not built | ADR 0153 point 8 | open | - |
| FWDI-19 | The move is one message to a UP, applied in one handler, and a re-assert of an unchanged session sends nothing (rule 12) | CLAUDE.md rule 12; bng_ipoe.c 688 to 697 | open | - |
| FWDI-20 | A source that is a framed route's or inside the delegated prefix is still accepted as the session's while it is forwarded elsewhere, for IPoE, PPPoE and an L2TP LNS | ADR 0038 point 4; bng_ipoe_input.c 433 to 442; bng_pppoe_input.c 516, 643; bng_l2tp_input.c 618, 744 | open | - |
| FWDI-21 | IPoE, PPPoE and L2TP LNS sessions, IPv4 and IPv6, all move; none is refused by protocol | ADR 0153 point 9; rule 9 | open | - |
| FWDI-22 | Accounting is unbroken by the move: no Stop and no Start, the session's counters continue | ADR 0153 point 1 | open | - |
| FWDI-23 | A PPP session is not renegotiated by the move: no LCP, IPCP or IPv6CP exchange is started, and its in-band DHCPv6 and router advertisements go on | ADR 0153 point 9; bng_pppoe_input.c header 29 to 55 | open | - |
| FWDI-24 | An echo request to the address IPCP gave as ours is answered while the session is forwarded elsewhere | ADR 0153 point 6 | open | - |
| FWDI-25 | A CoA that asks for a forwarding instance, by the attribute or by a profile whose leaf names one, for a session handed off to an L2TP tunnel is NAKed and changes nothing of the session | ADR 0153 point 11; rfc5176 3.5 | open | - |
| FWDI-26 | An Accept that carries a usable tunnel and a forwarding instance hands the session off with no forwarding instance, counted and logged | ADR 0153 point 11; docs/config/aaa.md "Tunnel attributes" | open | - |
| FWDI-27 | A session whose IPv4 address, IPv6 address, delegated prefix and framed routes all came from RADIUS is moved and put back as one with pool addresses, at login and by CoA, with Veesix-Network-Instance and Veesix-Forwarding-Instance in one Accept | ADR 0153 point 12; ADR 0151 | open | - |

## Options the spec leaves open, and the choice

No standard constrains this, so every choice is ours and each is in
ADR 0153. In short:

- **What moves.** The whole of the session's forwarding, both
  directions, not its upstream lookups alone. The return from a
  portal is looked up in the walled instance (it arrives there,
  perhaps under an L3VPN service label for that VRF), so the route to
  the subscriber must be there; and a subscriber that has not paid
  should not be reachable from the internet either.
- **What does not move.** The address, the pool, the lease, and where
  DHCP is relayed. Brandon's concern was that a subscriber who cannot
  renew loses its lease at an external server and a second subscriber
  is then given the same address. The code answers it: DHCPv4 of a
  session is punted before any lookup, and the relay and the proxy
  send in the circuit's instance. FWDI-4 holds the design to it.
- **The trigger.** A service profile leaf, and a vendor attribute
  over it. The attribute is put back by naming the address instance,
  the default instance by the name it has in the configuration.
- **The return path.** Nothing new: the group's aggregates in the
  walled instance where each group has its own pools, and the
  session's own routes under `subscriber-routes` where a pool is
  shared by groups active on different UPs, which is the case that
  leaf already exists for. The per-session routes in the walled
  instance are then the walled subscribers', never the whole base.
- **Filtering and the HTTP redirect** are an external box's, behind
  the walled instance's default route. Per-session ACLs are their own
  issue.

## What the design must solve

These are not decisions for Brandon; they are the engineering the
design document owes, found while reading for this note.

1. **IPoE's source check and the routes' table are the same thing
   today.** The reporter's comment says IPoE is unaffected because its
   source check uses the circuit's table. That holds only if the
   session's routes stay in the circuit's table. They do not: FWDI-2
   moves them. An IPv4 packet from the session's own address is found
   in a bihash keyed by interface and address and is unaffected. Every
   IPv6 packet, and an IPv4 packet from a framed route, is recognised
   by a FIB lookup of its source in the receiving interface's table
   that must land on this plugin's DPO for a session on that circuit.
   Move the /128, the delegated prefix and the framed routes to the
   walled table and that lookup finds nothing: all of the session's
   IPv6 and all its framed IPv4 upstream is dropped as not a
   session's. Candidates, to be measured in Clocks a packet before one
   is chosen (rule 4):
   - The session's prefixes stay in the address instance's table as
     entries that identify the session to the source check and drop
     what is forwarded to them, counted. That is FWDI-3 and FWDI-20
     from one entry, with no per-packet branch added upstream; the
     forwarding copies live in the walled table.
   - A source table of the plugin's own, apart from any forwarding
     table. A larger change and a second structure to keep in step.
   PPPoE and L2TP have the same question in a smaller form: they find
   the session by its id and check only a non-address source in
   `decap_fib_index`, which they also forward with. They need the two
   roles apart whichever candidate IPoE takes.
2. **The gateway (FWDI-5, FWDI-24).** Not measured, for IPoE or for
   the address a PPP session has as ours from IPCP. Whether a router
   solicitation over PPP and its advertisement are touched by the
   table change is not verified either (FWDI-23). ARP and ND are answered
   before the lookup; an echo request to the gateway address is
   looked up in the forwarding table, where that address is not
   local. The design measures it first and then chooses between a
   local entry for the group's gateway addresses in the forwarding
   table and the input node handing such a packet to the address
   instance.
3. **The move in the driver.** `bng_ipoe_session_add` already moves a
   session's routes between tables in one handler under the barrier.
   No test has ever sent it a different table for the same session;
   the PPPoE and L2TP handlers are to be read for the same property.
   The unit tests of each plugin gain the case before the CP sends it.
4. **Uniqueness in the forwarding instance (FWDI-11).** IPAM knows an
   address by its pool's instance. The CP needs to answer "is this
   address, prefix or framed route held in instance W" across pools,
   before it sends the move, and to hold the answer through a CP
   restart. The plugin's own refusal of a route another session holds
   is the second line, not the first.
5. **The routing stack.** Under `subscriber-routes` the session's
   routes move instance in FRR on the active member (FWDI-15); the
   design says in which order a withdrawal and an announcement are
   made so that neither instance ever holds both.
6. **The contract.** One new field on the session entity beside
   `vrf_id`, or `vrf_id` split in two; a capability; and the shape
   must admit the other two SteeringPolicy variants (SR policy,
   next-hop redirect) without being redone, since they are the same
   entity's other arms.

## v0 behavior and audited defects

v0 had no walled garden, no redirect and no way to move a live
session between VRFs. Nothing is ported and no defect is inherited.

## Oracles and real equipment

What other equipment does was asked of the reporter from personal
knowledge (Brandon, on the issue). What follows is what the vendors'
own published pages say, as found by search on 2027-01-02; the pages
are to be read in full and put under `research/specs/vendors/` before
the design cites any of them for behaviour.

- **Juniper MX subscriber management.** The walled garden is a
  firewall service filter: traffic to the servers inside it is
  skipped, other HTTP goes to the redirect service, and the service
  can be attached at login or by a CoA. The redirect example steers
  matching HTTP with a filter term whose action is a routing instance.
  Filtering and redirect, then, not a move of the subscriber between
  instances.
  (juniper.net, "Subscriber management HTTP redirect overview";
  "Configuring Routing Engine-Based, Static HTTP Redirect Services";
  "Example: HTTP redirect service, next-hop method".)
- **Nokia SR OS ESM.** An ingress filter action `http-redirect`,
  with forward rules for what is allowed and everything else dropped;
  a CoA removes the redirect by naming a profile without it.
  Filtering and redirect again.
  (infocenter.nokia.com, Triple Play Service Delivery Architecture
  Guide, "HTTP-redirect (captive portal)" and "Portal
  authentication".)
- **Cisco ISG.** The one documented move between VRFs: "VRF
  transfer", on activation of a new primary service. Cisco's own text
  says the subscriber must then get an address routable in the new
  domain, recommends short initial DHCP leases to shorten the wait,
  and for PPP requires IPCP renegotiation. That is the address change
  and the timer this feature exists to avoid.
  (cisco.com, "Configuring ISG Access for IP Subscriber Sessions";
  "Redirecting Subscriber Traffic Using ISG Layer 4 Redirect".)
- **H3C BRAS.** User groups matched by ACLs in a global traffic
  policy, with a web-redirect. Filtering and redirect.
  (h3c.com, BRAS Services Configuration Guide.)

So the field does one of two things: it filters and redirects on the
box with the subscriber left where it is, or it moves the subscriber
to another VRF and makes it take a new address. No vendor page found
documents a move between instances with the address kept. That is
consistent with what Brandon has seen operators do (clear the
session, change the VRF in RADIUS, bounce the ONT's port), and it
means there is no reference implementation to test against: the lab
is the oracle.

Test oracles: bngblaster for IPoE and PPPoE subscribers and their
traffic, xl2tpd or bngblaster's LAC for the LNS, a RADIUS client for
the CoA, and a Linux host in the walled instance as the portal. None
needs a feature it lacks.

## No-lock-in and resilience answers

1. **A second access protocol.** The forwarding instance is the
   core's: it is on the session's record and on the generic part of
   the session entity, set from the profile or the Accept by the
   core. A frontend neither reads nor writes it. Each dataplane
   plugin applies it, which is the driver's side and is gated by one
   capability.
2. **A second transport.** The instance is a property of the
   session, not of how its frames arrive: VLAN, VXLAN or a pseudowire
   circuit carry a moved session alike. Where the walled instance's
   routes come from (an L3VPN, a plain VRF) is the routing stack's.
3. **A non-VPP UP.** The contract says "forward this session in
   instance W, keep its address in X" by name. A UP that cannot says
   so by not advertising the capability and is never given such a
   session (FWDI-10).
4. **Policy.** Which subscribers are walled, into which instance, and
   what they may reach there are the operator's: a profile, a RADIUS
   attribute, an external box. osvbng hardcodes none of it. The one
   fixed behaviour is to fail closed (FWDI-12).
5. **Resilience.** The forwarding instance is part of the session
   entity, so it is projected to every member of the session's group
   as the session is, and a backup member holds the session already
   moved (FWDI-13). On a switchover the new active member forwards in
   the forwarding instance from its first packet, advertises the
   group's prefixes in both instances as configured, and under
   `subscriber-routes` hands the session's routes to its routing
   stack in the forwarding instance (FWDI-14, FWDI-15). A CP failover
   restores it from the journal. No protocol has its own path for any
   of this.

What stays open for a later change and is deliberately not closed
off: a walled instance that translates to another public pool, and a
walled garden on the box that still uses the subscriber's existing
CGNAT allocation (FWDI-18 refuses the first as not built; it is not a
rule of the model).

## Exit

One lab suite, a case a protocol (IPoE, PPPoE, L2TP LNS), each on a
two-UP resilience group with a dual-stack session that has a
delegated prefix and a framed route:

- a CoA moves the live session into the walled instance: its
  addresses and the session stay, its DHCP renews, every upstream
  source (address, delegated prefix, framed route) arrives at a host
  in the walled instance and the replies return; the gateway answers;
  a packet sent to the subscriber in its address instance is dropped
  and counted;
- a switchover in each direction while walled, with traffic running;
- a second CoA puts it back, and full access returns with no DHCP
  exchange;
- a login whose Accept names the walled profile comes up walled;
- the refusals of FWDI-8 to FWDI-11, each a NAK or a rejected login
  with its counter;
- the same move with every address of the session returned by
  RADIUS, a static IPv4 address with no pool among them (FWDI-27);
- a PPPoE session handed off to an LNS: the CoA is NAKed and the
  session is untouched, and a login whose Accept names both a tunnel
  and a forwarding instance is handed off (FWDI-25, FWDI-26).

Unit tests for each ledger row in the package that owns it, and each
plugin's own test of an upsert that changes the table.
