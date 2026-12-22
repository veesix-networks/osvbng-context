# Research note: subscribers on a circuit that matches any inner tag (IPoE, PPPoE)

- Issue: osvbng #867
- Phase 1 step or work package: 1.1.0
- Feeds ADRs: [0129](../decisions/0129-one-circuit-holds-every-c-vlan-of-an-s-vlan.md)

## Question

An access node gives each home a C-VLAN of its own on a shared S-VLAN.
One circuit, `any` on the inner tag, is to hold all of them, each home
learned at its login, as v0's `cvlan: any` did. Today the login works
and nothing forwards: the control plane reads the C-VLAN from the
trigger and never tells the user plane. An operator either configures a
circuit a home or cannot run the access network at all.

## Sources read

- TR-101 issue 2: definitions (1:1 VLAN, N:1 VLAN), 2.5, 2.5.1,
  2.5.1.2, 3.1.
- rfc4861 6.2.4, 6.2.5, 6.2.6, 6.3.4, 6.3.7; rfc6085 sections 1 and 3;
  rfc8273 section 4.
- rfc2516 section 4.
- osvbng: the driver (`circuitTags`, `framedInject`, `slaac.go`,
  `handover.go`), the core (`subscriberKey`, `arrivalTags`, `Inject`,
  `Place`), both frontends; osvbng-vpp: `bng_ipoe_input.c`,
  `bng_ipoe_input6.c`, `bng_pppoe_input.c`, `bng_srg_ra.c`,
  `bng_srg_nd.c`, `bng_srg_announce.c`.
- osvbng v0: `internal/ipoe` (`makeSessionKeyV4`, `makeSessionKeyV6`),
  `pkg/southbound/vpp/interfaces.go`.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| AIV-1 | In the 1:1 case "the S-Tag/C-Tag pair must be unique within Access Node": the pair names the access loop, so two homes of one circuit with one MAC are two subscribers | TR-101 2.5.1, 2.5.1.2 | done | internal/cp/pipeline TestOneMacOnTwoLinesIsTwoSubscribers; internal/cp/pppoe TestTwoHostsWithOneMacOnTwoLinesAreTwoLinks; tests/81 "One MAC On Two C-VLANs Is Two Homes" |
| AIV-2 | "At the BNG both S-Tags and C-Tags may be significant": every downstream frame of a home, the control plane's included, carries that home's C-Tag | TR-101 2.5 | done | internal/cp/pipeline TestTheEntityCarriesItsLineOnlyWhereTheCircuitHasMany, TestAnInjectOnACircuitOfManyLinesSaysWhich; internal/dataplane/vpp TestSessionsOfACircuitOfManyLinesHaveTheirOwnTagsAndRA; tests/81 "Every Flow Of Every Home Moves With No Loss", "A PPPoE Home Cleared By The Operator Hears It On Its C-VLAN" |
| AIV-3 | A home is held to its own C-VLAN: a frame with its source address and MAC on another line's C-VLAN is dropped and counted | TR-101 3.7.2, 3.8.3; ADR 0129 point 3 | done | osvbng-vpp bng_line.h, read by bng-ipoe-input, bng-ipoe-input6 and bng-pppoe-input; tests/81-any-inner-vlan "A Home That Sends On Its Neighbour's C-VLAN Is Dropped And Counted" |
| AIV-4 | Unsolicited Router Advertisements reach each home, the timer reset after each to a uniformly distributed value between MinRtrAdvInterval and MaxRtrAdvInterval | rfc4861 6.2.4 | done | internal/dataplane/vpp TestSessionsOfACircuitOfManyLinesHaveTheirOwnTagsAndRA, TestTheLinesOfACircuitFollowItsRA; tests/81 "Every Home Is Advertised To For As Long As It Is Online" |
| AIV-5 | An all-nodes RA at a unicast link-layer address is accepted: a node "MUST NOT drop the packet as a result of the use of this form of address mapping" | rfc6085 section 3 | done | tests/81-any-inner-vlan "Every Home Is Advertised To For As Long As It Is Online" |
| AIV-6 | A router that ceases to advertise SHOULD send a final RA with a Router Lifetime of zero | rfc4861 6.2.5 | done | internal/dataplane/vpp TestTheLinesOfACircuitFollowItsRA |
| AIV-7 | A SESSION_ID with the two Ethernet addresses defines a PPPoE session, so two homes with one MAC never hold one SESSION_ID at a time | rfc2516 section 4 | done | internal/cp/pppoe TestASessionIdIsHeldByOneSessionOfAMac |
| AIV-8 | A user plane that cannot do this refuses nothing silently: the group is refused by name before an address is given | ADR 0129 point 2 | done | internal/cp/pipeline TestALineIsRefusedWhereAMemberCannotHoldIt; internal/dataplane/vpp TestASessionWithoutItsLineIsRefused |
| AIV-9 | A session stored under the key of an earlier release is ended at restore and its addresses freed | ADR 0129 point 7 | done | internal/cp/pipeline TestARestoreWithdrawsASessionStoredWithoutItsLine, TestACircuitThatChangesItsInnerTagEndsItsSessions |
| AIV-10 | A circuit with exact tags keeps its key, its frames and its clocks a packet | ADR 0129 points 1 and 3 | done | internal/cp/pipeline TestACircuitWithExactTagsOrNoneIsAsItWas; tests/81 "A Circuit With Exact Tags, A Single Tag Or None Keeps Its Home" |
| AIV-11 | A group's switchover carries every home of the circuit, each announced on its own C-VLAN | ADR 0129 point 6; TR-459 4.4.6 | done | tests/81-any-inner-vlan "A Switchover Carries Every Home To up2", "A Switchover Back Carries Every Home To up1" |

