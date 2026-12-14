# Research note: a Router Solicitation as what starts an IPoE session

Written before the code, per ADR 0024; the Exit filled in as built.

- Issue: IPv6 by every standard method on every access type (Brandon,
  2026-12-11), second of three: a subscriber that sends no DHCP
- Phase 1 step or work package: none, after v1.0.0
- Feeds ADRs: 0105

## Question

How does a subscriber that configures itself by SLAAC alone get a
session and its prefix, and what ends that session when no lease
does.

## Sources read

- rfc8273 sections 4 and 5; rfc4861 4.1, 4.3, 4.4, 6.1.1, 6.3.7,
  7.2.2 to 7.2.4, 7.3.3 and 10 (the Router Solicitation, the
  Neighbor Solicitation as a reachability probe, MAX_UNICAST_SOLICIT).
- TR-459 R-109, R-110, 4.5.39 and 6.2.2; up-contract.md audit item 7.
- ADR 0104, ADR 0089 (the solicitation's intake limit), ADR 0099 (the
  punt classes), ADR 0034 (the LCP echo offload and its event).
- osvbng at d45fc111: bng_srg's ND node and RA sender, bng_punt's
  `bng-punt-shm-tx`, bng_pppoe's echo process and its event, the
  pipeline's `OnSessionEvent`, the IPoE frontend's admission.

## What the specs require

R1. rfc8273 section 4: the subscriber "sends an RS", and the router
answers with the RA that carries its prefix. Nothing else is asked of
the subscriber.

R2. rfc8273 section 5: the router "never knows when a subscriber stops
using addresses from a prefix, and additional procedures are
required".

R3. rfc4861 7.2.2 and 7.3.3: a reachability probe is a Neighbor
Solicitation unicast to the neighbour; 7.2.4: a node answers a
solicitation for one of its addresses with a solicited Neighbor
Advertisement; 10: MAX_UNICAST_SOLICIT is 3.

R4. rfc4861 6.1.1: a Router Solicitation has hop limit 255 and, from
the unspecified address, no Source Link-Layer Address option; 6.3.7:
a host solicits again until it hears an RA.

## What was there

- The ND node already validates a solicitation, limits it to one a
  subscriber every 3.5 s and hands it to the main thread, and the
  main thread already knows a solicitor that has no session.
- `bng-punt-shm-tx` already takes a frame from another plugin, with a
  class.
- bng_pppoe already runs a keepalive in the dataplane and reports a
  silent peer as an event the pipeline ends a session on.
- A session whose frontend says its link holds it is not ended by its
  last lease (PPP).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RST-1 | On a circuit that punts ND_RS a Router Solicitation from a link-local source with no session admits the subscriber as a DHCP client's first message does and installs a session; the user plane still answers the solicitation and the control plane sends nothing | R1; ADR 0105 points 1, 2 | done | TestARouterSolicitationStartsASessionWithItsPrefixAndAProbe; tests/15 "A Router Solicitation Alone Starts A Session With A Prefix Of Its Own" |
