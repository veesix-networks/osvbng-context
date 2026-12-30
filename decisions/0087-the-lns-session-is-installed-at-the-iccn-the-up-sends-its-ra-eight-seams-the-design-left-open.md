# ADR 0087 - The LNS session is installed at the ICCN with no address, the UP sends its Router Advertisement, and six more seams the design left open: the punt's circuit from the session, the punt worker by session arrival, a ppp evidence arm, a session with no MAC, the CHAP name, the L2TP punt identity removed

- Status: Accepted (2026-12-05, Brandon: eight questions of the
  session for vbng #561, through the question tool, every
  recommendation taken)
- Date: 2026-12-05
- Deciders: Brandon
- Issue: vbng #561
- Research: research/l2tp.md; design/l2tp.md, "An LNS session, step
  by step"
- Amends: ADR 0071 point 2 (the L2tpSession is first applied by the
  component at the ICCN, and Commit applies it again with its
  addressing); ADR 0082 point 4 (the CHAP Name of an LNS link is the
  tunnel profile's `host-name`, there is no leaf of the tunnel
  group's own); ADR 0075 point 12 and ADR 0073 point 5 (L2TP is not
  an identity of `punt-protocol`, so there is nothing for a verifier
  to refuse). Reads, without changing their text: ADR 0069 point 8,
  ADR 0072 point 3, ADR 0073 points 2 and 6, ADR 0077 points 6 to 8,
  ADR 0080 point 1
- Ledger: L2TP-RAD-43, L2TP-TR-5, L2TP-TR-16, L2TP-175

## Context

design/l2tp.md describes an LNS session in seven steps and says the
session is "admitted, addressed and served like a PPPoE session". The
tree as vbng #560 left it cannot do that as written. Four readers
went through the l2tp package, the pipeline, the PPP engine, the
access component, the contract, the driver and the plugins before
any code for vbng #561 and found these facts:

- The UP carries PPP for an L2tpSession it holds and for no other:
  the punt resolves a session handle and `InjectEntity` is refused
  for a session the UP does not hold. The pipeline installs a
  session entity in Commit, which runs after LCP and authentication.
  As designed, no PPP frame of a new session could reach the CP. The
  driver also refuses an L2tpSession with no address, which the
  plugin accepts.
- A PPP punt from a session carries the tunnel's and the session's
  ids and no circuit. `HandlePunt`, Admit, Place, Commit and the
  subscriber key all start from the frame's `ac_id`.
- The punt workers choose a worker by octets 6 to 12 of the payload,
  a client MAC for every Ethernet-headed punt. A `PROTOCOL_PPP`
  payload starts at the protocol field, so those octets are packet
  body and one session's frames would be handled out of order.
- The negotiated state `ppp.Restore` needs after a CP restart exists
  in the journal only inside `PppoeEvidence`.
- An LNS session has no MAC (ADR 0071 point 2). RADIUS
  Calling-Station-Id is the client MAC and always sent, the username
  format has a `mac-address` variable, and IPv6CP derives the
  interface identifier it suggests to the peer from the MAC.
- For PPPoE the UP sends a link's Router Advertisement: bng_srg holds
  the RA state per circuit interface and PPPoE session id, gated by
  the group. A tunnel group's circuit has no interface, the driver
  refuses `ipv6_ra` on an L2tpSession, and the CP has no RA builder.
  A Router Solicitation inside a session is routed data and is not
  punted.
- ADR 0082 point 4 gives the CHAP Name of an LNS link as "the tunnel
  group's own leaf". The tree has no such leaf.
- The design names a `core-punt-l2tp` verifier. A core interface has
  no `punt-protocol` leaf, the L2TP identity can only be listed on a
  circuit, and a UP then refuses the circuit when it is applied.

## Decision