## Options the spec leaves open, and the choice

**What says a circuit matches any inner tag.** On the user plane the
sub-interface does: VPP holds `inner_vlan_id_any`, so the session
plugins read it when a session is added and set a flag on the session.
No plugin message changes and an exact circuit's session has the flag
clear. In the core it is the circuit's configuration.

**How a home's C-VLAN reaches the plugin.** It already does. Both
plugins take the exact tags on the add and build the downstream header
from them; only the driver refused. So `inner_vlan` on the two session
entities and one function in the driver are the whole of the
downstream half.

**The check.** The session's header is stored as it leaves (Ethernet,
the two tags, the type), so the frame's inner tag and the session's sit
at one offset, 18 octets from the start of each, on lines already
loaded. It is compared under the flag, without the priority bits, which
a home may set.

**Router Advertisements.** Two ways to give each home its own: a timer
on every RA listener of the circuit, or the Ethernet link bng_srg
already has for a SLAAC prefix (ADR 0104). The link is chosen. It is
one subscriber's RA with that subscriber's tags at its MAC, on its own
random timer (6.2.4), gated by its group, answering its solicitations,
and the pass that serves the links is bounded a wake whatever their
number (ADR 0089 point 4). It needs no prefix. So on such a circuit an
IPv6 session is a link with the circuit's RA parameters and never a
listener. What changes in the plugin is the link's key, which gains the
inner tag (AIV-1), and the final RA (AIV-6).

**PPPoE SESSION_ID.** The frontend draws it at random and keeps it
unique for a circuit and MAC, while bng_pppoe finds a session by MAC
and SESSION_ID alone. Two homes with one MAC meet once in 65,534 draws.
On one circuit for a whole S-VLAN duplicate MACs are to be expected
(cloned CPE), so an id a live session of that MAC holds is not drawn.

**The subscriber key.** `<circuit>@<c-vlan>/<client>` (ADR 0129 point
1).

**A frame with no trigger behind it** (an LCP retransmission from the
timer, a PADT, a Terminate-Request after a takeover) names the circuit
only, and the driver took the circuit's tags for it. There the frame
names the line: the arrival rebuilt from the record's tags, which
`framedInject` already prefers.

## v0 behavior and audited defects

v0 looked an IPoE session up by MAC, outer tag and inner tag, and its
sub-interface was created with any inner tag for every subscriber
group, so this shape was its only one. What is not carried over:

- it held nobody to their C-VLAN on the data path;
- its RAs were VPP's per interface, which have no tag to leave with on
  such a sub-interface.

## Oracles and real equipment

- BNG Blaster takes an inner VLAN range on one access interface and one
  outer VLAN, a session an inner VLAN, for IPoE and PPPoE both. It
  counts Router Advertisements and keeps no default router lifetime, so
  the lab counts the RAs of each session past the first lifetime and
  checks the flows with them.
- The operator who reported it ran 3,795 IPoE homes on one circuit with
  a patch of their own against 1.0.0.

## No-lock-in and resilience answers

- A second access protocol: the key, the tag on the record and the
  entity's common part are the core's, so a frontend writes one field.
- A second transport: the arrival's tags are read whatever the parent, so
  a circuit inside a VXLAN terminator is the same case.
- A UP that is not VPP: the contract says the tag, not how it is
  matched.
- Policy: none is chosen here.
- Resilience: every member holds the session with its C-VLAN. A
  switchover announces each encapsulation the group's sessions use, a
  takeover reads the key and the tag from the record, a VPP restart is
  programmed again from the mirror.

## Measured

On one circuit, 4,000 IPoE homes each on its own C-VLAN, on a lab node
(tests/19-reconnect-storm, its last case, and by hand):

| | A C-VLAN a home | One untagged circuit |
| --- | --- | --- |
| login storm, sessions a second | 1,086 | 1,039 and 1,070 |

| Router Advertisements | |
| --- | --- |
| RA interval 60 s | 113 a second, one wake a second of 49,000 clocks |
| the group backup, then active: every line due at once | 4,000 in 151 ms, and again 16 s later (rfc4861 6.2.4, the initial advertisements) |
| the longest wake of the RA process | 237,000 clocks, 0.11 ms at 2.2 GHz |

Forwarding, clocks a packet at saturation on a lab node, main's plugins
and this change's (osvbng-vpp, bng_ipoe and bng_pppoe docs/PERF.md):

| | before | after |
| --- | --- | --- |
| IPoE IPv4 upstream, untagged and two exact tags | 33.6 to 34.3 | 34.1 to 34.3 |
| the same, any inner tag | 33.8 | 35.2 |
| PPPoE IPv4 upstream, two exact tags | 44.1 to 48.9 | 41.2 to 41.3 |
| the same, any inner tag | 44.3 to 45.8 | 42.7 to 43.2 |

The first build of bng_ipoe read 38.6 on circuits with exact tags. The
test was 0.7 of that; the rest was a branch the new code had moved
across a 32 byte boundary, which this Xeon's microcode makes slow. The
plugin is now built with no branch across one.

## Exit

`tests/81-any-inner-vlan` on a pair of user planes, both protocols on
one circuit each; unit tests of the core's key, the frontends, the
driver; `make vpp-perf` on circuits with exact tags before and after.
