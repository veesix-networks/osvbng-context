# ADR 0139 - A NAT pool sizes itself, and is never refused for want of memory

- Status: Accepted
- Date: 2026-12-25
- Deciders: Brandon
- Amends: ADR 0138 point 2 (a pool the machine has not the memory for is
  refused) and point 5 (the mappings' memory), ADR 0062 point 11 (what clears a
  pool's sessions)

## Context

ADR 0138 took a pool's memory whole when it is made and refused one that does
not fit. An operator then had to know what `max-sessions` costs, a mandatory
number, and an update could leave their subscribers with no NAT. The next step
would have been a check in `osvbng update` for it.

Brandon, 2026-12-25: "I'm not sure how we've got to the point where we're
checking for nat pools though? this seems like we're becoming more and more
dependent on the user tuning the configurations and box rather than just getting
a fully functional BNG?" And: "what if someone doesn't want to run cgnat? are you
forcing a memory region to be used by automatically sizing?"

ADR 0136 had the answer for workers: with fewer CPUs than asked for the user
plane runs with what there is and says so.

Reading for this found that a pool given one more outside prefix had all of its
sessions cleared, while the commit called the change hitless.

## Decision

1. `max-sessions` may be left unset. The user plane then makes the pool for one
   session a port of its outside prefixes, in no more than a quarter of the
   memory there is, and at most 8 million: that is a second of a dataplane's
   start on the lab's servers.
2. With less memory than a `max-sessions` needs the pool is made for the sessions
   that fit. The pool's state has the number, and `host-findings` has
   `fewer-nat-sessions-than-configured`. NAT is never lost for it.
3. A size is worked out when the pool is made or changed, and at a dataplane's
   start. It is not followed while the pool runs, since a new size clears the
   sessions.
4. `max-sessions-per-subscriber` is 2000 unless set. It stops a home that
   misbehaves, and costs no memory of its own.
5. A user plane with no pool takes no memory for CGNAT. The list of mappings is
   made with the first pool, off VPP's heap, and takes pages as mappings come.
6. An outside prefix or an inside table that joins a pool clears nothing. One that
   leaves, and any other change of its shape, does as before.

## Consequences

- What an operator has to say of a pool is its addresses and the ports a
  subscriber gets.
- Two user planes of a group with unlike memory hold unlike numbers of sessions.
  Each one's state says its own.

## Requirements

| Id | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| NATM-5 | A pool with no `max-sessions` works, and its state says for how many | open | osvbng-vpp docs/PERF.md, osvbng tests/36-cgnat-ipoe |
| NATM-6 | A pool larger than the memory works with fewer and is said | open | osvbng-vpp docs/PERF.md, osvbng `TestAPoolMadeForFewerSessionsIsSaid` |
| NATM-7 | No pool, no memory for CGNAT | open | osvbng-vpp docs/PERF.md |
| NATM-8 | A prefix joining a pool leaves its sessions | open | osvbng tests/36-cgnat-ipoe |

## Alternatives considered

- **`osvbng update` refuses when the pools would not fit.** It leaves the
  operator to do the sum, and does nothing for a machine that loses memory.
- **Sessions' memory taken as they come.** Where it runs out is the kernel's
  choice of a process to end (ADR 0138).