1. **The L2tpSession is installed at the ICCN with no address.** When
   the component accepts an ICCN it applies the L2tpSession to every
   member of the tunnel's group with both session ids, its `ac_id`,
   no addressing and the echo offload off, and only then is PPP
   possible. Commit applies the same entity again with the
   addressing, the services and the echo offload, one upsert that
   changes it in place (rule 12). This is the order the LAC already
   has for its PppoeSession (L2TP-TR-24). The driver's refusal of an
   L2tpSession with no address is lifted. A session that ends before
   Commit is deleted by the component with its call; a call the CP
   holds no session context for after a restart is ended with a CDN
   and its entity deleted, as ADR 0070 point 5 withdraws anything
   still in flight.
2. **The driver gives a session's punt its circuit.** The driver
   keeps `L2tpSession.ac_id`, an operator's name that means the same
   on every member (rule 5), and writes it into the circuit of every
   punt that session raises. The pipeline core does not change: an
   LNS session has "an `ac_id`, a subscriber profile, a key and a
   group by the existing path" (ADR 0071 point 2). The subscriber
   key is the circuit and, as the frontend's client identity, the
   tunnel's and the session's ids.
3. **The punt workers hash the session arrival.** A frame whose
   arrival names a session is queued by its tunnel id and session
   id; every other frame is queued by the payload octets as before.
   The rule is the core's and names no protocol.
4. **A `ppp` evidence arm.** The session context's evidence oneof
   gains `PppEvidence` with the link's negotiated state. An LNS
   session carries it with its `L2tpEvidence` beside the oneof, role
   LNS, which gains `send_sequence`. `PppoeEvidence` keeps its
   fields, so no stored record changes shape.
5. **A session with no MAC.** Calling-Station-Id is not sent for a
   session that has none; the ICRQ's Calling Number makes no RADIUS
   attribute (design/l2tp.md reading 24 stands). The `mac-address`
   format variable expands to nothing. The interface identifier
   suggested to a peer is the Accept's Framed-Interface-Id, or a
   random one with the u bit zero (rfc5072 4.1, item 3).
6. **The UP sends an LNS session's Router Advertisement, and it is
   built with this issue.** `L2tpSession.ipv6_ra` is honoured as
   `PppoeSession.ipv6_ra` is: the RA state machine the plugins
   already have gains an L2TP session as a link, gated by the
   session's group, so a backup member sends none. It is a osvbng-vpp
   change with its own perf row.
7. **The CHAP Name of an LNS link is the tunnel profile's
   `host-name`**, the name the LNS gives the LAC in its SCCRP. No
   leaf is added.
8. **L2TP leaves `punt-protocol`.** The identity is removed from
   osvbng-access, so the schema refuses it at commit, and no verifier
   is written. The contract's `PUNT_PROTOCOL_L2TP` value stays, and a
   UP still refuses a circuit that lists it. L2TP-TR-5 and
   L2TP-TR-16 are proven by the schema's refusal.

Four more, asked the same day after the first layer of the build
reported what it could not place (every recommendation taken):

9. **An LNS link asks for ACFC.** Its own Configure-Request carries
   the Address-and-Control-Field-Compression option: rfc1661 6.6
   makes the option a statement of what its sender can receive, and
   the UP receives both forms. ADR 0072 point 3 stands for the rest:
   the peer's option is acknowledged, we never compress what we
   send, and PFC is neither requested nor accepted. A peer sends the
   short form only when asked, so without this no peer on the rig
   ever would.
10. **One address family per tunnel group.** The `l2tp-tunnel-group`
    verifier refuses a circuit whose peers are of both families:
    `L2tpTransport` carries one local address. An operator
    configures one tunnel group per family.
11. **Peer entries of one circuit do not overlap.** The verifier
    refuses two peer entries of a circuit whose prefixes overlap, as
    ADR 0075 point 12 refuses a prefix in two circuits, so a source
    address has one entry, one Host Name and one secret.
