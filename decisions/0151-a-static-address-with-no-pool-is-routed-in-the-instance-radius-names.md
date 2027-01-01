# ADR 0151 - A static address with no pool is routed in the instance RADIUS names

- Status: Accepted (Brandon, 2027-01-02 in session, on osvbng #1076:
  a pool is what a resilience group advertises, not a condition of an
  address RADIUS gave, and the per-session route is what advertises
  such an address)
- Date: 2027-01-02
- Deciders: Brandon
- Amends: ADR 0124 (point 2: a session with no pool)

## Context

ADR 0124 point 2 made the instance RADIUS names a check on the
session's pool and never a selection, because a subscriber profile's
pools share one instance and choosing among pools by instance would
be policy no operator configured. It then said "a session with no
pool at all is refused".

An operator whose addresses live in RADIUS sends Framed-IP-Address
with Framed-IP-Netmask 255.255.255.255 and the VRF, and no pool
(osvbng #1076). In the default instance that works with no pool at
all. With an instance named it was refused, and the way round was an
unused pool a VRF, named like the VRF, that never allocates.

The reason for the check does not reach that case. There is no pool
to choose between, and the provider has said where the address
belongs. A pool is not what makes the address reachable either: a
pool's prefix is advertised by its resilience group, and an address
outside every prefix is advertised a session at a time by the group's
`subscriber-routes` and a family's `redistribute SUBSCRIBER` (ADR
0038), whatever gave the address.

## Decision

**With no pool applying to the session, a static IPv4 address that
carries its own mask is routed in the instance the provider named.
Everything else of ADR 0124 point 2 stands.**

1. **The check stays a check.** Where a pool applies to a family, the
   Accept's or the profile's for the group, it must be in the
   instance named, and the admission is refused naming the pool and
   its instance, as before. Nothing is selected by instance.
2. **No pool, a static address with its mask: admitted in the
   instance named.** The Address stage binds it as it binds a static
   address with no pool in the default instance, and the lease
   records the instance, so a restart and a renewal keep it. A framed
   route of that session is covered in the same instance.
3. **No pool and no such address: refused**, naming what is missing.
   A static address without a mask and without a pool has no subnet
   (the Address stage's existing refusal), and a session with neither
   has nothing to route in the instance.
4. **IPv6 is as it was.** A static IPv6 address, delegated prefix or
   SLAAC prefix outside any pool still takes its instance from one of
   the key's pools and is refused where none names one, in the
   default instance as in any other. Lifting that is its own change.
5. **How the provider hears of the instance.** The frame's allocator
   puts it on the IPv4 request, from the attempt's Accept while it is
   in flight and from the session's record afterwards. No frontend
   sets it, so a new access protocol gets it for nothing (rule 9).

## Consequences

- Addresses managed in RADIUS need no pool in a VRF. Advertising them
  is `subscriber-routes` on the group and `redistribute SUBSCRIBER`
  in the VRF's BGP family, as for any address outside a pool's prefix.
- An IPoE circuit still needs its unnumbered interface in the VRF to
  answer as the gateway; PPPoE and an L2TP LNS do not.
- A CoA or a Disconnect that names the instance matches the session,
  since the session's record holds the instance its address is
  routed in (ADR 0124 point 3).
- The reporter's workaround, a pool a VRF that never allocates, keeps
  working: a pool that applies is still checked.

## Alternatives considered

- **Keep the refusal and document the unused pool.** It makes an
  operator configure something that does nothing, per VRF, to be
  allowed to use what RADIUS already said.
- **Take the instance from the Accept even where a pool applies.**
  That is selecting by instance, which ADR 0124 refused for a reason
  that still holds.
- **Lift the IPv6 rule in the same change.** Wanted, but it changes
  what the default instance accepts as well, and nobody has asked for
  it with a case to prove it on.
