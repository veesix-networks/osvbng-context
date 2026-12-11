# ADR 0104 - An IPoE subscriber's SLAAC prefix is a /64 of its own, advertised to it alone

- Status: Accepted
- Date: 2026-12-11
- Deciders: Brandon

## Context

ADR 0041 point 3 gave an IPoE circuit's Router Advertisement no Prefix
Information option: the IA_NA address is a /128, nothing is on-link
but the gateway, and an A=1 prefix shared by a circuit "would invite
SLAAC addresses with no binding". An IPoE subscriber therefore had
IPv6 by DHCPv6 or not at all, and a host that does no DHCPv6 address
assignment (rfc7934 names the practice; Android is the common case)
had none. A PPP session has had a SLAAC /64 of its own since ADR
0041's amendment, from a `slaac-pool`, Framed-IPv6-Prefix or
Framed-IPv6-Pool.

The objection of point 3 is to a prefix shared by the circuit's
subscribers. rfc8273 is the answer the industry settled on for
shared access: a unique /64 for each subscriber, advertised to that
subscriber alone. research/ipoe-slaac.md has the reading and the
ledger.

Brandon chose (2026-12-11, the question tool): a /64 for each
subscriber; on the sessions DHCP starts now, with a Router
Solicitation as a session's start the next issue.

## Decision

**An IPoE session takes a /64 of its own when its AAA result or its
subscriber profile names a source for one, is advertised that prefix
alone and by itself, and has it routed to it. The prefix has no lease:
it lives and ends with the session.**

1. **The source and the pools are PPP's.** The Accept's
   Framed-IPv6-Prefix (rfc3162 2.3) or Framed-IPv6-Pool (rfc6911 2.4),
   the local user's slaac leaves, else the subscriber profile's
   `slaac-pool`: a pd-pool whose delegated length is 64. The allocator
   arm is the one a PPP session uses. A session with no source is DHCP
   alone, as before. The prefix is offered and bound at the install a
   DHCPv4 ACK or a DHCPv6 Reply makes, and a renewal or a second family
   joining keeps it.

2. **Advertised to the one subscriber.** bng_srg's RA sender gains an
   Ethernet link (api 1.9, capability `ra_ether_link`), keyed by the
   circuit and the subscriber's MAC: the circuit's RA parameters with
   the prefix as their one Prefix Information option, A set, L clear,
   the profile's preferred and valid lifetimes. Its RA goes to the
   all-nodes address at the subscriber's link-layer address and
   nowhere else (rfc8273 section 4, rfc6085), solicited and
   unsolicited. A Router Solicitation from a MAC that has a link is
   answered with the link's RA. The circuit's own RA is unchanged and
   still carries no prefix: ADR 0041 point 3 stands for it. M and O
   stay as the circuit has them, set, since the profile serves DHCPv6
   beside it; rfc8273's M=0 is its advice for a network with no
   DHCPv6 addressing.

3. **Routed to the session, and its source.** The prefix is a route to
   the session in bng_ipoe beside its framed routes, so any address
   the subscriber forms in it is forwarded to it and admitted as its
   source, and the same address from another MAC is dropped. No
   neighbour entry is kept for an address in the prefix.

4. **No lease; the session's life.** A router "never knows when a
   subscriber stops using addresses from a prefix" (rfc8273 section
   5), so the prefix is bound without instants and never holds a
   session: a session whose last DHCP lease ends is over, and the
   prefix with it (`Binding.Leased`). When the link is deleted the
   subscriber, who stays on the circuit, is sent one last RA with the
   prefix's lifetimes zero.

5. **The advertising interval is inside the preferred lifetime.**
   "The applicable MaxRtrAdvInterval on the first-hop router MUST,
   therefore, be lower than the preferred lifetime" (section 5). A
   link that carries a SLAAC prefix advertises at the profile's
   `ra-interval` and no less often than a third of the preferred
   lifetime, never under 4 s. The same rule is applied to a PPP
   link's RA, PPPoE and L2TP, which had none. A profile is not refused
   at commit for it: short lifetimes chosen for DHCPv6 are legitimate
   on a profile whose sessions may or may not take a prefix.

6. **Contract v0.21.** `IpoeSession.slaac` is the Prefix Information
   option; `SubscriberAddressing.slaac_prefix` is the route. A user
   plane says it can do both with `Capabilities.ipoe_slaac` (the RA
   sender with the Ethernet link, bng_ipoe's IPv6 and framed routes).
   The prefix is offered only where every member of the circuit's
   group advertises it and the IPoE profile serves IPv6; a source the
   AAA result names and that cannot be honoured is counted and
   logged, and the session installs without it. A prefix that cannot
   be had (the pool exhausted, a static prefix held by another
   subscriber) is counted the same way: the DHCP exchange is not
   refused for a prefix it did not ask for.

## Consequences

- A host with no DHCPv6 client has IPv6 on an IPoE circuit once a
  session exists for its line, which today DHCPv4 or DHCPv6 starts. A
  line that speaks neither is the next issue (a Router Solicitation
  as a session's start, with its own rule for the session's end).
- A subscriber may hold an IA_NA address, a delegated prefix and a
  SLAAC /64 at once; each is counted against its own pool.
- One RA state in bng_srg for each session with a prefix, as a PPP
  session has. At 100,000 sessions that is 100,000 periodic RAs an
  interval; not measured at scale yet.
- The link is not in the plugin's dump. A session adopted after an
  agent restart has its link asked for again when its entity is
  asserted (one call the plugin answers in place), and deleted when
  the entity that claims it names no prefix.
- A PPP link whose profile has a preferred lifetime under three times
  its `ra-interval` now advertises more often than `ra-interval`.

## Alternatives considered

- **A prefix shared by the circuit's subscribers** (the classic
  on-link /64): no per-subscriber source filter short of snooping
  every DAD, and a rogue or stale host shares the prefix. What point 3
  of ADR 0041 refused.
- **DHCPv6 only, as before:** leaves hosts without DHCPv6 addressing
  with no IPv6.
- **M clear on the link's RA:** rfc8273's advice for SLAAC-only
  networks; here the same circuit serves IA_NA and IA_PD, and a CPE
  that wants a delegated prefix needs M or O to start DHCPv6.
- **A lease for the prefix, renewed by seeing traffic or DAD:** state
  the RFC says a router cannot have reliably; the session's own life
  is the one that is known.
- **Refuse a profile whose `ra-interval` is not lower than its
  preferred lifetime:** breaks configurations that were valid for
  DHCPv6 alone.
