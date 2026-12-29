# ADR 0143 - A member with no zebra is connected nowhere

- Status: Accepted (Brandon, 2026-12-29, osvbng #981)
- Date: 2026-12-29
- Deciders: Brandon

## Context

A member is ready for a group when the network instances of the
group's prefixes are connected, and ADR 0066 point 2 defines
connected: each dynamic protocol of the instance has a converged
neighbour and the instance's table holds a route from a dynamic
protocol. Neither asks whether zebra runs.

zebra is what puts a protocol's routes into the kernel and the
dataplane. When it dies, the kernel keeps every route it had, since
nothing sweeps them until a zebra starts, and ospfd and bgpd keep
their neighbours. Both halves of the definition stay true. The first
death is restarted at once (ADR 0140). A second within minutes waits
out watchfrr's own backoff for a daemon that keeps dying, which is
FRR's to keep: measured on tests/13-radius-switchover, 110 s, then
240 s, then 375 s. Through the 375 s wait the member reported its
group UP without a break (osvbng #981), for a routing stack that
could install nothing it learned.

## Decision

**An instance on a member whose zebra is not running is not
connected**, with "zebra is not running" as the reason, whatever its
table and its protocols' neighbours say. It amends ADR 0066 point 2,
which otherwise stands. The routing driver takes it from the read of
the daemons it already makes, and reports the change when that read
finds zebra gone or back. The group moves to the other member, or
stays there, by the rule ADR 0066 and ADR 0067 already have for a
member that is not ready.

## Consequences

- A group does not rest on, and is not moved onto, a member that
  forwards on the routes it had and can learn no others.
- A zebra that is restarted at once (ADR 0140) is away for less than
  the read's period and may not be seen at all; that death is found,
  as before, through the protocols that die with it.
- How soon a longer absence is seen is the daemon read's period, five
  seconds, until that read is an event (osvbng #1012).
- A member running no dynamic protocol is unaffected: its instances
  are not reported (ADR 0066 point 2).

## Alternatives considered

- **Leave it, since the kernel still forwards:** it forwards on a
  table nothing maintains; a route withdrawn by a neighbour stays in
  it until zebra returns.
- **Shorten watchfrr's backoff:** it is FRR's protection for a daemon
  that keeps dying, and however short, the member would say ready
  through it.
