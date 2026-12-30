# ADR 0147 - A session its forwarding member rejects ends

- Status: Accepted (Brandon, 2026-12-29 on osvbng #1023 for points 3
  and 4; points 1 and 2 are how that decision is made to work, taken
  on 2026-12-30 with his word to do #1023 and recorded for him to read)
- Date: 2026-12-30
- Deciders: Brandon

## Context

A session whose entity a user plane refused stayed as it was: the
client held its address and believed it was online, the control plane
held the session, and the member forwarded nothing for it. The refusal
was listed under the user plane's `refusals` and logged, and nothing
followed. One cause, a user plane at its session limit, was closed at
admission (osvbng #1021); any other refusal by the member that
forwards left the same subscriber.

Brandon decided on 2026-12-29 that a session ends, with its cause,
when the member that forwards for it rejects its entity
(`APPLY_RESULT_REJECTED`), that an `APPLY_RESULT_ERROR` ends nothing,
and that a backup's refusal alone ends nothing. Reading the agent
showed the decision could not act: a user plane reported `REJECTED`
only for an upsert whose key it could not read, naming no entity, and
every refusal by the dataplane was an `ERROR`. So the user plane's
refusals had to be told apart first.

What the two session plugins answer to an add, read in bng_ipoe and
bng_pppoe on 2026-12-30:

| Answer | When |
| --- | --- |
| `INVALID_VALUE` | a field the plugin will not take: no address in either family, a prefix length, more framed routes than it holds, a session id of 0 or 0xffff, an MTU of 0, an echo with no interval, BFD values |
| `INVALID_VLAN` | a line without both tags on a circuit that matches any inner tag |
| `FEATURE_DISABLED` | a policer or a scheduler with no QoS plugin loaded, a bridged session with no L2TP plugin |
| `LIMIT_EXCEEDED` | the session limit, or the group table is full |
| `ENTRY_ALREADY_EXISTS` | a framed route, an identity or a BFD discriminator another session holds |
| `INVALID_SW_IF_INDEX`, `NO_SUCH_FIB`, `NO_SUCH_ENTRY` | the circuit's interface or a table is not there yet |

The agent applies a batch's upserts before its deletions, so the
session that holds the room or the route another session wants may be
leaving in the same batch.

## Decision

1. **A dataplane driver says which kind of refusal an apply met**, by
   marking its error (`contract.ErrRejected`, `contract.ErrNoRoom`):
   - *rejected*: the dataplane will not take the entity as it stands,
     whatever else changes on the user plane. For VPP: `INVALID_VALUE`,
     `INVALID_VLAN` and `FEATURE_DISABLED` from a session plugin's add.
   - *no room*: there is no room for it, or another entity holds what
     it names. For VPP: `LIMIT_EXCEEDED` and `ENTRY_ALREADY_EXISTS`.
   - anything else waits for something and carries no mark.
   The marks are the contract's, not VPP's: another dataplane's driver
   maps its own answers to the same two (rule 9).
2. **The agent reports `APPLY_RESULT_REJECTED`, naming the entity,**
   for a rejected apply at once, and for one that met no room when it
   still does at a retry, by which time the batch's deletions are
   applied. Everything else is `APPLY_RESULT_ERROR` as before. The
   entity stays pending and is retried either way, and a rejection is
   reported again at every retry.
3. **The control plane ends a session whose entity the member that
   forwards for it reports rejected**, through the one routine, with
   Lost Service (rfc2866 5.10: "Service can no longer be provided"),
   so its address goes back and its accounting stops. The member that
   forwards is the one every other session event is checked against
   (ADR 0032 point 4): the group's active member, or the circuit's one
   holder.
4. **A backup member's rejection alone ends nothing.** The session
   forwards on its active member. Because the rejection is repeated at
   each retry (point 2), a backup that becomes active with one
   standing is heard at its next retry and the session ends then.

Only sessions of the two access plugins are marked in this change
(`ipoe_session`, and a `pppoe_session` that is not a LAC's bridged
one). An L2TP session and tunnel, a NAT mapping and an L2GW line keep
reporting errors: their plugins' answers were not read for this.

## Consequences

- A subscriber whose session cannot be programmed is told so: a PPPoE
  session gets its Terminate-Request and PADT, an IPoE lease is gone
  and its next renewal starts over, and the operator has an accounting
  Stop with Lost Service and one log line naming the session, the
  member and the plugin's answer.
- A session that cannot be programmed for a reason that stays (a QoS
  profile on a user plane with no QoS plugin) is admitted and ended
  each time its client comes back. That is visible where the stuck
  session was not, and the admission's own checks are still the place
  to refuse it earlier.
- Between a backup's rejection and a switchover onto it nothing warns
  beyond the member's `refusals`, which list it for as long as it
  stands.
- A rejected entity is retried like any other pending one. The retry
  costs one plugin call per interval per rejected entity, and is what
  lets a rejection end by itself when the cause goes (a conflicting
  session leaving, a plugin loaded after a restart).
- No new state or counter: the refusals already list it, and the
  ending is counted as every ending is.

## Alternatives considered

- **End on any error after a time:** a timer chosen in code over a
  refusal that is not understood (rules 14 and 15), and it would end
  the sessions of a member that is only booting.
- **Treat a full session limit as a rejection at once:** the session
  that frees the room may be the next deletion in the same batch.
- **Let a backup's rejection end the session:** it forwards today; the
  decision of 2026-12-29 keeps it.
- **A new result in the contract for "no room":** the control plane
  would do the same with it as with a rejection, and an older control
  plane would not know it.
