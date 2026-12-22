# ADR 0129 - One circuit holds every C-VLAN of an S-VLAN

- Status: Accepted
- Date: 2026-12-22
- Deciders: Brandon

## Context

With a VLAN a home (TR-101's 1:1 VLAN, where the S-Tag and C-Tag pair
is what is unique to the access loop), an S-VLAN carries up to 4,094
homes. A circuit names its tags, so that is 4,094 circuits an S-VLAN,
each to be configured, committed, placed and programmed before its home
can log in. The model has a second shape, `any` on the innermost tag:
one circuit for the whole S-VLAN. A subscriber on one logs in, gets
its addresses, and passes no traffic (osvbng #867): the user plane
refuses the session because nothing tells it which C-VLAN the session
is on. ADR 0034 point 5 and ADR 0036 point 4 chose that refusal over
tagging frames wrongly and left the gap open;
design/subscriber-management.md says the exact tag joins the key when it
is closed. The configuration reference shows the shape in its examples
without a word about it.

An operator closed it in their own lab with a patch against v1.0.0 and
ran up to 3,795 homes on one circuit. It shows the shape works, and
reading it against main shows what the decision has to cover:

- **What was missing.** The session's C-VLAN on the contract, the tag in
  the subscriber's key, a check that a home's frames come on its own
  C-VLAN, and an ARP answer with the sender's tags. The last is already
  bng_srg's on main, which answers in the request's own frame.
- **The name it gave a session can be another's.** The key
  `olt1/cvlan7/<mac>` makes the session id `sess-olt1-cvlan7-<mac>`,
  which is also the id of the same MAC on a circuit named
  `olt1-cvlan7`. Two sessions with one id are one session (rule 5).
- **IPv6 stops after half an hour.** The periodic Router Advertisement
  is multicast once a circuit, and a circuit with no one C-VLAN has no
  tag to send it with. A home is advertised to at its login and when it
  solicits, and a host that has a router does not solicit (rfc4861
  6.3.7). At the defaults its default route ends 30 minutes after the
  login (`router-lifetime`, three times a `ra-interval` of 600 s). A
  test of a few minutes does not see it.
- **PPPoE stays refused**, in the same function, for the same reason.

## Decision

**A circuit that matches any inner tag is one access line per C-VLAN.
The C-VLAN is part of the subscriber's identity, travels with the
session on the contract, and everything the circuit does for one
subscriber elsewhere is done for one line here.**

1. **The key names the line.** On such a circuit the subscriber key is
   `<circuit>@<c-vlan>/<client>`. A circuit's id cannot hold an `@`
   (`vt:name`), so no other circuit's key or session id can be equal to
   it. A circuit with exact tags keeps its key, so nothing about it
   changes. The tags are the same on every member of a group, so the key
   names the subscriber wherever the group is active (rule 5).
2. **The contract carries the C-VLAN on every access session**:
   `inner_vlan` on `IpoeSession` and on `PppoeSession`, each the
   message's next number. It is the arrival's, which the core already
   keeps on the session's record. A user plane reads it only on a
   circuit that matches any inner tag; there it refuses a session with
   none. The capability `any_inner_vlan` says a user plane does this. A
   group with a member that does not advertise it refuses the admission
   by name, before an address is given.
3. **A line's frames come on its own C-VLAN.** The session plugins
   compare the frame's inner VLAN id with the session's, beside the
   source MAC they already compare, and drop and count a frame on
   another line's. The interface no longer says who sent it, so without
   this a home could send as its neighbour. The bytes are on the cache
   line the MAC check loads. It is measured before it merges (rule 4),
   on exact circuits as well, which must cost what they do today.
4. **Router Advertisements go to each line.** On such a circuit the
   periodic RA is one unicast frame a session, to its MAC on its tags
   (rfc6085; what ADR 0089 point 2 does for a solicited one), each
   session on its own timer inside rfc4861 6.2.4's interval, so a
   circuit of 4,000 is spread over the interval and never a burst. The
   final RA with a Router Lifetime of 0 (6.2.5) goes the same way.
5. **IPoE and PPPoE together.** A second access protocol that cannot use
   the shape is the lock-in rule 9 forbids, and the tags reach both
   plugins through one function.
6. **Resilience is what it is.** The session with its C-VLAN is on every
   member. The activation announce is already sent once per
   encapsulation the group's sessions use, so it covers each line as
   soon as the sessions carry their tag. A CP that takes over reads the
   key from the record.
7. **What an earlier release stored.** A session on such a circuit has
   an old key and has never passed a packet, because every user plane
   refused it. A CP that finds one at restore ends it and frees its
   addresses, and the home logs in anew under the new key. Changing a
   circuit's tag between a `vid` and `any` ends its sessions for the
   same reason: the key is another.
8. **It is built for 1.1.0, so no commit is refused.** v0 had the shape
   (`cvlan: any`) and its examples use it, so an operator coming from it
   writes the same here. A circuit of the L2 gateway or of a standalone
   CGNAT may match any inner tag as before: neither has a subscriber
   session.

## Consequences

- One circuit where there were thousands: a commit, a placement and a
  user plane start whose cost follows the S-VLANs and not the homes.
  Measured on main, decoding the access configuration of 4,000 circuits
  takes 47 ms (osvbng #866).
- One circuit is one set of policies. A line that needs its own is a
  circuit with its exact tag beside the wildcard. That VPP gives the
  frame to the exact sub-interface has to be shown by a lab case.
- What 4,000 unicast RAs an interval cost the main thread, measured on a
  lab node with 4,000 homes on one circuit: at an interval of 60 s, ten
  times the default rate, about 20 microseconds of each second. Every
  one due at once, as after a switchover, 4,000 left in 151 ms in wakes
  of at most 0.11 ms, none dropped. The control plane sends the
  parameters once and has no part in it.
- The change touches the contract, the core's key, both session
  plugins, bng_srg and the verifier. It starts with the research note
  (rule 11) and its exit test is a two-UP group with the same MAC on two
  C-VLANs, both protocols, a switchover each way, and IPv6 still
  forwarding after the first router lifetime has passed.

## Alternatives considered

- **A circuit a C-VLAN, generated:** a range on the inner tag expanded
  by the CP. It needs no change to a key, a plugin or an RA, and every
  cost of thousands of circuits stays: a sub-interface, its features and
  its RA timer each, on every member.
- **Take the operator's patch as it is:** it has the collision, the RA
  gap and PPPoE left out, gives the contract field a number chosen to
  stay clear of ours, and changes VPP's own ARP where bng_srg answers.
- **Learn the line from the access node's line id alone** (option 82,
  the PPPoE tags): it is absent from DHCPv6 without an LDRA and from
  every data frame, so the user plane could hold nobody to it.
- **Key by C-VLAN and not by MAC:** one line would be one subscriber
  whatever is behind it, and a second host on a bridged line would take
  the first one's session. The unified session is the circuit and the
  client (ADR 0040 point 2); here the circuit is the line.