12. **`L2TP_LNS` implies the echo offload.** A UP advertises the
    `L2TP_LNS` technology only when its dataplane terminates
    sessions and offloads their LCP echo, and the CP's refusal of a
    tunnel group on a member reads that technology alone
    (design/l2tp.md reading 12). The Hello's `lcp_echo_offload`
    keeps its PPPoE meaning. `TRANSPORT_L2TP` follows the same
    rule, so a tunnel group's circuit is placed only on a member
    that can serve what arrives on it; a LAC's tunnel rides no
    circuit and asks for no transport.

Five more from the build, the first two after an independent review
of the responder's code:

13. **A stalled exchange is cleared after one cycle.** rfc2661's
    retransmission covers a message that is not acknowledged; a peer
    that acknowledges and then never sends the next message of the
    exchange (an SCCRP, an SCCCN, an ICRP, an ICCN) is covered by
    nothing. A tunnel or call still in its exchange is cleared when
    one full retransmission cycle at
    `max-retransmissions-not-established` passes, counted from the
    peer's acknowledgement, with no message of the exchange: a
    StopCCN with Result Code 1 for a tunnel, a CDN with Result Code
    4 for a call. For a tunnel or call we originated the candidate
    is treated as after an exhausted exchange (ADR 0076 point 6).
14. **Tunnels that are not established are capped per tunnel
    group.** Every acceptable or refused SCCRQ makes a tunnel that
    lives at least one retention, since a reply can only leave
    through an applied entity (ADR 0073 point 5). Per tunnel group
    circuit, the tunnels a peer opened that never established and
    are still held are counted, and at the tunnel profile's
    `tunnel-limit` a further SCCRQ is dropped and counted
    (`sccrq-not-established-limit`) with nothing sent and nothing
    allocated. A retransmitted SCCRQ is still matched to its tunnel.
    A tunnel kept only for a refusal does not count toward the
    per-peer limit of row S2.
15. **The RA's MTU on an L2TP link.** An unset `mtu` means the
    circuit's IPv6 MTU for a circuit or a PPPoE link. An L2TP
    session has no interface, so the driver sends the session's
    `ppp_mtu`, the peer's negotiated MRU.
16. **A Router Solicitation and DHCPv6 inside a session are osvbng
    #593.** The UP sends an LNS session's RA at session up, in a
    burst and on its interval; a solicitation is not answered, and
    in-band DHCPv6 is not served, because neither leaves bng_l2tp's
    decap. Until that issue an LNS session's IPv6 is SLAAC: its RA
    carries M and O clear, and a session with no SLAAC prefix source
    has its IPv6 half refused.
17. **A link that would authenticate before any frame opens on its
    first frame.** Admit needs a frame's context. A link whose
    opening would call the Authenticate stage at once (adopted
    authentication, or adopted LCP with authentication NONE) is
    opened by the session's first punted frame; a peer that sends
    none within `max-configure` restart intervals is ended with a
    CDN.

Three more after tests/46 ran on a lab:

18. **One tunnel group per local address.** bng_l2tp keys a tunnel
    group's circuit by its table and local address, so a second
    circuit there replaced the first on the user plane. The
    `l2tp-tunnel-group` verifier refuses two tunnel groups that
    resolve to one local address in one network instance. Several
    tunnel groups at one address, told apart by their peers, is osvbng
    #594.
19. **One rule for an empty tunnel in both roles.** A tunnel a LAC
    opened to us is closed with a StopCCN when its last call
    clears, at once or after the tunnel profile's `idle-timeout`,
    as a tunnel we opened is. Before its first call it is left to
    the LAC and to Hello.
20. **A stall has its own dead reason.** An LNS put in its dead
    time by point 13 is listed with the reason `EXCHANGE_STALLED`,
    so state tells a peer that hangs from one that is unreachable.
21. **A client's Terminate-Request ends an LNS session one Restart
    time later.** rfc1661 4.1 takes the automaton from Opened to
    Stopping on a Terminate-Request, with the Terminate-Ack and a
    zeroed restart count, and 4.3 says why: the pause lets the peer
    process what it was sent. The frontend ends the session, and the
    CDN leaves, at This-Layer-Finished, one `restart-timer` after
    the request, not at the request: on the lab a CDN sent with the
    acknowledgement reached the LAC in time to hang the client up
    before it had read the Terminate-Ack. The cause stays User
    Request.

