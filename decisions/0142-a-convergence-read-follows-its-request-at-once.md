# ADR 0142 - A convergence read follows its request at once

- Status: Accepted (Brandon, 2026-12-29, osvbng #1012)
- Date: 2026-12-29
- Deciders: Brandon

## Context

A member's readiness is read from FRR: the routing driver asks each
waited-for protocol for its neighbours and reports an instance
connected or not, and the CP moves a group on that report (ADR 0066,
ADR 0067). ADR 0067 point 6 made the removal of a dynamic route from
a connected instance's table ask for such a read, "at most one a
second": the driver held two reads of a converged instance a second
apart (`readGap`), so that the churn of a full table would not cost a
vtysh run per route.

That second is a time of the product's own on a failover path, which
rule 15 does not allow (osvbng #1012). A route's withdrawal that came
within a second of the last read, which is every withdrawal but the
first of a table that is leaving, was read up to a second later, and
the CP learned that much later that the member had lost its
neighbour.

The gap was also not what bounded the cost. A request is a flag, not
a queue: the requests that arrive while a read runs are one request,
so a table's churn was already one read after another and never one a
route.

## Decision

**A read of the protocols follows its request with nothing between
them**, whether an instance is still waiting to connect or every one
has converged. The requests that arrive while a read runs become one
read, which starts when that one ends. This takes "at most one a
second" out of ADR 0067 point 6; the rest of that point stands, the
period included, until FRR gives the driver an event for a session
lost with no route (osvbng #1012, design/dataplane-restart.md, the
table of the product's timers).

## Consequences

- A member that loses its neighbour while its routes leave is reported
  by the read that follows the first withdrawal the last read did not
  cover, with no second added.
- While a full table churns on a converged member, the driver reads
  again as soon as each read ends for as long as routes keep leaving:
  a few vtysh runs a second on the main core's side where there was
  one. The reads stop no worker (rule 16) and end with the churn.
- Nothing is configurable here, as before.

## Alternatives considered

- **Keep the gap, shorter:** a smaller number of the product's own on
  the same path; rule 15 is about the kind of thing, not its size.
- **Read only on the first withdrawal of a burst:** the driver cannot
  tell a burst's last route from its first, and the neighbour may be
  lost by a later one.
