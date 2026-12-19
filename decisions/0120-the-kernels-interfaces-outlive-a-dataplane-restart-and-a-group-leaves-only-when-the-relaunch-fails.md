# ADR 0120 - The kernel's interfaces outlive a dataplane restart, and a group leaves only when the relaunch fails

- Status: Accepted (2026-12-18, Brandon: option 1 of research/dataplane-restart-without-interface-loss.md, and the pair's policy asked of him in the session)
- Date: 2026-12-18
- Deciders: Brandon

## Context

A VPP that dies takes every linux-cp tap with it. The kernel deletes
the devices, their addresses and every route through them, FRR sees
its interfaces go, and the whole routing state of the member is torn
down and built again: OSPF adjacencies, LDP sessions, the VPN
families. research/dataplane-restart-without-interface-loss.md
measured it on tests/25 and tests/12: VPP is back and restored 0.4 s
after it is launched, and the path is back 8 to 13 s after the kill,
once 3 min 9 s, when the P kept a half-open LDP session until its
keepalive hold ran out. Not one of those seconds is VPP's. They are
the routing stack recovering from an interface loss that the restart
did not need to cause.

Two of the seconds were the product's own and are gone (osvbng rule
15): the agent learned of the death from a probe that had to fail and
then slept a backoff, 3.7 s from kill to launch, now under a
millisecond from the exit to the launch; and the kernel resync that
reads the routes the
kernel kept waited 2 s on a storm that was not there (osvbng-vpp patch
0015). What is left is the interface loss itself.

Two experiments in the note show it can be avoided. A tap made
persistent keeps its name, its ifindex, its addresses and its routes
when VPP dies, and a new VPP attaches to it by name. Its carrier still
drops, and ospfd kills its neighbour 0.15 s later. A queue of the tap
held by a process that is not VPP keeps the carrier, and FRR is told
nothing at all.

Keeping the interfaces changes what a restart means, and the note
lists what has to be decided before code: the stack keeps advertising
while VPP cannot forward; the kernel keeps state that names ifindexes
while every VPP index is new; sessions are programmed against
interfaces and tables that are new in every life.

## Decision

**A dataplane restart is not an interface event. The kernel devices
that mirror the dataplane's interfaces are created persistent, the
agent holds their carrier, and a new dataplane attaches to them by
name. A resilience group stays on a member whose dataplane died and
is being relaunched, and leaves it on the event that the relaunch
failed, never on a time.**

1. **The mirrors persist.** linux-cp creates a pair's tap persistent
   (the tap driver's `TAP_FLAG_PERSIST`; a patch in osvbng-vpp's queue,
   since `lcp_itf_pair_create` passes no such flag). A pair made for a
   host interface that already exists attaches to it. The device, its
   ifindex, its addresses, its neighbours and the routes through it
   are the kernel's and stay (DRI-1).
2. **The agent holds the carrier.** For every mirror the agent holds a
   detached queue of the tap from the moment the pair exists until the
   mirror is removed. The kernel reports carrier for as long as one
   queue is attached, so the routing stack receives no link event when
   VPP dies (DRI-2). The agent is the holder because it already
   outlives VPP and owns the mirrors' intent; no new process.
3. **The relaunch is started by the exit** (DRI-3, DRI-11; done in
   osvbng with this ADR): a pidfd on the attached VPP, the launch's
   readiness from the API socket appearing, no wait before a first
   relaunch. The backoff remains only from the second death in a row,
   which is the loop it protects against (rule 15).
4. **A new life is programmed from names, after its dependencies**
   (DRI-4, DRI-5). The driver empties every registry on a new
   attachment and rebuilds from what the dataplane holds, and the
   restore applies the mirror in passes, an entity whose circuit,
   table or lender is not there yet being refused and left pending,
   never applied against a value of the life before. That is today's
   behaviour and the audit in the design confirms it holds with the
   kernel side kept: the Go side keeps no kernel ifindex (every use is
   a lookup by name at the moment of use), and linux-cp's maps of
   ifindex to pair are the new process's own. What does not reset by
   itself any more is the kernel: the agent withdraws the sessions'
   kernel routes on a new epoch and writes them again as the sessions
   are restored, as it does today.
5. **The kernel is read once the pairs and tables are back** (DRI-6):
   the agent asks for linux-cp's synchronization when the restore has
   ended (osvbng-vpp patch 0011), and it starts at once (patch 0015).
   With the routes kept this is no longer only the VRF labels: it is
   every route the routing stack holds, which is why its start may not
   wait. A notification handled between a pair's creation and the
   restore's end is corrected by the synchronization's sweep.
