# ADR 0144 - Neighbour state events come from FRR's own notification channel

- Status: Accepted (Brandon, 2026-12-29, osvbng #1030)
- Date: 2026-12-29
- Deciders: Brandon

## Context

Nothing outside FRR is told when a routing neighbour changes state.
osvbng's routing driver reads the neighbours through vtysh, asked by a
kernel route event or by a five second period (ADR 0066, ADR 0067
point 6, ADR 0142). Failover works on that. The period decides only
when a neighbour is lost, or a member becomes ready, with no route
changing (osvbng #1029), and design/dataplane-restart.md names the
source of an event as a decision still to be made.

FRR has a channel for this. mgmtd listens on two unix sockets: the
daemons connect to one as back ends, and any number of clients connect
to the other, select YANG paths and are sent a message for each
change. FRR's header declares the client messages a public API. Read
at frr-10.7.1, zebra, staticd, ripd and ripngd are back ends; bgpd,
ospfd, ospf6d, isisd, ldpd and bfdd are not (bfdd is on FRR master).
Only isisd, of the protocols osvbng runs, defines a neighbour
notification, and it reaches no mgmtd client.

## Decision

**When osvbng needs to be told that a routing neighbour changed state,
it takes that from mgmtd's notification channel, and the daemons that
do not publish there are made to by patches written for FRR first.**
This is neighbour state only. Route changes come from the kernel over
netlink, as they do today (ADR 0038 point 8).

1. **The daemons**: isisd, ospfd, ospf6d, bgpd, bfdd and ldpd. Each
   becomes a back end for notifications only. It registers no
   configuration path, so its configuration stays with vtysh and
   frr-reload (ADR 0038 point 6). bfdd on FRR master is a back end
   for its configuration already and gains the notification alone.
2. **The notification** says which neighbour, its new state, and its
   VRF where the protocol has one. Every change of state is sent and
   the subscriber filters. BGP also sends End-of-RIB sent and received
   per address family, since a neighbour counts as converged only with
   both (ADR 0066 point 2). Names follow the IETF models where one
   exists. Each YANG module holds the notification and no
   configuration.
3. **An event is a reason to read, never the answer.** A subscriber of
   ours reads the neighbours again on each event and decides from the
   read, as the driver does today. Events are not counted or kept as
   state, so a missed or repeated one cannot leave a wrong answer.
4. **Proof before use.** osvbng #1030 proves the channel per protocol on
   FRR master and offers the patches to FRR, one pull request a
   protocol. No patch enters osvbng-frr for it (ADR 0117 point 2).
   osvbng's agent is unchanged, and the five second period stays, until
   osvbng #1029 is taken up.

## Consequences

- One channel and one client serve every protocol, and other users of
  FRR gain the same events.
- When a group moves is not changed by this. The rule stays ADR 0066
  point 2: at least one converged neighbour per configured protocol.
- mgmtd becomes something the events depend on. It keeps no history,
  and a daemon connects again up to 250 ms after mgmtd returns, so a
  change in that window reaches nobody. The proof measures the window,
  and #1029 cannot remove the period before it is closed.
- The period covers more than lost neighbours: a vtysh read that
  failed, a BGP peer heard from again after a dataplane restart, and
  the end of a graceful restart hold. #1029 needs an answer for each.
- FRR may refuse notification-only back ends, or ask for other names.
  Its answer to the first protocol decides how the rest are written.
- Open FRR pull requests cover OSPF (22058) and BGP (21297) in part.
  Whichever FRR merges first is the one we follow.

## Alternatives considered

- **Log lines, by file or socket:** no patch to the daemons, but the
  event exists only while each protocol's neighbour logging is
  configured; on the lab a BGP and an OSPF reset wrote no line
  (osvbng #1012). The socket target cannot be set through vtysh.
- **Each protocol's own feed** (BMP, the OSPF API server, SNMP traps):
  a client and a transport per protocol.
- **FRR's gRPC northbound:** no subscribe call, and FRR's maintainers
  send new subscribers to mgmtd.
- **A process's death as the event:** a daemon that restarts at once
  loses no forwarding, and acting on its death would move a group for
  nothing.
- **Full YANG conversion of each daemon:** the direction FRR is going,
  and far more than an event needs.
