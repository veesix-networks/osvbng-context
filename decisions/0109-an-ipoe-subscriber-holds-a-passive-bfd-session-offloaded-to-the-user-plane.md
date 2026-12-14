# ADR 0109 - An IPoE subscriber holds a passive BFD session, offloaded to the user plane

- Status: Accepted
- Date: 2026-12-13
- Deciders: Brandon

## Context

An IPoE session has no liveness signal (osvbng #649). A PPPoE session
has its LCP echoes, offloaded to the user plane (ADR 0032), and a
session a Router Solicitation started has its neighbour probe (ADR
0105). A session DHCP started is as alive as its lease: a gateway
behind a dead path keeps its address until T1, and the BNG keeps a
session for a gateway that left until the lease runs out. A gateway can
probe its own address through the BNG
(draft-patterson-intarea-ipoe-health section 3.4; rfc9747), reflected
by ordinary forwarding, which tells the gateway alone.

The ask is a single-hop BFD session (rfc5880, rfc5881) per IPoE
subscriber, the gateway speaking first, so liveness is part of the
session: visible per session, optionally acted on, and a gateway whose
session the BNG ends on purpose is told at once.

research/ipoe-subscriber-bfd.md is the note: the requirement ledger
(BFD-1 to BFD-77), what VPP's own BFD can and cannot do, the LCP echo
offload as the shape to follow, the cost of the punt path, the
arithmetic of a switchover. Its decisions were put to Brandon on
2026-12-13 (the question tool) and each was taken as recommended.

## Decision

**BFD is off unless a service profile or RADIUS turns it on for a
subscriber. An IPoE session admitted with it carries a BFD entity to
the user plane, which runs the whole session as the Passive end:
reception, the state machine, the timers and the transmit. The control
plane assigns the discriminator, shows the state, and acts on a Down
only when the profile says so.**

1. **osvbng is Passive, a recorded deviation.** rfc5881 section 3 says
   both sides of a single-hop session MUST take the Active role.
   osvbng takes the Passive role of rfc5880 6.1: it sends nothing for
   a session until a valid packet has given it the gateway's
   discriminator. The reason is the star: a BNG that is Active sends
   a packet a second to every enabled subscriber whether its gateway
   speaks BFD or not, and one that is Passive costs nothing toward a
   gateway that does not, and interoperates with any Active peer. A
   gateway that is itself Passive never comes up. This is the one
   place the feature contradicts a MUST, and it is this ADR that
   allows it (BFD-2).

2. **The session runs in the user plane, in osvbng's own plugins.**
   VPP's own BFD has no Passive role, creates sessions only by API
   for a named peer with an adjacency, sources from the port's MAC
   and takes UDP 3784 for the whole instance, routed BFD's included
   (the note, finding 1). The punt path would carry every packet of
   every session through the control plane and take every session
   Down when the control plane is away for a detection time (finding
   3). So: `bng-ipoe-input` hands a packet to the BFD node when its
   session has BFD, its destination is the session's gateway address
   and its UDP destination port is 3784, and no other packet is
   touched; a worker absorbs the steady state; a process node on the
   main thread owns the state machine, the timers and the transmit,
   built from the session's rewrite, so a backup member's frames are
   held by the gate that holds every other (ADR 0083). Nothing
   registers UDP 3784 or 3785 at the host stack: a probe a subscriber
   sends to its own address is forwarded back as before (BFD-77).

3. **A packet creates no state.** The BFD state is part of the
   installed IPoE session. A packet from an address with no session,
   or with a session whose profile has no BFD, is not BFD's: it takes
   the path it took before this ADR.

4. **The discriminator is the control plane's, and the session
   belongs to the group.** The control plane draws the local
   discriminator when it admits the session, random and nonzero and
   unique in the shard, keeps it in the session's journal record and
   projects it to every member, as it does the echo's magic numbers.
   The UDP source port is 49152 plus the discriminator modulo 16384,
   so every member sends the same one. A member whose group is backup
   holds the session and runs nothing: no transmit, no detection time,
   no event. A member whose group becomes active resumes: the first
   valid packet carrying the session's discriminator in Your
   Discriminator with the state Up is taken as the session being Up,
   the gateway's discriminator and intervals learned from it and the
   answer sent at once; any other first packet runs the state machine
   from Down. No runtime BFD state crosses the contract. To the
   gateway the group is one system (TR-459 4.4), and rfc5880 6.8.1's
   initial values apply when a session is created, which an activation
   is not: that reading is this ADR's, and it is what makes a
   switchover no Down. It holds while the switchover is shorter than
   the detect multiplier times the interval, less two intervals; a
   longer one is a Down at the gateway, correctly.

5. **Off by default, set by the service profile or by RADIUS.** The
   service profile, where a subscriber's QoS and NAT are, holds a
   `bfd` container: `enabled`, false by default; `desired-min-tx` and
   `required-min-rx`, in milliseconds, each 1000 by default and never
   below 1000; `detect-multiplier`, 3 by default; and `down-action`.
   An Accept may carry Veesix-BFD (26/66471/8, integer: 0 off, 1 on),
   which overrides the profile's `enabled` for that session and sits
   on the session context's AAA layer as the rates of ADR 0060 point 7
   do; the timers and the action stay the profile's, and a subscriber
   that needs others is given another profile by
   Veesix-Service-Profile. The attribute joins the CoA-mutable set
   beside the profile (ADR 0045 point 8): a CoA re-runs the services
   stage and the entity is re-asserted, one upsert per member.
   A configuration that never names BFD and a server that never sends
   the attribute run no BFD and answer none. Negotiation, the
   slow rate while not Up, jitter and Poll and Final are rfc5880's
   (6.8.2 to 6.8.7). No authentication, no Demand mode of our own (a
   gateway's is honoured), Required Min Echo RX Interval zero, the C
   bit set since the session runs through a control plane outage.
   IPv4 only: an IPv6 session is a second session by rfc5881 section 2
   and no gateway asks for it.

6. **AdminDown on every delete with a gateway listening.** When an
   IPoE session with a known remote discriminator is deleted, the
   user plane sends AdminDown with Diag 7 three times a second apart
   (rfc5880 6.8.16: for a detection time), from what it kept of the
   session for those seconds, and a re-add of the subscriber ends the
   stint. The delete carries no cause: a gateway that released its
   lease gets a notice it can ignore, and a session that is Down has
   no remote discriminator and gets nothing.

7. **On Down, the service profile's `down-action`.** `report`, the default:
   the state changes and nothing else does. `clear-binding`: a session
   that leaves Up by its detection time or by the gateway's Down is
   ended as a keepalive timeout ends a PPP session, its Stop carrying
   Lost-Carrier (rfc2866 5.10). A session that never came Up is never
   cleared, and a gateway's own AdminDown is shown and clears nothing:
   it is alive and has said BFD is off on purpose.

8. **Contract.** `IpoeSession.bfd` (the local discriminator, the two
   intervals, the multiplier), `Capabilities.ipoe_bfd`, a
   `SessionEvent` for a session leaving Up with its diagnostic, and
   the session's BFD state and counters in the statistics the user
   plane already reports. A session on a group with a member that does
   not advertise the capability is admitted without BFD, and its state
   says so: BFD reports liveness and provides no service. A non-VPP
   user plane implements the entity or does not advertise it.

9. **What an operator sees.** Per session, on gNMI and in the CLI:
   the state, both diagnostics, both discriminators, the negotiated
   intervals, the multiplier, the last change, packets in and out,
   the count of Downs, and the count of UDP 3785 packets reflected.

## Consequences

- A subscriber with BFD costs a packet each way per interval on the
  active member. At 100,000 sessions and one second the main thread
  builds about 114,000 frames a second with jitter; not measured. The
  issue records the cost at 10,000, and the transmit moves to the
  workers only if that measurement asks for it.
- `bng-ipoe-input` gains one test on the UDP branch it already takes
  for DHCP, measured in Clocks/Packet before it merges (rule 4).
- The Passive end is quiet while Down (rfc5880 6.8.7: no transmit
  with a zero remote discriminator), so the gateway learns of a
  failure from its own detection time, never from osvbng's Down.
- An unplanned member loss is longer than the default detection time
  (about 23 s on the compact pair, m2-acceptance.md): the gateway
  sees Down and the session comes back through Init. With
  `clear-binding` the new active member has nothing to clear, since
  it resumed nothing: a session ended by its gateway's renew is the
  gateway's doing.
- BFD is unauthenticated here: per-subscriber keys cannot be
  provisioned. The protections are the IPoE source and MAC check that
  found the session, TTL 255 on receive (rfc5881 section 5), the
  discriminator check, and no state from a packet.
- The switchover's own time against the bound is not measured, and
  what a real gateway does with a resumed session and with Diag 7 is
  the gateway's to prove.

## Alternatives considered

- **VPP's own BFD:** no Passive role, no session without a named peer
  and an adjacency, the wrong source MAC, and it would take routed
  BFD's port.
- **The state machine in the control plane over the punt path:** every
  packet of every session through the CPRi, and every session Down
  whenever the control plane restarts.
- **Active, as rfc5881 section 3 says, or a leaf to choose:** a packet
  a second to every enabled subscriber that never answers; the leaf
  is a second role to build and test that no gateway asks for.
- **BFD state replicated to the backup through the control plane:**
  keeps rfc5880's letter at an event and an entity update per session
  per transition.
- **A fresh session after a switchover:** always a Down at the
  gateway, two to three seconds after it.
- **A floor of 300 ms:** more than three packets a second per
  subscriber and a finer wheel, before any cost is measured.
- **A cause on the delete, so only clears and Disconnects send
  AdminDown:** a field on the contract to spare a gateway a notice it
  can ignore.

## Amendment (2026-12-13, osvbng #649): what the build and the lab settled

Decided by Brandon on 2026-12-13 (the question tool) after
tests/59-ipoe-bfd first ran against FRR's bfdd, and what the
implementation fixed inside the points above.

10. **A subscriber's discriminator is a keyed draw, not a fresh random
    one** (amends point 4). After the AdminDown of point 6 FRR's bfdd
    keeps the discriminator it had learned and names it in Your
    Discriminator in every packet after its renew: rfc5880 6.8.1 has a
    system forget the value when a Detection Time passes, and a session
    that is Down runs none. A re-admitted session with a newly drawn
    value discarded every one of those packets (6.8.6) and never came
    Up. The control plane now draws a subscriber's discriminator as 32
    bits of HMAC-SHA256 over the subscriber's key under a secret it
    reads from the kernel when it starts, a collision or a zero drawing
    the next attempt. The same subscriber is given the same value for
    as long as that control plane runs; without the secret it is as
    hard to guess as a random one. A control plane that restarts or
    takes over reads the values of the sessions on record from the
    journal, as before, and gives a subscriber admitted afterwards a
    value under its own secret.

11. **No limit per circuit** (amends the issue's contract). Nothing is
    punted: a worker absorbs the steady state and hands the main thread
    at most one packet of a session at a time, and only a session's own
    subscriber can hand one over. A circuit is bounded by its sessions.

12. **Every IPoE session with an IPv4 lease has a discriminator on its
    record**, drawn at its first acknowledgement whether or not BFD is
    enabled for it then, so a CoA or a profile change that turns BFD on
    finds it there.

13. **A change of the service profile reaches an installed session
    when the session is next asserted**: at its next renewal, or at
    once by a CoA, as a rate change does (ADR 0045 point 8; ADR 0060
    point 7). A CoA sets Veesix-BFD to 0 or 1 and cannot hand the
    choice back to the profile.

14. **The driver reports an install and reads the session at each
    change.** A BFD session that an add made is reported Down at once,
    with no call, so the operator sees a session waiting for its
    gateway. At each state change the driver reads the one session from
    the plugin and the event carries the whole status, so the control
    plane's view does not depend on the profile having a statistics
    interval.

15. **The resume is lazy.** A group becoming active is one gate call
    and no walk of its sessions: each session catches up at its next
    packet or timer, and the resume of point 4 is on offer for the
    detect multiplier times the required receive interval after the
    activation. A walk left a gap in which the gateway's Up was
    answered Down. The wheel ticks at 25 ms, which the jitter of
    rfc5880 6.8.7 needs at a one second interval.

Measured (osvbng-vpp #54, bng_ipoe docs/PERF.md): `bng-ipoe-input` at
33.9 to 34.3 Clocks/Packet against 34.6 to 34.9 before; the main
thread at 0.16 percent of its core for 10,000 sessions Up at one
second and 3.6 percent for 100,000. tests/59: 14 of 14 on two members
with bfdd as the gateway, a switchover in both directions with no Down
at the gateway.

Not proven: the session running through a control plane outage in the
lab, a dataplane restart's Diag 4 (the plugin starts a session with
Diag 0), a real gateway's firmware, and the ledger rows left open in
research/ipoe-subscriber-bfd.md.

## Amendment (2026-12-13): proven against a real gateway

An RDK-B gateway running a single-hop BFD client (Active, 1 s, 1 s,
3) against osvbng main at 495455bc, on QinQ 100.7, in a lab outside
this repository:

- Both ends Up at one second with a detection time of three.
- A cleared subscriber: AdminDown with Diag 7 arrived, the gateway
  asked for its lease again 0.6 s later, osvbng had the session back
  at 4.3 s and BFD was Up at 6.7 s. The same clear with the gateway on
  the echo fallback, before osvbng answered BFD, took 12 s.
- A cut link: both ends Down within 2.8 s, Up again 1.2 s after it
  was restored.
- BFD off in the profile: the gateway fell back to rfc9747 echo, which
  osvbng reflected and counted.
- The draft's probe ran beside BFD on the same session and stayed Up.

One thing the gateway side had to change, which any gateway will meet:
its firewall dropped osvbng's packets. A gateway's inbound policy is
drop, nothing opens UDP 3784, and connection tracking does not match
them to the gateway's own flow, since each end sends from its own
source port (rfc5881 section 4). The client now reads BFD off the
interface below the firewall and still accepts only TTL 255 from the
BNG. The operator docs say so.

That closes "a real gateway's firmware" in the list above; the rest
of it stands.

## Amendment (2026-12-14, osvbng #655): the ledger's open rows

The ten rows research/ipoe-subscriber-bfd.md left open are closed, each
with its test. Two of them needed a decision.

16. **A circuit with no subnet keeps BFD** (BFD-56; decided by Brandon
    on 2026-12-14, the question tool). rfc5881 section 6 says that on
    a multiaccess network Control packets MUST carry source and
    destination addresses that are part of the subnet. Under
    CONNECTED_SUBNET that holds by construction: the address a session
    is answered from is the circuit's address inside the pool's
    prefix, the lease's own subnet. Under UNNUMBERED_PTP the
    subscriber holds a /32 and its router is the circuit's address
    outside it, and a relayed lease can name one of our addresses as
    its router outside the mask its server gave: the circuit has no
    subnet for the two addresses to be part of. Such a session keeps
    its BFD session, between the leased address and the router its
    DHCP reply named. What the rule is for still holds: the packets
    travel the one hop (TTL 255 sent and required), and the source is
    the session's own by the IPoE source and MAC check. The
    alternative was to admit those sessions without BFD, which keeps
    the letter and leaves every unnumbered access without the feature.

17. **A session put back after a dataplane restart starts with Diag
    4** (BFD-47; rfc5880 6.8.15). bng_ipoe 1.11 takes
    `bfd_forwarding_reset` on the session add, read only by the add
    that makes the BFD session. The VPP driver sets it for a session
    the agent's restore of its mirror puts back into a dataplane that
    came holding no session, which is a new VPP life and nothing else;
    a dataplane an agent restart finds running holds its sessions and
    nothing is added. The gateway, if it is still Up, is answered Down
    with Diag 4, the diagnostic rides Init and is cleared at Up, and
    the member reports the session Down with it. An activation of the
    session's group before the gateway is heard drops the diagnostic:
    the session is then the group's, resumed from a member whose
    forwarding state was not lost (point 4). Nothing crosses the SCi
    for it: which sessions follow a reset is known where the reset
    happened.

Proven with them: the session through a control plane outage shorter
than the user plane's CP fault window (tests/59 "The Session Runs On
While The Control Plane Is Away"), and the dataplane restart (tests/59
"A Dataplane Restart Is A Down With Diag 4 And A Recovery"). That
closes the rest of "Not proven" in the first amendment.
