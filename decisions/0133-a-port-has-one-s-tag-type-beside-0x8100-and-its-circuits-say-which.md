# ADR 0133 - A port has one S-tag type beside 0x8100, and its circuits say which

- Status: Accepted
- Date: 2026-12-24
- Deciders: Brandon

## Context

Equipment older than 802.1ad, and some that is not, sends the outer tag of
QinQ as 0x9100 or 0x9200, and TR-178 [R-37] asks an access node to let the
type be set. A circuit's `tpid` is `DOT1Q` or `DOT1AD` (ADR 0028), so osvbng
cannot be put behind such a node (osvbng #911,
research/outer-tag-types.md).

VPP keeps two VLAN tables a port and a flag that says which one a
sub-interface is in. The flag means 0x88a8.

## Decision

1. A circuit's `tpid`, and `outer-tpid` of an L2 gateway handoff, gain
   `QINQ_9100` and `QINQ_9200`. The contract's enum has the same two.
2. The circuits of one port have at most one outer type beside 0x8100. A
   commit with two is refused, naming both circuits.
3. That type is the port's in the dataplane, and VPP's dot1ad flag means it:
   0x88a8 unless the port was told another. The driver tells the port before
   its first circuit of the type.
4. A frame with an outer tag of any other type is dropped and counted by
   name. It is never looked up as 0x8100.
5. Each card reads the port's type where it can; where it cannot, the
   software spread does the sharing out (ADR 0132 point 2 is what is
   promised then).

## Alternatives considered

- **Any mix of types on a port.** Every receive lookup and the sub-interface
  API would change for a case nobody has.
- **A setting of the port and not of the circuit.** It would say the same
  thing in a second place, and a circuit already has the leaf.
- **A number.** Any value would then be accepted, and a wrong one is a port
  that hears nothing.

## Consequences

- A port on which two makes of access node meet, with 0x88a8 and 0x9100, has
  to have one of them changed, or two ports.
- An X710 has one such type for the card, so both its ports have to agree for
  the card to read it.