## Consequences

- An LNS session exists on the UPs before it is authenticated. It
  holds no address there, forwards nothing and is bounded by the
  tunnel profile's session limit; its PPP control is charged to the
  punt's limits like any other.
- Two writers apply one entity, the component before Commit and the
  pipeline from Commit on. The component deletes it only while the
  pipeline holds no session for the call.
- A stored configuration that lists L2TP as a punt protocol no
  longer loads. No seed and no document sets it.
- The PPP fields are named twice in the journal's proto, once per
  arm.
- vbng #561 carries a osvbng-vpp PR for the RA and moves the plugin
  pin.
- A RADIUS server that keys on Calling-Station-Id sees none for an
  LNS session until an operator asks for an attribute made of the
  Calling Number.

## Alternatives considered

- **PPP punted by tunnel before the session is installed:** a second
  punt and inject path, a plugin change, and unknown session ids
  reaching the CP.
- **A pipeline seam that lets a frontend name a frame's circuit:** a
  core change and a second way to make a trigger, for what the
  driver already knows.
- **A Frontend method that gives the worker's key:** every frontend
  implements it for a rule the arrival already states.
- **One PPP message shared with PppoeEvidence, or the fields in
  L2tpEvidence:** the first changes every stored PPPoE record, the
  second leaves a LAC session's record with empty PPP fields.
- **Calling-Station-Id from the Calling Number:** what some LNSs do;
  not taken until an operator names the attribute.
- **The CP builds and injects the RA; the RA as a later issue:** the
  first has no shared state machine and needs a new punt class, the
  second ships an LNS whose IPv6 subscribers have no default route.
- **A `chap-name` leaf on the l2tp profile:** a leaf nobody asked
  for.
- **Keep the identity and refuse it in a verifier:** an identity
  that can never be set stays in the schema.

## Amendment (2026-12-05, vbng #593): the solicited RA and DHCPv6 inside a session

Point 16 said that neither a Router Solicitation nor in-band DHCPv6
leaves bng_l2tp's decap. That was half wrong: the decap has punted a
UDP datagram to port 547 as a PPP frame of the session since osvbng
#558, and the LNS frontend dropped it. Only the solicitation stays
in the dataplane. Brandon decided the following through the question
tool on 2026-12-05, every recommendation taken. Research:
research/l2tp.md, "IPv6 inside an LNS session", rows L2TP-V6-1 to
L2TP-V6-13.

22. **DHCPv6 is served through the PPP punt that exists, as on a
    PPPoE link.** No punt class and no contract change. The LNS
    frontend hands a datagram from the peer's link-local to the
    DHCPv6 engine with the session's key and sends the answer into
    the session. The client is its DUID and IAID inside the session's
    binding; no link-layer address is read or made up (rfc8415 11,
    rfc6939 6).
23. **M, O and a session with no SLAAC source follow PPPoE.** M is
    set when the session has an IA_NA source, O always. A session
    with no SLAAC prefix source is no longer refused its IPv6 half.
    This replaces the last sentence of point 16.
24. **The UP answers a solicitation by multicast into the session.**
    To all-nodes after a random 0 to MAX_RA_DELAY_TIME, the session's
    timer reset, no more than one per MIN_DELAY_BETWEEN_RAS, with
    every option (rfc4861 6.2.6, 6.2.3). bng_l2tp's decap gains one
    branch, inside the link-local and unspecified source paths only,
    so a packet with a global source pays nothing; it carries its
    measurement.
25. **Every limit on a solicited RA is one subscriber's.** The
    multicast floor is the session's RA state's, and the intake
    limit is one solicitation a second per session, counted on the
    worker. Nothing wider than a session (a tunnel, a group, a
    worker, an interface) shares a limit. v0 shared
    MIN_DELAY_BETWEEN_RAS across an S-VLAN's subscribers (osvbng
    #51); the RFC's per-interface wording assumes one link per
    interface and is read here as per link.
