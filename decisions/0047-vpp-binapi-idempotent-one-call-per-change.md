# ADR 0047 - The VPP side is idempotent and a change is one call

- Status: Accepted
- Date: 2026-10-31
- Deciders: Brandon

## Context

tests/19's release bound (vbng #304) was first an apply-rate problem:
the agent drained a release wave no faster than bngblaster sent it,
because the CP's window of 4 batches capped what one mirror fsync
covered (ADR 0010 point 13 widens it). With the drain fixed, the storm
lost one DHCPv4 RELEASE in 3 of 40 waves, and VPP had punted one fewer
frame each time: `bng-ipoe-input: IPv4 dropped, no session for the
source` counted it. A dual-stack release is two entity changes, a
narrow when the first family leaves and a deletion when the second
does. The driver realized the narrow as a `bng_ipoe_session_del` then
a `bng_ipoe_session_add`, because the plugin refused an add over an
existing session. Between the two round trips the session was absent,
and a RELEASE for the remaining family arriving in that gap was
dropped by the anti-spoof filter. A RELEASE is sent once (rfc2131
4.4.6), so the session stayed until its lease ran out. On main the
slow drain did the narrow seconds after the client's RELEASE, which
hid it. The gap was recorded in design/dhcpv6-ipoe.md ("an update
message is the day the gap matters") and it costs every family join or
leave the remaining family's data packets too.

Brandon's rule from the same session: the VPP side must always be
idempotent, and a change must use the fewest API calls. An audit of
the four plugins and the driver against it found more paths that are
not (listed under Consequences).

## Decision

**Every plugin binapi message is idempotent, and a change to an
object is one call.** An add of what is already programmed succeeds
and changes nothing. A delete of what is absent succeeds. An add that
names an existing object is that object's new shape, applied inside
the one handler, which VPP runs under the worker barrier, so the
workers never see it absent or half-written. No state a repeated add
can inflate: state is set, not counted. The driver issues one call per
entity change and none for a re-assert that changes nothing. osvbng's
CLAUDE.md rule 12 and the osvbng-vpp plugin guide carry the rule.

The first application, in the session that decided it:

1. bng_ipoe 1.3: `bng_ipoe_session_add` is an upsert. Its addresses
   (the IPv4 address, or the IPv6 identity of ADR 0042 point 1) name
   at most one session on the circuit; that session's old keys and
   routes leave and the new ones arrive in the handler, on the same
   session index, with its counters running on. An identical add
   changes nothing. Addresses naming two different sessions are still
   refused (ENTRY_ALREADY_EXISTS). `bng_ipoe_session_del` of an absent
   session returns 0. The capability reply carries `replace`.
2. The driver changes an IPoE session with the one add, and touches
   bng_srg's RA listener only when the listener itself changes (a
   family leaving drops it, joining adds it). A change with no
   address in common (the IPv4 address and the IPv6 identity both
   new) is still a delete then an add, since nothing of the old
   session names the new one. A plugin without `replace` has a change
   refused by name rather than done with the gap.
3. The counters running on across a change suit ADR 0046 point 4: the
   agent's report before a change still makes the previous count
   exact, and the CP folds only a lower report as a reset.

## Consequences

- The narrow's gap is gone for the family that stays, for DHCP and
  data alike; tests/19 counts every RELEASE with the wider window.
  The narrow is also one round trip where it was two to four.
- The rest of the audit is a tracked work item, not this change:
  bng_pppoe's add and delete (a change is a delete and an add of up to
  four calls with bng_srg's RA config), bng_srg's group add and
  member refresh (a delete and an add that drops the virtual MAC of an
  active group), the RA listener's reference count, which a repeated
  add inflates, bng_punt's enable and disable, which count broadcast
  and multicast route references on every call, so a disable on an
  interface never enabled can remove another's route, and the
  driver's unnumbered, VRF and transport changes made as a teardown
  and a rebuild.
- The plugin docs (API.md, ARCHITECTURE.md) state the semantics; a
  control plane that relied on ENTRY_ALREADY_EXISTS from an add over
  an existing session now gets the change instead.