| RST-2 | The session's content is its SLAAC prefix, advertised to the subscriber alone and routed by its link-local, with the solicitation's source as the next hop | R1; ADR 0104; ADR 0105 point 3 | done | TestARouterSolicitationStartsASessionWithItsPrefixAndAProbe; TestIpoeRsSessionIsProbedAndItsSilenceReported; tests/15, the same case |
| RST-3 | No session without a prefix, and none where a member of the group does not advertise the trigger; the attempt's record does not stay | rule 8a, rule 10; ADR 0105 point 3 | done | TestARouterSolicitationStartsNothingWithoutAPrefixOrTheCapability |
| RST-4 | A solicitation whose hop limit is not 255 or whose source is not link-local starts nothing; a second solicitation of an installed session changes nothing | R4; ADR 0105 point 2 | done | TestARouterSolicitationStartsASessionWithItsPrefixAndAProbe |
| RST-5 | The session's entity carries the profile's neighbour probe, and the driver programs it on the subscriber's RA link: nothing for the same entity, one call for a new interval; a probe without a prefix or on a plugin that probes nobody is refused by name | R3; rule 12; ADR 0105 point 4 | done | TestIpoeRsSessionIsProbedAndItsSilenceReported |
| RST-6 | The probe is a Neighbor Solicitation for the subscriber's link-local, unicast to its MAC from the group's link-local and virtual MAC with the Source Link-Layer Address option, every interval; answered, no miss is counted and the session stays | R3 | done | tests/15 "The Session Stays While Its Subscriber Answers The Probe" |
| RST-7 | The configured misses in a row are reported, the report becomes the session's keepalive timeout, and one for a link the driver does not hold is counted and dropped | R2; ADR 0105 point 4 | done | TestIpoeRsSessionIsProbedAndItsSilenceReported; tests/15 "A Subscriber That Stops Answering Loses Its Session And Its Prefix" |
| RST-8 | The session is held by its link: a DHCP lease that joins and leaves keeps it and its prefix, the probe's report ends it with Lost Carrier and frees the prefix, and so does the profile ceasing to serve IPv6 | R2; ADR 0105 point 4 | done | TestAnRsSessionOutlivesALeaseAndEndsWhenItsSubscriberIsSilent; TestAnRsSessionEndsWhenTheProfileStopsServingIPv6; tests/15, the same case |

## Options the spec leaves open, and the choice

- **What ends the session:** the probe, Brandon's choice (ADR 0105).
- **The probe's target:** the subscriber's link-local, the one address
  of its that the router knows without snooping; the addresses it
  forms in the /64 are its own business (rfc8273 section 5).
- **What answers an interval:** a Neighbor Advertisement or a Router
  Solicitation from that MAC. Forwarded traffic does not: the main
  thread does not see it, and the idle timeout is the operator's tool
  for that.
- **Where the copy is made:** on the worker, for every solicitation it
  hands over, with bng_punt deciding by the interface's bit. The
  control plane ignores one whose session exists.
- **A solicitation from the unspecified address:** answered, never a
  session's start.

## A switchover (osvbng #659)

Rule 10's exit test, added 2026-12-14: tests/03-srg-switchover "A
Session A Router Solicitation Started Keeps Its RA Link And Its Probe
Across A Switchover Both Ways". The session, its RA link and its probe
are on both members and only the active one probes (TR-459 R-108). The
group moves to up2 and back while the subscriber answers: the member
that takes over probes with no miss counted, the one that stood down
sends no more, the session outlives three intervals where two misses
end it, the subscriber's solicitation is answered with its own prefix
by each member in turn and its upstream is counted there. The
subscriber heard 11 probes across both moves, all from the group's
link-local and virtual MAC, never more than 5.04 s apart at an
interval of 5 s. Then it fell silent and the probe ended the session
on both members. A member that is backup lets its interval pass
unsent, so the first probe after a move can be one interval late; the
case allows two intervals and the move.

Found by the case's own teardown, which deleted the circuit: a circuit
deleted under a live session left the session established in the
control plane and its RA link in bng_srg on a deleted interface. ADR
0110 is the decision and the fix; tests/03 "A Circuit Removed By A
Commit Takes Its Session With It On Both Members" is its case.

## Not covered here

- Scale: the probes of 100,000 sessions, and a storm of solicitations
  from new MACs against the policer and the pool.
- Per-subscriber punt limits (ADR 0099 point 9).

## Exit

tests/15-dhcpv6-client green with the three cases; the IPoE, DHCPv6
and resilience suites and tests/55-scale-mlx5 three consecutive runs
on the same images.

As built, on VM 124 with bng_punt 1.3 and bng_srg 1.10: tests/15 29
of 29, tests/11 17 of 17, tests/04 14 of 14, tests/16 15 of 15,
tests/17 11 of 11, tests/14 38 of 38, tests/03 54 of 54, tests/20 19
of 19, tests/07 17 of 17, tests/06 20 of 20, tests/10 35 of 35,
tests/46 28 of 28; tests/55-scale-mlx5 whole, three consecutive runs,
12 of 12 each. The subscribers container's own kernel solicited on the
circuit's VLAN and held a session of its own through the suite,
answering the probes.
