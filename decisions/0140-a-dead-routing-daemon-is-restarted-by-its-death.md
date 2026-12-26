# ADR 0140 - A dead routing daemon is restarted by its death

- Status: Accepted
- Date: 2026-12-26
- Deciders: Brandon
- Amends: ADR 0117 point 2 (the patch queue has its first patch), ADR 0038
  point 11 (how a bgpd that died is told from one that runs)

## Context

A routing daemon killed on a user plane was seen dead in 0.04 s and restarted
4.99 s after (osvbng #820, measured on tests/69-l3vpn-l2tp). Nobody configured
those five seconds, and rule 15 has no place for them on a recovery path.

They are named in FRR's own source, watchfrr/watchfrr.c at frr-10.7.1.
`handle_read` meets the closed connection and calls `daemon_down`. That tries to
connect again, is refused, and arms `wakeup_down` on a timer of `gs.period`
(option `-i`, 5 s, give or take a tenth). Only `wakeup_down` calls
`try_restart`. Nothing is waited for in between: a connection closed and the
next one refused is a process that has exited.

## Decision

1. osvbng-frr patch 0001: `daemon_down` tries the restart itself when a daemon
   that was up has closed its connection and refuses the next. It adds no option
   and no constant, and the poll keeps its period for what has no event, a
   daemon that hangs.
2. The poll is not shortened with `-i`. A smaller number would be a wait of our
   own in place of FRR's, and would test the daemons for an answer more often.
3. What still holds a restart back is what protects a box from a loop that
   already fails: FRR's retry interval for a daemon that dies again (60 s,
   doubled up to 600 s). It must not delay a first restart, and it did: the
   start of all the daemons is the same job as the restart that follows a dead
   zebra, and was timed as one. A zebra killed 55 s after the start waited 9.9 s
   (tests/69-l3vpn-l2tp, 2026-12-26). The patch leaves the start untimed.
4. `frr-restart` decides from the process, and not from its pid alone, whether
   the bgpd it replaces still runs. The kernel closes a dying process's files
   before the process is gone, and the restart now comes that early: a killed
   bgpd taken for a running one would lose its Forwarding State bit.
5. The agent knows a bgpd's restart by its process. It held a member connected
   through one only when a poll had seen bgpd gone, and a bgpd that is back in
   0.4 s is never seen gone: the member was reported isolated, its group moved,
   and 4.7 s of upstream were lost (tests/52-evpn-access, one run of five). Now
   the read that meets another process starts the hold of ADR 0038 point 11,
   when that process was started with `-K`, forwarding preserved. A bgpd that
   follows a dead zebra has no `-K`: its routes are gone, nothing is held, and a
   hold already begun ends. The hold ends when every instance is back, where the
   first one used to end it for all.

## Consequences

- The patch queue is no longer empty. The patch is written to be offered to FRR
  and is dropped at the pin that brings it in.
- A daemon stopped by hand is started again at once, where it had up to five
  seconds. An operator who wants FRR down stops the service.

## Requirements

| Id | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| RDR-1 | A bgpd that dies is restarted at its death | done | osvbng tests/68-l3vpn-pppoe, tests/69-l3vpn-l2tp |
| RDR-2 | A zebra that dies brings the phased restart at its death | done | osvbng tests/68-l3vpn-pppoe, tests/69-l3vpn-l2tp |
| RDR-3 | A bgpd that was killed still claims its forwarding preserved | done | osvbng tests/12-routing |
| RDR-4 | A bgpd's restart under graceful restart moves no group, however fast it is | done | osvbng `TestABgpdReplacedBetweenTwoReadsIsARestart`, tests/52-evpn-access |

## Alternatives considered

- **The agent restarts the daemons:** ADR 0038 point 2 keeps the agent out of
  their supervision, and an agent that dies would take the supervision with it.