6. **What stays advertised.** Through a restart the member keeps
   advertising everything it advertised: the pools, the VPN labels,
   the sessions' routes. Traffic for it is dropped for as long as VPP
   is away, measured at 0.75 s from the kill to the restored epoch.
   For one box there is no better path. For a pair the group stays
   too: a switchover is slower than the relaunch and moves every
   subscriber's gateway for a fault that is over before it completes
   (DRI-7).
7. **A group leaves on a failed relaunch.** The agent says the
   dataplane is lost, and its groups are free to be promoted
   elsewhere by the means they have today (ADR 0046, ADR 0066), on
   either of two events: the launch returns an error, or the launched
   VPP exits before its restore has ended. No timer of the product's
   decides it. From then the member also stops attracting traffic: it
   withdraws what it advertises for its groups, as a member that is
   not active does.
8. **The operator's timers still mean what they say** (DRI-8). A dead
   interval, a hold time or a BFD interval shorter than the restart
   fails the protocol as configured and the member is left by its
   peers. Survival is never bought by lengthening one, and the lab
   case that measures the restart runs with the suite's ordinary
   timers.
9. **The kernel never sees a down it did not have.** linux-cp copies
   its interface's administrative state, MTU and addresses to the tap.
   A new VPP makes its interface down and then up, and the note saw a
   5 ms administrative down on an attached tap, which costs the
   kernel its IPv6 addresses and routes. A pair that attaches to an
   existing device takes the device's state as it is and writes to it
   only once its own interface is in the state the mirror asks for.
10. **The MAC of a mirror is the same in every life.** The new VPP's
   interface carries the address its device already has in the
   kernel, or the neighbours' caches and OSPF's source would be wrong.
   A port's is the NIC's and already stable; a loopback's and a
   sub-interface's are made to be.
11. **A persistent device is removed on purpose.** The agent removes
   the device of a mirror its configuration no longer has, and a user
   plane that is stopped for good removes its own. A device found
   with one of the agent's names and no mirror behind it, after the
   agent and VPP both died, is adopted if the configuration has that
   mirror and removed if not; names are the agent's to give and are
   not shared with anything else in the namespace.

12. **A neighbour counts once it is heard from in this life.** A
   routing session that outlives the dataplane it crossed shows as up
   on both ends until a timer of its own ends it, whatever became of
   the far end meanwhile. A member's readiness (ADR 0066) therefore
   counts a neighbour only when a message has been read from it since
   the dataplane life began: the neighbour's next keepalive or hello
   at the latest, the operator's timer and the only evidence there
   is. Done for BGP with this ADR, where it was found (tests/03: a
   group moved onto a member whose BGP session the core had let
   expire 1.4 s after the member was back, and bounced); with the
   interfaces kept it holds for OSPF, OSPFv3 and LDP too, whose
   sessions then survive as BGP's do today. Not ready is not lost: an
   active group stays where it is, and only a move onto the member
   waits.

## Consequences

- A VPP crash or an operator's dataplane restart costs the time VPP is
  away and nothing in the routing stack: no adjacency, no LDP session,
  no BGP session moves, and the half-open LDP session of the note
  (DRI-9) has no cause left on this path. The lab case of DRI-10
  measures it and fails on a second nobody put there.
- The member attracts traffic it drops while VPP is away. That is the
  cost of point 6 and it is bounded by the relaunch, not by a timer.
- A VPP that cannot be relaunched is now a fault the agent must
  announce, where before the dead interfaces announced it. Point 7 is
  new behaviour with its own cases: a launch that fails, a VPP that
  dies during its restore, on one box and on a pair.
- Devices outlive their owner. Point 11 is new work and a new way to
  leak: a suite asserts the namespace holds no device without a
  mirror after a mirror is removed and after a user plane stops.
- Two patches join osvbng-vpp's queue (the persistent tap and attach,
  the state written on attach), to be proposed upstream with 0011 and
  0015.
- A hardware dataplane whose interfaces are the kernel's own meets
  points 1 and 2 without any of this; the requirement is on what the
  routing stack sees, not on taps (rule 9).
- The order of work: the design section with the audit of DRI-4 and
  DRI-5 and the ledger mapped to code and cases, then the tap patch,
  then the holder, then points 7 and 11.

## Alternatives considered

