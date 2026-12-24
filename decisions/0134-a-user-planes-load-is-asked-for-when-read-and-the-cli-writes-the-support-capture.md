# ADR 0134 - A user plane's load is asked for when it is read, and the CLI writes the support capture

- Status: Accepted
- Date: 2026-12-24
- Deciders: Brandon

## Context

An operator cannot see from osvbng which worker reads which queue, what each
received and what was dropped where, nor send it to someone who can help
(osvbng #912, research/dataplane-load-and-support-capture.md). ADR 0044
serves state from what the control plane holds, which the user plane
reports. The difference over an interval the operator names cannot be had
from a report with an interval of its own: two reads ten seconds apart would
show one report twice.

## Decision

**The load is typed state in our model, and the control plane asks the user
plane for it when it is read.** The user plane answers from its dataplane's
statistics memory, which stops no worker. Nothing is sent while nobody reads.
A user plane that does not answer in two seconds has no load in that read, and
the rest of its state is served.

**The support capture is a command of the `osvbng` CLI that writes a file on
the machine it runs on.** It reads what the operator's own login may read,
and no operation in YANG makes or holds one. **It holds counts of subscribers
and none of them,** unless the operator names one.

## Consequences

- A figure is as old as the read, so a difference between two is of that
  interval, and a metrics scrape has the present one.
- A scrape costs each user plane one request.
- The figures are not streamed on change: they are in `counters`, which are
  sampled (ADR 0044).
- A capture cannot be taken by something that speaks NETCONF alone, and a
  control plane that is down leaves the host's half of it.

## Alternatives considered

- **A report at an interval,** as the session counters are sent: it needs an
  interval to choose, and hides what happens inside it.
- **A show of the user plane's own JSON,** as `errors` is: no schema, so no
  metrics, and names that are the dataplane's.
- **An operation in YANG that makes the capture:** the control plane would
  write or hold a file with the network's configuration in it.