26. **The oracle is wide-dhcpv6-client beside pppd**, with the
    kernel's SLAAC untouched and a scripted solicitation.
27. **The switchover proof is tests/48's** (vbng #564): a solicited
    RA from the new active member and a Renew served from the same
    binding. vbng #593 proves the group gate and the binding in unit
    tests and on tests/46's one member.

Alternatives not taken: a DHCPv6 punt class with its own policer
bucket (a ring version and a contract change for a packet that
already arrives); a unicast answer to the solicitor (a second path
through bng_srg for a peer that cannot tell the difference, and a
limit of our own in place of the RFC's); one intake budget per
worker for every session (one subscriber spends the others');
dhcpcd (it takes Router Solicitation and SLAAC from the kernel, so
the existing case would prove dhcpcd); a second member in tests/46.

Three more points from the build of vbng #593, decided by Brandon
through the question tool on 2026-12-05:

28. **A solicitation from a global source is not answered.** rfc4861
    4.1 allows any address of the interface as the source; hosts
    solicit from their link-local. Looking for one would put a test
    on every forwarded packet. Recorded as L2TP-V6-14, deferred,
    reopened by a CPE seen doing it.
29. **bng_srg's per-session arrays are capped at 1,048,576 session
    indexes.** The index is bng_l2tp's and bng_srg cannot check it,
    so an RA add above the cap is refused instead of allocating
    whatever a caller names.
30. **A rebuilt session follows the profile as it is now, in both
    PPP frontends.** After a control plane restart a session whose
    profile has had ipv6 disabled runs no IPv6CP and serves no
    in-band DHCPv6; the peer's next IPv6CP packet draws a
    Protocol-Reject, as at a fresh open.

## Amendment (2026-12-06, vbng #601): a session with no address is not only the one at the ICCN

Point 1 lifted the driver's refusal of an L2tpSession with no address
for the install at the ICCN, and the driver and the mock dataplane
kept a narrower one: such a session carried no framed route, no
policer and no echo offload, and no `ipv6_ra`, since it could only be
a subscriber who had not authenticated. ADR 0040's amendment of the
same date makes it also an authenticated link that outlived its
addresses: its last DHCPv6 arm released, declined or expired, or its
only NCP closed. Its entity is re-asserted with no address and with
its echo offload, its services and, while IPv6CP is Opened, the
link's RA, and the driver refused it, which left the member holding
the old session with the IA_NA /128 and the delegated prefix's route
that the CP had already freed. Found by the defect review of osvbng
#601's diff; the plugins never refused it (bng_l2tp takes the echo and
the policers beside no address; bng_srg's RA of an l2tp link asks a
group and an MTU only).

1. **The driver and the mock hold an L2tpSession with no address as
   it stands**, with whatever else it carries. The CP still builds
   the entity at the ICCN with nothing but the call, so what the
   refusal guarded is unchanged by construction.
2. **An `ipv6_ra` on a session with no address is sent.** It is the
   RA with M or O and no prefix that starts the peer's DHCPv6 on a
   session addressed by DHCPv6 alone (point 23). Before this, a
   session with no IPv4 and no SLAAC source had its IPv6CP install
   refused by the driver and never heard an RA: tests/46 "A Session
   Addressed By DHCPv6 Alone Outlives Its Release And Is Bound Again"
   fails on main at its first advertisement for that reason.

## Amendment (Brandon, 2026-12-14, osvbng #666): the user plane holds a frame for an entity it has not applied yet

Problem: point 1 applies the L2tpSession at the ICCN "and only then is
PPP possible", and the component opens the link straight after the
apply. The entity travels on the SCi and waits in the member's apply
queue; the link's first Configure-Request travels on the CPRi and
arrived first, every time. The driver refused it by name (159 inject
drops for 200 calls), so every LNS call waited PPP's Restart timer,
three seconds (rfc1661 4.6), before its link could open, and a wave
of calls from BNG Blaster's LACs came up at about 150 a second
whatever its size, bounded by that wait alone (tests/55-scale-mlx5's
LNS wave; a capture has the LNS's first visible Configure-Request as
id 2, 3.000 s after the lost one). A tunnel's SCCRP lost the same
race and cost the LAC its one second retransmission of the SCCRQ.

1. **The driver holds the frame.** A CpFrame addressed to an L2TP
   tunnel or session entity the driver has not been handed is kept
   for that entity and sent, in the order it arrived, when the
   entity's apply returns. Brandon chose this over the control plane
   queueing the frame behind the apply's acknowledgement: the fact
   "held or not" is the driver's, and the server's apply queue is the
   path of every wave.
2. **Bounded three ways.** Two seconds (under the Restart timer, so a
   held frame leaves before its sender repeats it), four frames an
   entity, and the punt queue's depth in all. A frame past a bound is
   dropped and counted as the inject drop it was before.
3. **Any user plane owes the same.** The contract's rule is that a
   frame for an entity in a batch the UP has not applied yet is not
   lost to the order of the two streams; a driver for another
   dataplane holds it the same way.
4. **Counted.** `inject_held` on the `punt` show beside
   `inject_drops`.

Not changed: a PPP frame that arrives from the LAC before the session
is in the dataplane is still dropped there ("data dropped, no
session"), as the alternative rejected below has it. A peer that
sends its first Configure-Request with its ICCN repeats it on its own
Restart timer; one that answers ours does not wait.

Consequences: an LNS call's link opens when the session is applied,
not a Restart timer later.


## Amendment (Brandon, 2026-12-30, osvbng #1044): the link's router answers for its link-local

A session has no interface (point 6 gives its RA to a state that needs
none), so the link-local the LNS's Router Advertisements come from is
no address of the user plane's. A packet for it that left a tunnel
went on to `ip6-input` and was looked up in the link-local table of
the port the tunnel arrived on, a glean: the user plane solicited on
the core link for a subscriber's address, and a subscriber's ping of
its default router was answered from no source (measured on
tests/46-l2tp-lns with xl2tpd and pppd: 3 of 3 lost from the peer's
link-local, 2 of 2 from its address, seven solicitations sent on the
core port). A CPE whose WAN holds a link-local alone, or one that
monitors its gateway there, saw its IPv6 gateway down while it
forwarded. A Neighbor Solicitation for that address went the same way.

1. **Everything for a link-local goes where the Router Solicitation
   goes.** The decap hands every inner packet whose destination is a
   link-local unicast address, and a Neighbor Solicitation to a
   multicast group, to `bng-srg-l2tp-rs`, as point 24 has it hand the
   Router Solicitation. None of it is forwarded, policed or counted as
   the session's traffic. A packet with a global source now pays one
   test of its destination for this, on the header line its source
   check has read; the measured cost is in the pull request.
2. **The link's router answers two more messages.** An Echo Request to
   the link's link-local (rfc4443 4.2) and a Neighbor Solicitation
   whose target it is (rfc4861 7.2.4, with no Target Link-Layer
   Address option, as on a PPPoE link), on the main thread, written
   over the request and sent back into the session it came out of.
   Anything else for a link-local is dropped and counted: a PPP link
   has no third node.
3. **Their limit is one subscriber's too** (point 25). Ten a second a
   session a thread, a budget of their own beside the solicitation's
   one, dropped on the worker past it.
4. **A backup member answers neither**, as it answers no solicitation.

Rejected: an interface for the LNS's links that holds the link-local,
with a route to each peer's link-local on it as bng_ipoe and bng_pppoe
have in a circuit's table (osvbng #1043). It brings back the interface
point 6 and bng_l2tp's design did without, costs a FIB entry a
session, and puts every subscriber of the LNS in one link-local table,
where two CPEs that form the same link-local collide and the second
is not answered. Answering in the session the request arrived in needs
no route and has no such collision.