## Alternatives considered

- **A separate update message:** the caller would have to know
  whether the session exists, which is the state an idempotent add
  removes from the protocol; one message serves create and change.
- **Pass DHCP from an unknown source to the punt:** saves the RELEASE
  but leaves the data gap on every family change, and sends every
  unknown-source DHCP frame to the CP.
- **Accept the bound and loosen tests/19:** leaves the RELEASE loss,
  which holds a subscriber's address until its lease ends.

## Amendment (2026-10-31, vbng #309): the rest of the audit

The tracked paths, applied. Brandon decided the four open choices
through the question tool, the recommendation taken each time.

1. **bng_punt 1.1.** The enable is state: the broadcast (DHCPv4) and
   ff02::1:2 (DHCPv6) receive routes are referenced once per enabled
   interface, in the table it was enabled in, recorded so a move
   between tables releases the right one. A repeated enable left the
   route past the last disable and a disable of an interface never
   enabled removed another interface's route; tests/01 proves both
   ("A Repeated Punt Enable Is Undone By One Disable", "A Stray Punt
   Disable Leaves Another Interface's Route"), failing before the fix.
   The capability reply gains `api_version`, the one plugin that had
   none (decided).
2. **bng_srg 1.3, `replace`.** A group add naming an existing group is
   its new shape: the circuits leaving and joining are applied in the
   handler and the circuits that stay keep the virtual MAC, the
   responder, the link-local and the pending announce (less a leaving
   circuit's entries). A new virtual MAC is applied in place too, for
   any caller. Every delete of something absent succeeds (group,
   gateway, RA parameters, listener). The RA listeners are a set keyed
   by circuit, MAC and link-local, so a repeated add sends no second
   RA; RA parameters equal to the held ones restart no burst. An
   announce of the very list still pacing keeps its place; once sent,
   the same call announces again, so the operator's re-announce stands
   (decided).
3. **TR-459 6.7.6.1 kept for the SGRP fields.** The virtual MAC and the
   logical ports are not modifiable fields of an SGRP, so the driver
   still realizes a change of either as a delete and a re-create
   (decided). Circuits coming and going on a group's ports are no SGRP
   field: the driver changes the member set with the one add, which is
   what tests/03 and tests/10 assert ("A Circuit Joining And Leaving
   The Active Group Keeps Its Virtual MAC": the group's MAC adds and
   removals and its announce count unchanged on both members). An
   adopted group's port list is not compared until the mirror has
   applied it.
4. **bng_pppoe 1.4, `replace`.** A session add with a programmed
   session's identity on the same circuit is its new shape, applied in
   the handler on the same index with its counters running on; the
   echo offload restarts only when its own parameters change. The same
   identity on another circuit is refused as before: the CP allocates
   session ids per circuit and MAC, so it is another session whose id
   collided, never a move. The driver changes a session with the one
   add, the link's RA only when it changes; a new circuit, session id
   or MAC is a delete then an add.
5. **The driver.** An unnumbered lender change within one VRF is one
   call (VPP repoints a borrow in place), across VRFs four (the borrow
   must drop for the table bind); a borrow from the default instance
   on a new circuit is one call. A core interface's VRF move and
   teardown strip addresses with one `del_all`. The mirror turned on
   for an addressed interface writes the addresses onto the tap by
   netlink and leaves VPP's untouched (decided; it was a remove and
   re-add of each in VPP). The echo gate is called only for a port
   whose state changes, read back from bng_pppoe at adoption. A
   circuit retune refreshes its group once. A transport retune and a
   core interface placement change still delete and create the
   interface: VPP has no call that retags a sub-interface or moves an
   interface to another port.
6. **Consequences.** ADR 0043 point 6's "a change is a delete and an
   add" and ADR 0046 point 8's premise that a change restarts a
   PPPoE session's counters no longer hold for bng_pppoe 1.4; the
   report before a change is kept, harmless with counters that run
   on. A plugin without the capability has a change refused by name.
