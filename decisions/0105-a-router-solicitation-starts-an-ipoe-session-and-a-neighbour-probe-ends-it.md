# ADR 0105 - A Router Solicitation starts an IPoE session, and a neighbour probe ends it

- Status: Accepted
- Date: 2026-12-11
- Deciders: Brandon

## Context

ADR 0104 gave an IPoE subscriber a SLAAC /64 of its own, on the
sessions DHCP starts. A subscriber that sends neither DHCPv4 nor
DHCPv6 has no session, so no prefix: a host that configures itself by
SLAAC alone, which is what rfc8273 is written for, still had no IPv6.

Two rules stood in the way. The contract said ARP and IPv6 ND never
punt (up-contract.md audit item 7; TR-459 R-109, R-110): the user
plane answers them and the control plane never sees one. And a session
with no lease has nothing a client sends to end it: rfc8273 section 5
says the router "never knows when a subscriber stops using addresses
from a prefix, and additional procedures are required".

Brandon decided (2026-12-11, the question tool): a Router
Solicitation starts the session; what ends it is a neighbour probe
from the user plane, with the idle timeout as the operator's option
on top. Idle timeout alone and Session-Timeout alone were the other
candidates.

## Decision

**On a circuit that asks for it, a copy of a subscriber's Router
Solicitation reaches the control plane and starts a session whose only
content is a SLAAC prefix. The user plane probes that subscriber and
reports it when it stops answering, which ends the session.**

1. **The punt is a copy, and a trigger.** A circuit lists `ND_RS` in
   its `punt-protocol` (contract `PUNT_PROTOCOL_ND_RS`, CPRi
   `PROTOCOL_ND_RS`, bng_punt protocol 7). The user plane answers the
   solicitation itself exactly as before and sends a copy up, from its
   Ethernet header, when the source is link-local and the frame is not
   inside a PPPoE session. It is classed as new, policed at 20,000 a
   second by default, and bounded before that by the per-subscriber
   intake limit of ADR 0089, one solicitation every 3.5 s. Audit item
   7 stands for everything else: no ND message is the control plane's
   to answer, and the control plane sends none.

2. **Admission is DHCP's.** The key is the circuit and the MAC, the
   stages are the same (place, the capability gate, authenticate with
   the policy's username format over the MAC). A key whose session is
   installed needs nothing. A solicitation from the unspecified
   address starts nothing: the host solicits again from its link-local
   once it has one (rfc4861 6.3.7), and the session needs that address.

3. **The session is its prefix.** It installs only with a SLAAC prefix
   from the sources of ADR 0104 point 1; with none the attempt ends
   and is counted. It installs only where every member of the group
   advertises `Capabilities.ipoe_rs_trigger`. bng_ipoe names a session
   by an address or by its delegated prefix, so with no lease the
   driver programs the /64 as the prefix delegated to the subscriber,
   routed by its link-local; a lease that joins later is another
   identity there and the session is replaced with the /64 as a route.

4. **What ends it.** The entity carries `neighbor_probe` (interval and
   misses, from the IPoE profile's `neighbor-probe-interval`, 30 s, and
   `neighbor-probe-retries`, 3). bng_srg 1.10 sends a Neighbor
   Solicitation for the subscriber's link-local, unicast to its MAC
   from the group's link-local and virtual MAC (rfc4861 7.2.2), every
   interval, on the member whose group is active. A Neighbor
   Advertisement or a Router Solicitation from that MAC answers the
   interval. At the configured misses in a row it reports the
   subscriber, and again every interval; the driver turns the report
   into `SessionEvent` KEEPALIVE_TIMEOUT and the pipeline ends the
   session with Lost Carrier, as it does a PPP session whose echoes
   stopped. The plugin deletes nothing by itself (TR-459 4.5.39). The
   service profile's or RADIUS's idle timeout and session timeout end
   the session too. The session is held by its link
   (`Frontend.LinkHeld`): a DHCP lease that joins and leaves again
   leaves it as it was. A profile that stops serving IPv6 ends it.

5. **Contract v0.22.** `PUNT_PROTOCOL_ND_RS`, `PROTOCOL_ND_RS`,
   `IpoeSession.neighbor_probe`, `Capabilities.ipoe_rs_trigger`. The
   journal's session context gains the solicitation's evidence, the
   subscriber's link-local.

## Consequences

- A host with no DHCP client gets IPv6 on an IPoE circuit that punts
  `ND_RS`, about one RA after its first solicitation.
- A session costs one Neighbor Solicitation an interval and the
  subscriber's answer. At 100,000 such sessions and 30 s that is 3,300
  probes a second from the main thread's RA process; not measured.
- An answer is handed from the worker to the main thread through the
  queue the solicitations use, under the same per-subscriber limit,
  and only while some link is probed.
- Anyone on the circuit who can send a Router Solicitation from a new
  MAC can ask for a session and a /64. The bounds are the punt
  policer, the admission (a RADIUS policy can refuse a MAC), the pool,
  and the probe, which ends a session whose MAC answers nothing within
  the interval times the retries. The per-subscriber punt limits of
  ADR 0099 point 9 are still owed.
- A subscriber that answers no Neighbor Solicitation for its
  link-local loses its session. Hosts answer these by rfc4861 7.2.4.
- The first RA a new subscriber hears is the circuit's, with no
  prefix; its own follows when the session installs.
- Two allocator paths that rebuilt a lease around the IPv4 arm left
  the SLAAC arm out, and a lease joining such a session met them.
  Fixed with this.

## Alternatives considered

- **Idle timeout alone:** uses what exists, but a quiet host that is
  still there loses its prefix, and a host that left keeps one until
  the timeout.
- **Session-Timeout alone:** a departed host holds its /64 for the
  whole lifetime.
- **Punt every solicitation in place of answering it:** makes the
  control plane a responder, which audit item 7 exists to prevent, and
  puts the answer behind the CPRi.
- **Probe from the control plane over the CPRi:** an inject and a punt
  a subscriber an interval through the management link.
- **Any upstream packet as liveness:** the counters reach the control
  plane a stats interval late, and a host may be quiet and present.
  The idle timeout already offers this to an operator who wants it.
