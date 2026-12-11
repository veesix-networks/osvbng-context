# Research note: SLAAC for an IPoE subscriber (a /64 of its own, rfc8273)

Written before the code, per ADR 0024; the Exit filled in as built.

- Issue: IPv6 by every standard method on every access type (Brandon,
  2026-12-11): DHCPv6 stateful, stateless and prefix delegation were
  served on IPoE, PPPoE and L2TP, SLAAC on the two PPP ones only
- Phase 1 step or work package: none, after v1.0.0
- Feeds ADRs: 0104

## Question

How does an IPoE subscriber get an address by SLAAC on a circuit it
may share with others, without the faults ADR 0041 point 3 refused a
circuit prefix for: addresses with no binding, no source filter, one
subscriber reaching another on the link.

## Sources read

- rfc8273 (Unique IPv6 Prefix per Host), whole; in
  research/specs/rfc.
- rfc4861 4.2, 4.6.2, 6.2.1, 6.2.4 to 6.2.6 (the RA, the Prefix
  Information option, the intervals, the solicited answer, ceasing to
  advertise); rfc4862 5.5.3 (what a host does with the option, the
  two-hour rule); rfc6085 (an IPv6 multicast destination at a unicast
  link-layer address); rfc7934 (hosts that take no DHCPv6 address).