- **Repair each protocol and leave the interfaces dying:** an LSA
  throttle of zero, LDP hold times of seconds, TCP user timeouts.
  Every one is a timer set against a symptom of the same cause, the
  half-open session stays possible, and the P is not ours to
  configure.
- **The group leaves at once when VPP exits:** every crash becomes a
  switchover, slower than the relaunch it reacts to. Brandon chose to
  stay.
- **An operator's leaf between staying and leaving:** a leaf, a
  contract field and both paths tested from the first commit, for a
  choice nobody has asked to make. Open to a later ADR if an operator
  does.
- **A separate process holding the carrier:** would survive the
  agent's death too, but the agent's death leaves VPP running and
  holding its own queues, and both dying together is the member
  dying. One more supervised process for a case that is already an
  outage.
- **FRR graceful restart and its helpers:** answers a routing daemon
  restarting, not its interfaces vanishing, and needs every neighbour
  to cooperate.

## Amendment (2026-12-18, Brandon, the same day's review): a crash loop is a failed relaunch, devices follow the mirror, and no rule per protocol

Three things the review of this ADR changed.

1. **A second death inside the healthy window is a failed relaunch.**
   Point 7 named two events, and neither covers a VPP that is
   restored and dies seconds later, again and again: the group would
   stay and the member would attract traffic it drops for every
   backoff. A VPP that exits within the window in which the relaunch
   backoff counts it as not having lasted (two minutes,
   `RetryHealthy`) is a failed relaunch too: the member says its
   dataplane is lost, withdraws and its groups may leave. It goes on
   relaunching at the backoff's capped rate and is eligible again
   once a VPP has lasted the window. The window is a constant of the
   product that takes part in when a group moves, which rule 15 lets
   through only on Brandon's word: given, as a guard against a loop
   that is already failing and the same window the backoff uses. An
   operator's leaf for it waits for an operator who asks.
2. **A device follows its mirror entity, from the first commit.**
   Routed interfaces on the access side are made and removed all the
   time: a business customer on a C-VLAN with a /31, a VRF and BGP,
   from configuration or from RADIUS. Point 11 treated removal as a
   rare clean-up and the design put it last. It is a main path: the
   device of an interface is removed when its entity is, the restore
   of a new life removes every device whose entity went while the
   dataplane was away, and both land with the tap change. A session
   (IPoE, PPPoE, L2TP) is not an interface and has no device; it is
   restored from the mirror as today, under kernel interfaces that
   did not move.
3. **No readiness rule per protocol is planned.** Point 12 said the
   rule made for BGP would follow for OSPF, OSPFv3 and LDP. The
   purpose of this ADR is one change below every protocol, and a rule
   a daemon is the opposite. BGP's stands, since it answers a defect
   that exists today. Once the interfaces are kept it is measured
   whether a session that outlived a long outage can still read as
   connected, and if it can the answer is sought as one rule for
   every protocol.

Before any patch: the two experiments of the research note repeated
on the L3VPN lab, with an LDP and a BGP session across a VPP kill and
with a sub-interface in a VRF peering with a CE on a pair, and the
vpp-dev list and gerrit searched for an earlier attempt at persistent
linux-cp taps. A result against the design comes back to Brandon
before anything is built.

Point 6 also replaces ADR 0118's point 8: a new dataplane life no
longer withdraws the sessions' kernel routes before it reprograms.
They stay advertised with the rest, and a session the new life cannot
take loses its routes at the restore's commit.

## Amendment (2026-12-19): a VRF fed by the default instance waits for it

The first amendment's point 3 left readiness alone until it was
measured, and asked for one rule for every protocol if a rule was
needed. It was measured: a VRF with a BGP process and no neighbour of
its own (fed by the default instance's VPN sessions, ADR 0057) was
connected on the evidence of a dynamic route in its table (ADR 0066
point 2), and with the kernel's routes now outliving the dataplane
that evidence is there when the sessions it came over are not. After a
young VPP's death the member reported its group UP 3 ms after the
restore.

So: a VRF with nothing of its own to wait for, on a user plane whose
default instance has BGP neighbours, is connected when its table holds
a dynamic route and the default instance's protocols have converged,
by the default instance's rules (ADR 0066, and since ADR 0120 point 12
a BGP neighbour heard from in this dataplane life). Its reason is the
default instance's, named as such. This amends ADR 0066 point 2 for
that case. It is one rule for whatever feeds a VRF, not a rule a
protocol, and it adds no timer: the member is ready at the event that
makes it so, the default instance's own convergence.