- rfc3162 2.3 and rfc6911 2.4 (Framed-IPv6-Prefix, Framed-IPv6-Pool).
- ADR 0041 and its amendment (the RA sender, the PPP link, the prefix
  list), ADR 0089 (a solicited RA is one subscriber's), ADR 0042
  (bng_ipoe's IPv6 source filter), ADR 0038 point 9 (framed routes).
- osvbng at 7dbe48fc: `internal/cp/ipam` (the SLAAC arm a PPP session
  uses), `internal/cp/ipoe` (where a commit builds its binding),
  `internal/dataplane/vpp/pppoe.go` (a PPP link's RA), bng_srg
  `bng_srg_ra.c` (links keyed by circuit, MAC and PPPoE session id).

## What the specs require

R1. rfc8273 section 4: a solicited or unsolicited RA "MUST be sent
only to the subscriber that has been assigned the unique IPv6 prefix
contained in the RA", by sending to the all-nodes group with "the
link-layer unicast address of the subscriber" as the link-layer
destination (rfc6085). A solicited RA may instead go to the
subscriber's link-local; "unsolicited RAs are always sent to the
all-nodes group".

R2. Section 4, the flags of best practice: A=1, L=0 (the subscriber
"will always send packets to those addresses to the appropriate
gateway"), O=1, and M=0 "(this flag may be set to 1 in the future
if/when DHCPv6-prefix-delegation support is desired)". The prefix is
"currently a /64".

R3. Section 5: the router "extends these lifetimes by sending an
unsolicited RA, the applicable MaxRtrAdvInterval on the first-hop
router MUST, therefore, be lower than the preferred lifetime", and
"the first-hop router never knows when a subscriber stops using
addresses from a prefix".

R4. rfc4862 5.5.3 e: a host accepts a shorter valid lifetime only down
to two hours unless the RA is authenticated, so a withdrawn prefix is
deprecated at once (preferred lifetime zero) and forgotten by the host
within two hours.

## What was there

- The allocator already had a SLAAC arm (offer, bind, release, static
  prefixes, pools of /64s) and the IPoE frontend ignored it by name.
- bng_ipoe already routes prefixes to a session and admits them as
  its sources: framed routes.
- bng_srg already had RA states that are one subscriber's (a PPPoE
  session's and an L2TP session's), with their own schedule and their
  own prefix list. What was missing is one framed as plain Ethernet
  to a MAC.
- The pipeline ended a session when its binding had nothing bound. A
  bound SLAAC prefix would have held an IPoE session open after its
  last lease.
- The allocator's release of the IPv4 arm rebuilt the binding from
  the IA_NA and the IA_PD and left the SLAAC arm out, with its claim
  on the prefix still standing. No PPP session releases IPv4 alone,
  so nothing had met it; tests/11 did, as a Stop without the prefix
  and a second session refused its own static prefix. Fixed with
  this work.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| SLA-1 | An IPoE session takes a /64 at the install its DHCP exchange makes, under SERVER, RELAY or PROXY, when the AAA result, the local user or the subscriber profile's slaac-pool names a source, and keeps it across renewals and a second family joining; with no source it is DHCP alone | rfc8273 4; rfc3162 2.3; rfc6911 2.4; ADR 0104 point 1 | done | TestAnIpoeSessionTakesASlaacPrefixOfItsOwn; TestARelayedSessionTakesItsSlaacPrefixFromOurPool; tests/15 "An IPoE Subscriber Is Advertised A /64 Of Its Own"; tests/11 "The Accept's Framed-IPv6-Prefix Is The Subscriber's Own SLAAC Prefix" |
| SLA-2 | The prefix is the subscriber's alone: a second subscriber of the same circuit is given another | rfc8273 3, 4 | done | TestAnIpoeSessionTakesASlaacPrefixOfItsOwn; tests/15 "A Second Subscriber Has Another Prefix And Never Hears The First's" |
| SLA-3 | The RA that carries the prefix goes to all-nodes at the subscriber's link-layer address and to nobody else, solicited and unsolicited, with one Prefix Information option, A set, L clear, the profile's lifetimes | R1, R2; rfc6085 | done | TestIpoeSlaacPrefixIsARouteAndALinkToTheOneSubscriber; tests/15, the two cases above |
| SLA-4 | The prefix has no lease and never holds a session: the session's last DHCP lease ending ends it and frees the prefix, and so does the profile ceasing to serve IPv6 | R3; ADR 0104 point 4; ADR 0040 point 3 | done | TestASlaacPrefixEndsWithTheSessionsLastLease; TestASlaacPrefixEndsWhenTheProfileStopsServingIPv6; TestASlaacPrefixOutlivesTheIPv4LeaseAndIsFreeAfterTheSession; tests/15 "The Prefix Is Withdrawn When The Session's Last Lease Ends" |
| SLA-5 | A link that advertises a SLAAC prefix does so at an interval lower than the preferred lifetime, IPoE and PPP alike | R3 | done | TestASlaacLinkAdvertisesInsideItsPreferredLifetime; TestIpoeSlaacPrefixIsARouteAndALinkToTheOneSubscriber |
| SLA-6 | The prefix is routed to the session and any address in it is admitted as the session's source; the same address from another MAC and a source in no session's prefix are dropped and counted | ADR 0042 point 3; BCP 38 | done | TestIpoeSlaacPrefixIsARouteAndALinkToTheOneSubscriber; tests/15 "IPv6 From The Subscriber's Prefix Is Forwarded And Any Other Source Is Dropped" |
| SLA-7 | The driver reconciles the link: nothing for the same entity, one call for new lifetimes or the circuit's parameters changing, the link's delete when the prefix leaves, and no link left behind by a session adopted after an agent restart | rule 12; ADR 0036 point 5 | done | TestIpoeSlaacPrefixIsARouteAndALinkToTheOneSubscriber; TestAnAdoptedSessionsSlaacLinkLeavesWithItsPrefix |
| SLA-8 | When the link is deleted the subscriber is sent one last RA with the prefix's lifetimes zero | R4; rfc4861 6.2.5 by analogy | done | tests/15 "The Prefix Is Withdrawn When The Session's Last Lease Ends" |
| SLA-9 | The prefix is offered only where every member of the group advertises `ipoe_slaac` and the profile serves IPv6; a source that cannot be honoured is counted and the session installs; the driver refuses by name a prefix it cannot advertise or that is not a /64 | rule 8a, rule 9, rule 10 | done | TestASlaacPrefixIsNotOfferedWhereItCannotBeAdvertised; TestIpoeSlaacRefusalsAndACircuitThatAdvertisesNothing |

## Options the spec leaves open, and the choice

- **The solicited RA's destination.** All-nodes at the subscriber's
  MAC, the form R1 requires of the unsolicited one, for both: one
  frame shape, and a solicitor with no link-local yet (source `::`) is
  answered the same way.
- **M.** Left as the circuit's, set: the same circuit serves IA_NA
  and IA_PD (ADR 0104 point 2).
- **The interval rule.** Applied to the link, not refused at commit
  (ADR 0104 point 5): a third of the preferred lifetime, so two
  advertisements in a row can be lost.
- **What ends the prefix.** The session (ADR 0104 point 4). A session
  that only an RS started has no lease to end it, which is why that
  trigger is its own issue.
- **Withdrawal.** One RA with zero lifetimes at the link's delete.
  rfc4861 6.2.5 speaks of a router that stops being one; here the
  router stays and one prefix goes, and the subscriber stays on the
  wire with addresses in it.

## Not covered here

- A Router Solicitation as what starts an IPoE session (next issue).
- The link on the backup member of a group through a switchover: the
  link's RA is gated by the group's state as every RA state is
  (`ra_may_send`), which tests/10 exercises for PPP links; no
  switchover case sends from an Ethernet link yet.
- Scale: one RA state a session, not measured at 100,000.

## Exit

tests/15-dhcpv6-client green with the four SLAAC cases; tests/11 with
the RADIUS-named prefix; the IPoE, DHCPv6, relay, PPPoE and resilience
suites green on the same images, since the pipeline's rule for a
session's end, the IPoE commit and the allocator's IPv4 release
changed; tests/55-scale-mlx5 three consecutive runs.

As built, on VM 124 with bng_srg 1.9: tests/15 26 of 26, tests/11 17
of 17, tests/04 14 of 14, tests/17 11 of 11, tests/14 38 of 38,
tests/16 15 of 15, tests/03 54 of 54, tests/20 19 of 19, tests/07 17
of 17, tests/06 20 of 20; tests/10 35 of 35 and tests/46 28 of 28 on
the build before the allocator fix, which no PPP path reaches.
tests/55-scale-mlx5 whole with `-v waves:50000 -v rate:5000 -v
outstanding:10000`, three consecutive runs, 12 of 12 each.
