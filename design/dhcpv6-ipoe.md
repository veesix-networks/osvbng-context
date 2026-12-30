# DHCPv6, RA and ND for IPoE: the UP's IPv6 half, the dhcpv6 engine and the relay modes

Phase 1 step 6 (design/phase1-ipoe-plan.md) as ADR 0040, ADR 0041
and ADR 0042 decided it and research/dhcpv6-ipoe.md ledgered it
(DH6-1 to DH6-466). One document for the three feature issues that
build it: vbng #202 (part 1, the UP half: bng_srg's ND half,
bng_ipoe's IPv6 half, bng_punt's routed IPv6 egress and ff02::1:2
delivery, contract v0.5, the driver, the RA leaves and the group's
IPv6 gateway), #203 (part 2, the dhcpv6 engine and SERVER mode, the
unified session, the pools, the RADIUS attributes, the IPv6 suites)
and #204 (part 3, RELAY and PROXY with LDRA, kea-dhcp6). Every row
the three close is mapped to code and a test before the code is
written (ADR 0024 step 4); each issue's section was written at full
depth before its code (#202 the UP, #203 the engine and the unified
session, #204 the relay modes and the LDRA). Where this document and
an ADR differ, the ADR governs.

The problem: the UP cannot carry an IPv6 subscriber. bng_ipoe filters,
forwards and counts IPv4 only and its capability says ipv6 false;
bng_srg answers ARP but no NS, sends no RA and refuses an IPv6 gateway
or announce entry; bng_punt has no routed IPv6 egress and no local
delivery for ff02::1:2; the driver refuses a session without an IPv4
address; the CP drops every Solicit because no frontend claims
PROTOCOL_DHCPV6. An operator with IPv6 subscribers cannot run osvbng.

## The pieces

| Piece | Where | Issue | What it adds |
| --- | --- | --- | --- |
| Contract v0.5 | `api/proto/osvbng/up/v1/capability.proto`, `attachment.proto`, `session.proto`, `interfaces.proto`, `sci.proto` | #202 | `Capabilities.ipv6`, `Capabilities.nd_offload`, `AttachmentCircuit.ipv6_ra`, `SubscriberAddressing`'s IPv6 members read, `Srg.gateway_ipv6_addresses` read; `Ipv6RaProfile` and `MulticastRoute` deleted |
| bng_srg's ND half | osvbng-vpp `plugins/bng_srg` (`bng_srg_nd.c`, `bng_srg_ra.c`, `bng_srg_announce.c`) | #202 | the ND node on the circuit's ip6-local arc (RS, NS, NA, RA guard), the RA sender per circuit, the NA responder, the IPv6 announce entries, gateways6, the group's link-local |
| bng_ipoe's IPv6 half | osvbng-vpp `plugins/bng_ipoe` (`bng_ipoe_encap6.c`, `bng_ipoe_input6.c`) | #202 | the session's IPv6 members and API fields, the encap6 DPO node on the /128 and delegated prefix routes, the input6 feature with the FIB source lookup, IPv6 counters, ipv6 true |
| bng_punt | osvbng-vpp `plugins/bng_punt` (`bng_punt_egress.c`, `bng_punt.c`) | #202 | the routed egress chosen by the version nibble, the ff02::1:2 local delivery per IPv6 table |
| The driver | `internal/dataplane/vpp` | #202 | the IPv6 session, the announce entries with the gateway link-local, the circuit's ND enable and RA parameters, the RA listener at the session install, the group's IPv6 gateways, the routed IPv6 inject, the 33:33 mapping, the two capability bits, the IPv6 counters |
| The configuration | `internal/cp/access/yang/osvbng-access.yang`, `internal/cp/ipoe/yang/osvbng-ipoe.yang`, `module.go` | #202 | the group's `gateway-ipv6-address`; the profile's `ipv4` and `ipv6` containers with their `enabled` leaves, the RA leaves and their verifier |
| The reconciler | `internal/cp/access/access.go` | #202 | the RA leaves rendered inline into the circuit entity, the IPv6 gateways into the Srg |
| The dhcpv6 engine | `internal/cp/dhcpv6` | #203, #204 | the codec with the UDP checksum, the server engine per message type and client state, Rapid Commit, Preference 255, the status codes inside the IAs, the Information Refresh Time, the DUID-EN identity; the relay chain parsed and rebuilt, the relay options, the proxy's rewrite (#204) |
| The frontend's IPv6 half | `internal/cp/ipoe` | #203, #204 | PROTOCOL_DHCPV6 claimed, the unified session keyed by circuit and MAC, AAA once, the family drops and the family toggle sweep, the Dhcpv6Evidence arm, the install at the Reply; the relay and proxy rules, the LDRA terminated or nested, the transaction record, the ipv6 container's relay leaves (#204) |
| The pipeline, ipam and RADIUS | `internal/cp/pipeline`, `internal/cp/ipam`, `internal/cp/aaa`, `internal/cp/aaa/radius` | #203, #204 | the IPv6 arms of Binding and AddressRequest, Reinstall, the cached admission, the ipv6 and pd pools with their verifiers, the journal lease's IPv6 arms, the RADIUS IPv6 attributes, the local user's ipv6 leaves; `Grant6` with the upstream arm per IPv6 lease and the interface addresses skipped by the allocator (#204) |
| The reconciler | `internal/cp/netinst/netinst.go` | #204 | DHCPV6 in `punt_protocols` on every uplink of an instance a RELAY or PROXY profile with ipv6 serves, per family |
| The lab | `tests/03-srg-switchover`, `tests/lib/nd-client.py`, `tests/lib/dhcp6-client.py`, `tests/04`, `tests/15`, `tests/17`, `tests/11`, `tests/02`, `tests/12`, `tests/14`, `tests/16`, `tests/kea` | #202 to #204 | the IPv6 cases on the two-UP group with a staged session (#202), the scripted DHCPv6 client and bngblaster dual stack (#203), kea-dhcp6 behind the core, tests/14's IPv6 half, tests/16-dhcpv6-ldra and the NA counter case (#204) |

## Contract v0.5 (ADR 0040 point 11, #202)

Minor and additive except for the two deletions; `make
proto-breaking` stays advisory on the v0 draft and the deletion is
the deliberate one ADR 0027 asks for (nothing reads either message).

- `Capabilities.ipv6 = 19`: the UP forwards, filters and counts IPv6
  for the access technologies it advertises (ADR 0042 point 5). The
  VPP driver sets it when bng_ipoe answers ipv6 true.
- `Capabilities.nd_offload = 20`: the UP sends the RA per circuit and
  answers NS for the gateway addresses it is given (ADR 0041 point
  1). The VPP driver sets it when bng_srg answers na_responder and
  ra_sender true. The ipoe frontend (#203) gates every DHCPv6
  admission on both bits on every member of the circuit's group, as
  the IPoE and `server_cpri` gates do; a non-VPP UP implements IPv6
  by advertising them.
- `AttachmentCircuit.ipv6_ra = 11`, message `Ipv6Ra`: the circuit's
  RA parameters rendered from the ipoe profile's `ipv6` container
  (ADR 0041 point 3). `max_interval_seconds` (MaxRtrAdvInterval),
  `router_lifetime_seconds`, `hop_limit`, `mtu` (0: the circuit's
  IPv6 payload MTU, which the UP knows and the CP does not),
  `managed` and `other` (both true whenever the profile serves IPv6),
  `dns_servers` (RDNSS), `dns_search` (DNSSL names as text; the UP
  encodes them), `prefixes` (a list of `Ipv6RaPrefix`: prefix,
  on_link, autonomous, valid and preferred lifetimes). The prefix
  list exists in the message for the PPPoE SLAAC step (ADR 0041
  point 3); an IPoE circuit never carries one and the VPP driver
  refuses a non-empty list by name until that step (rule 8a, the
  honest refusal). Absent `ipv6_ra` means the circuit sends no RA and
  answers no RS; the ND hygiene of the UP applies to every circuit
  regardless.
- `SubscriberAddressing`: `ipv6_address` is the IA_NA /128,
  `delegated_prefix` the IA_PD prefix with its length,
  `ipv6_next_hop` the client's link-local address, which is the
  delegated prefix's next hop in rfc8987's terms and the unicast RA's
  destination at the install (ADR 0042 point 1); none is a lookup
  key on the UP. A session holds IPv4, IPv6 or both; the driver
  programs what the entity carries.
- `Srg.gateway_ipv6_addresses` is filled from the group's
  `gateway-ipv6-address` leaf-list: the global gateway addresses the
  NA responder answers for (ADR 0041 point 4). The link-local is not
  in the list: the UP derives it from the MAC the circuit speaks from
  and it is identical on every member by construction.
- `Ipv6RaProfile` (Entity kind 4) and `MulticastRoute` (kind 5) are
  deleted and their numbers reserved; `internal/contract/key.go`
  loses the two cases.

Rule 5 check: nothing above names a dataplane handle. The circuit's
RA parameters are per entity, the gateway addresses are the network
instance's, the session's addresses are the subscriber's.

## The UP (#202)

### bng_srg's ND half (ADR 0041)

bng_srg holds the group's state, the virtual MAC and the ARP
responder; the IPv6 half joins it as three pieces on the circuit: the
ND node, the RA sender and the NA entries of the announce. API 1.1,
additive; `bng_srg_capabilities_get_reply` answers `na_responder`
true and gains `ra_sender` true.

#### The gateway's addresses

- The global gateway addresses are `gateways6` beside `gateways4`,
  added and removed with `bng_srg_gateway_add_del` (the message
  already carries a `vl_api_address_t`; the IPv6 refusal goes) and
  listed by `bng_srg_gateway_dump`.
- The link-local is the EUI-64 of the MAC the circuit speaks from
  (rfc4862 5.3, rfc2464 4; ADR 0041 point 4): the group's virtual
  MAC on a grouped port, the port MAC otherwise. An access circuit is
  unnumbered, and VPP's unnumbered binding enables only the ip6
  feature arcs, never the ip6 link: without `ip6_link_enable` the
  circuit has no link-local and no entry in the mfib specials, so
  every multicast RS, NS and RA from the subscriber side dies in
  ip6-input's RPF check (found in the lab, 2026-10-24). The ND enable
  (`bng_srg_nd_enable_disable`) therefore owns the circuit's ip6
  link: it enables it with the group's link-local when the circuit
  is already grouped, else VPP derives the port MAC's, and disables
  it again when ND is turned off (the circuit carries no address of
  its own). A circuit that joins a group afterwards has its
  link-local set to the virtual MAC's EUI-64 with
  `ip6_link_set_local_address` (`bng_srg_add_del` and the refresh
  after a member change) and restored to the port MAC's at the
  group's delete; a grouped circuit whose ND is not enabled is
  skipped, since the ND enable will set it. VPP holds the address in
  the circuit's link-local FIB as a receive entry on every member and
  joins its solicited-node group; nothing else of VPP speaks for it,
  because the ND node below intercepts every ND message on the
  circuit.
- No DAD for either address (DupAddrDetectTransmits 0, rfc4862 5.1;
  rfc9568 6.4.3): VPP runs none for a set link-local, and the global
  address is the loopback's, which the circuit borrows.

#### The ND node (`bng-srg-nd`, the ip6-local arc)

Every ND message a subscriber sends is destined to the UP (all-nodes,
all-routers, a solicited-node group or one of the gateway's
addresses), so it reaches `ip6-local`, and VPP starts the `ip6-local`
feature arc at the head of that node, before its own ICMPv6 dispatch.
The node runs on that arc, enabled per circuit by
`bng_srg_nd_enable_disable` (the driver enables it on every access
circuit it programs, as bng_ipoe's filter is enabled; idempotent;
`bng_srg_nd_dump` lists the enabled circuits for adoption). The
buffer is at the IPv6 header; the Ethernet header and tags are read
through `l2_hdr_offset` and reused for a reply, the ARP responder's
shape (a circuit matching any inner tag has no rewrite of its own).
Context B; the reads are the group fields the main thread writes
under the barrier and the per-circuit ND state; the writes are this
thread's counters.

Per packet, ICMPv6 only (anything else continues down the arc):

| Message | Rule | Section |
| --- | --- | --- |
| any ND type | hop limit 255, code 0, the ICMPv6 checksum valid (`ip6_tcp_udp_icmp_validate_checksum`; the arc runs before ip6-local's own check), the type's minimum length, every option length non-zero; else dropped and counted `invalid` | rfc4861 6.1.1, 7.1.1, 7.1.2, 4.6; DH6-321, DH6-331, DH6-382, DH6-384, DH6-421 |
| RS (133) | with a Source Link-Layer Address option and the unspecified source: dropped (`invalid`). Otherwise handed to the RA sender when the circuit has RA parameters (below); dropped and counted `rs, no ra` when it has none. Never updates any cache (there is none, DH6-365 and DH6-366's SHOULD deviated from, ADR 0041 point 5). Hygiene: the source MAC must be unicast; the rate limit below | 6.1.1, 6.2.6; DH6-302, DH6-303, DH6-331, DH6-332, DH6-362 to DH6-367 |
| RA (134), Redirect (137) | dropped and counted `ra guard`: there is no legitimate second router on a subscriber circuit and no redirect reaches a router (rfc8106 7.2, rfc6104) | DH6-445, DH6-368 (the consistency check has nothing to reconcile), DH6-417 |
| NS (135) | target not multicast (`invalid` otherwise); an unspecified source with a destination that is not a solicited-node group, or with a Source Link-Layer Address option: `invalid`. A source MAC equal to the group's virtual MAC: another member's frame flooded here, dropped and counted `own announcement` (ADR 0037 point 7). Target one of the group's gateway addresses (`gateways6` or the group's link-local) on a grouped circuit: answered when active, dropped and counted `dropped backup` when backup (TR-459 6.2.2). Any other target: dropped and counted `not a gateway`: no proxy ND, a subscriber's address is reached by routing through its session, the session is the entry. On an ungrouped circuit an NS for the circuit's own link-local or for a borrowed address continues down the arc to VPP's responder, which answers from the port MAC, the right identity there | 7.1.1, 7.2.3, 7.2.4, 7.2.8; DH6-312, DH6-313, DH6-382, DH6-383, DH6-389, DH6-390 (deviated, recorded), DH6-391, DH6-392, DH6-408, DH6-289, DH6-292, DH6-293 |
| NA (136) | dropped and counted `na dropped`: received ND never creates or updates an entry on a subscriber circuit (up-contract.md's corollary; rfc9131 6.1.1's router SHOULD deviated from, DH6-228 and DH6-229 recorded n/a); a subscriber's rfc9131 NAs for its new address are the usual case. A source MAC equal to the virtual MAC is counted `own announcement` | 7.2.5, 7.2.6; DH6-228 to DH6-233, DH6-405, DH6-409 |
| ICMPv6 echo and everything else | continues down the arc: echo to the gateway is VPP's (ADR 0041 point 5) and DHCPv6 reaches bng_punt's dhcp6 node | TR-459 R-109, R-110 |

The solicited NA (7.2.4; DH6-393 to DH6-396, DH6-314 to DH6-319):
built in place from the NS. R=1 (the UP is a router), O=1 (the target
is neither anycast nor proxied), the target copied from the NS; a
unicast source: S=1, destination the NS source, Ethernet destination
the NS's source MAC; the unspecified source (a DAD probe for the
gateway, rfc4862 5.4.3 and 5.4.5, the defence): S=0, destination
all-nodes (33:33:00:00:00:01, rfc2464 7); the Target Link-Layer
Address option always, carrying the virtual MAC (MUST for a multicast
NS, SHOULD for a unicast one); the IPv6 source the targeted address
(an address of the interface, 4.4); hop limit 255; the ICMPv6
checksum computed over the pseudo-header (rfc4443 2.3, rfc8200 8.1).
The frame leaves on the port with the received tags from the virtual
MAC, `VNET_BUFFER_F_LOCALLY_ORIGINATED` set. Counted per group per
thread as the ARP replies are (`na_replied`, `na_dropped_backup`),
summed for the dump and the CLI.

An echo from a subscriber's link-local to the gateway's link-local is
answered through the session (osvbng #1043). VPP's echo responder
looks the reply's destination up in the receiving circuit's
link-local table, where fe80::/10 is a glean: it solicited the client,
whose advertisement is dropped as every ND from a subscriber is, so
the reply never left. That was the one recorded limit here until a
CPE's ping of its router's link-local mattered: one whose WAN holds a
link-local alone has no other source to test its default router from,
and pfSense and OPNsense monitor that gateway. bng_ipoe now installs a
/128 for the client's link-local in the circuit's link-local table
with the session's DPO, one entry a session, so the reply leaves with
the session's rewrite. The client's link-local is still held "never
for a lookup" of forwarded traffic (ADR 0042 point 1): the entry is in
no routed table, and the upstream filter does not read it. Two
sessions of one circuit that name the same link-local share nothing:
the first holds the entry. bng_pppoe does the same for a peer's
link-local inside a PPPoE session, where a glean solicits a neighbour
no PPP link has and a WAN with a link-local alone is the usual client.
A request from the subscriber's global
address, or to the global gateway, was always answered through the
session's route.

#### The RA sender (`bng_srg_ra.c`)

Per circuit, programmed by `bng_srg_ra_config`:

| Field | From | Rule |
| --- | --- | --- |
| `max_interval` | `ipv6_ra.max_interval_seconds` | MaxRtrAdvInterval, 4 to 1800 (DH6-337); MinRtrAdvInterval is 0.33 x max when max >= 9 and max otherwise (DH6-338), never a knob |
| `router_lifetime` | `ipv6_ra.router_lifetime_seconds` | zero or max_interval to 9000 (DH6-344); the message's Router Lifetime (DH6-307) |
| `hop_limit` | `ipv6_ra.hop_limit` | Cur Hop Limit (DH6-343), 64 by the profile's default |
| `mtu` | `ipv6_ra.mtu`, 0 for the interface's | the MTU option (DH6-310, DH6-340 inverted: the leaf's zero means the UP fills `vnet_sw_interface_get_mtu(VNET_MTU_IP6)`, the circuit's IPv6 payload MTU) |
| `managed`, `other` | `ipv6_ra` | the M and O flags (DH6-308, DH6-339 inverted by the profile) |
| `dns[8]`, `n_dns` | `ipv6_ra.dns_servers` | one RDNSS option, Length (1 + 2 x n), Lifetime 3 x max_interval (rfc8106 5.1; DH6-437, DH6-438) |
| `dnssl[240]` | `ipv6_ra.dns_search` encoded by the driver | one DNSSL option, rfc1035 3.1 labels never compressed, padded with zero octets to a multiple of 8, Lifetime 3 x max_interval (rfc8106 5.2; DH6-440, DH6-441); the driver's Go test checks the encoding byte for byte |
| (no prefix) | `ipv6_ra.prefixes` must be empty | no Prefix Information option for an IPoE circuit (ADR 0041 point 3; DH6-311's "all its on-link prefixes" has none, DH6-327, DH6-345) |

The message (rfc4861 4.2; DH6-305, DH6-306, DH6-333, DH6-351): type
134, code 0, Cur Hop Limit, M, O, the remaining header bits and Prf
zero (rfc4191 2.2: Router Lifetime 0 forces Prf 00; DH6-446), Router
Lifetime, Reachable Time 0 and Retrans Timer 0 (unspecified, DH6-341,
DH6-342, DH6-371), then the Source Link-Layer Address option always
(DH6-309's omission is for load sharing, there is one MAC; DH6-375),
the MTU option, RDNSS, DNSSL; every option in every RA (DH6-352's
SHOULD for the initial and solicited ones, met for all), the size
under the link MTU (DH6-420, by construction: at most 8 RDNSS and 240
octets of DNSSL). IPv6 source the interface's link-local
(`ip6_link_get_local_address`, which the group set to the virtual
MAC's EUI-64), hop limit 255, destination all-nodes (ff02::1,
33:33:00:00:00:01) or the solicitor; Ethernet source the virtual MAC
on a grouped circuit and the port MAC otherwise. Checksum over the
pseudo-header. Prf and Route Information options are never sent
(rfc4191 4; DH6-447, DH6-448).

The timer (6.2.4; DH6-349, DH6-354 to DH6-357): one process node,
`bng-srg-ra-process`, main thread. It sleeps on its event alone while
there is no RA state and no pending answer. Otherwise it starts one
pass over the RA states a second and sends what is due, in slices
(ADR 0089 point 4, vbng #599): a wake visits at most
`BNG_SRG_RA_VISITS_PER_WAKE` states from where the last wake stopped
and sends at most one vlib frame (256) of RAs, the pending answers to
solicitations first, and a pass or a queue that is not finished
continues 10 ms later. No event starts a pass, so a session's install
or a solicitation never costs a walk of the states, and no state waits
behind a lower pool index for longer than the pass takes. An
unsolicited RA is therefore sent up to a second after it is due, never
before. A circuit's unsolicited timer is reset after every
multicast RA to a uniformly random value in [MinRtrAdvInterval,
MaxRtrAdvInterval]; the first MAX_INITIAL_RTR_ADVERTISEMENTS (3) after
the circuit becomes advertising are at most
MAX_INITIAL_RTR_ADVERT_INTERVAL (16 s) apart. "Becomes advertising"
is: the circuit gains its first listener (below) while its group is
active or it is ungrouped, and the group activates with listeners
present (ADR 0041 point 1: the burst on activation refreshes every
CPE's default router entry). A changed configuration restarts the
burst (DH6-357's MAY). While the circuit's group is backup nothing is
sent and every pending RS is dropped and counted (DH6-354, rfc9568
6.4.2, R-108 as DH6-288); at activation the burst starts.

Listeners (`bng_srg_ra_listener_add_del`, ADR 0041 point 2): the
plugin holds no session list, so the control plane tells it which
circuits have someone to teach: the driver adds a listener for every
IPoE session with IPv6 on the circuit (the client MAC, its link-local,
the exact tags) and removes it at the session's end. A circuit with
no listener sends no unsolicited RA but answers an RS. The add also
sends one unicast RA to the listener at once (the session install's
RA: bngblaster needs an RA after its Reply, and a CPE that Solicited
before any RS gets its router without waiting), built with the
listener's tags; the frame is otherwise the multicast RA. The count
is the mechanism; which sessions count is the control plane's.

The RS (6.2.6; DH6-361 to DH6-364): the ND node validates it and, on
a circuit with RA parameters whose group is active or absent, hands
the buffer to the main thread through a frame queue (a
`bng-srg-rs` node on thread 0, the plugins/CLAUDE.md handoff
pattern) after an intake limit that is one subscriber's (ADR 0089,
vbng #599; DH6-472). Every limit below was the circuit's until then
(64 a second per circuit, four pending unicast answers, the rest
folded into a multicast an inner-any circuit cannot send).

The subscriber of a solicitation (ADR 0089 point 1) is read from the
frame on the worker: the outer and inner tag on a circuit whose
sub-interface matches any inner tag, the source MAC on every other
circuit, and the PPPoE session id with the MAC on a PPP link. The
worker keeps a table of `BNG_SRG_RS_INTAKE_SLOTS` entries per thread,
indexed by a hash of that key with the circuit, each entry the whole
key and the time of the last solicitation it handed over. A
solicitation is handed over when its entry holds another key or a
time at least `BNG_SRG_RS_MIN_INTERVAL` (3.5 s: MIN_DELAY_BETWEEN_RAS
plus MAX_RA_DELAY_TIME) old, and the entry is then written; otherwise
it is dropped and counted `rs limited`. A collision replaces the
entry, so two subscribers never share a budget; the price is that
the limit forgets the one it replaced. The limit is asked before the
checksum, so a flood pays for one validation per 3.5 s. With the
answers 3 s or more apart per subscriber, 6.2.6's floor on RAs to
all-nodes (DH6-363) holds per subscriber and the main thread keeps no
record of a solicitor.

The main-thread node turns a circuit's solicitation into one pending
answer and frees the buffer: the solicitor's MAC and tags, its address
or all-nodes when its source is the unspecified address (rfc6085;
DH6-467, DH6-468), the listener's group when the solicitor is a
listener, and a due time of now plus a random 0 to MAX_RA_DELAY_TIME
(DH6-362). The answers wait in a ring of 10 ms slots that the process
empties in time order; nothing is looked up on the circuit's RA state
until the answer is sent, and a circuit that lost its RA parameters
or whose group went backup by then drops it, counted. The ring holds
at most `BNG_SRG_RA_MAX_PENDING` answers; one more is dropped and
counted `rs dropped, answers pending at the limit`, and the host's
retry is the recovery. A PPPoE or L2TP link's solicitation schedules
the link's own multicast as before (ADR 0041 amendment point 1, ADR
0087 point 24), through the same ring, not before
MIN_DELAY_BETWEEN_RAS plus the random value after the link's last
multicast RA (DH6-470), and a link's add sends one RA, the first of
its initial advertisements (ADR 0089 point 5). Unsolicited multicast
RAs never exceed MinRtrAdvInterval's rate; solicited ones may
(DH6-364).

As built (vbng #599, vbng-vpp #58), where it differs from the
paragraphs above or adds to them: the interval is 3.52 s, the ring's
two ticks added so that the 3 s holds exactly; the count is a
worker's, so a sender whose frames reach W workers is held to W per
interval; a worker hands the main thread its frame's solicitations in
one enqueue, since the frame queue holds 64 elements whatever each
carries and one a solicitation let 64 subscribers fill it; the cap of
16384 is on the circuits' pending answers alone, a link having one at
a time; of the 256 RAs a wake a quarter is kept for unsolicited RAs,
so a storm slows them and never stops them; a pending answer whose
listener's group left the circuit or was deleted is dropped and
counted as backup; an answer that sent nothing (no buffer) is counted
`RS answers not sent`. Measured: osvbng-vpp bng_srg docs/PERF.md, "The
Router Solicitation storm".

Ceasing (6.2.5; DH6-358 to DH6-360): `bng_srg_ra_config` with
`is_add` false, which the driver sends when the circuit loses
`ipv6_ra` or is deleted, and the deletion of an active group for each
of its circuits with RA parameters, send one final multicast RA with
Router Lifetime 0 at once (the section allows one to
MAX_FINAL_RTR_ADVERTISEMENTS) and free the state. A session's end
sends nothing (ADR 0041 point 3: the circuit stays the link's
router); a group going backup sends nothing (silence, not a
withdrawal: the other member is the same router).

Counters per circuit, in `show bng srg ra` and the dump: RAs sent
multicast and unicast, RS answered unicast, RS dropped backup, finals
sent; for the plugin, RS dropped at the pending limit; on the ND
node, RS handed and RS limited.

#### The announce's IPv6 entries (ADR 0037 as ADR 0041 point 6 extends it)

`bng_srg_announce` accepts an IPv6 entry: one unsolicited NA (rfc4861
7.2.6; DH6-403 to DH6-407, DH6-404's content), R=1, S=0, O=1, target
the entry's address, Target Link-Layer Address option the virtual
MAC, IPv6 source the target address, destination all-nodes
(33:33:00:00:00:01), hop limit 255, with the entry's tags from the
virtual MAC. In the same pending vector at the same rate (one frame
per tick per group), dropped at backup, refused while backup, exactly
as the ARP entries. The driver's list carries, per encapsulation of
the group's sessions, every address of `gateway_ipv6_addresses` and
the group's link-local, which the driver derives from the virtual MAC
with the same EUI-64 (one Go test against rfc2464 4 and rfc4291
2.5.1), so the plugin takes what it is given, as for IPv4. Once per
address, not three times with RetransTimer spacing: the address and
the MAC did not change (ADR 0041 point 6; DH6-403's MAY and DH6-406's
delay are the acquisition case). `na_sent` counts them beside
`garp_sent`; `show bng srg` gains the column.

#### The CLI

`bng srg add|del <name> vmac <mac> interface <if>...`, `bng srg
state <name> active|backup`, `bng srg gateway <name> add|del <addr>`,
`bng srg nd <if> enable|disable`, `bng srg ra <if> [del] interval
<s> ...`, `bng srg ra-listener <if> add|del mac <mac> ll <addr>`:
the binapi mirrored so the perf rig can drive the ND node with no
control plane (bng_ipoe's precedent). `show bng srg nd` prints the
per-circuit ND counters, `show bng srg ra` the RA state.

### bng_ipoe's IPv6 half (ADR 0042)

API 1.1, additive. `bng_ipoe_capabilities_get_reply` answers ipv6
true.

#### The session entry

`bng_ipoe_session_t` grows to two cache lines: the first as today
(the rewrite, its length, `client_ip4`, the FIB indices, the circuit,
the port) with the IPv6 FIB index beside the IPv4 one; the second,
cold, holds `client_ip6` (the IA_NA /128), `delegated_prefix` and
`delegated_len`, `client_ll`. Nothing on the data path reads the
second line: the FIB does the matching. `bng_ipoe_session_add`
carries the three IPv6 fields beside `client_ip4` (`::` and length 0
for absent); at least one of the IPv4 address, the IPv6 address and
the delegated prefix is required. The session's IPv6 identity, for
the delete and the dump, is `client_ip6` when present, else the
delegated prefix's first address; a second bihash (24_8, key the
circuit and that address) indexes it on the main thread only. The
IPv4 bihash is unchanged. A dual-stack session is one entry; a family
joining or leaving later is the one add, an upsert on the same index
(bng_ipoe 1.3, ADR 0047), so the family already forwarding never
finds the session absent. Until 1.3 it was a delete and an add, and
#304 found a DHCPv4 RELEASE dropped in that gap. `bng_ipoe_session_del`
takes the three fields and finds the entry by whichever is present.

Routes (ADR 0042 points 1 and 2; rfc8987 R-1, R-2, S-2 as DH6-206,
DH6-207, DH6-212): the /128 host route and the delegated prefix route
at its exact length are FIB entries in the session's VRF's IPv6 table
(`fib_table_find(FIB_PROTOCOL_IP6, vrf_id)`, which `applyVrf` creates
beside the IPv4 table) with the plugin's DPO (`DPO_PROTO_IP6`) and
the session index, added at the add and removed at the delete; both
survive a port link event (they are session state, not interface
state). The DPO type registers `bng-ipoe-encap6` as its IPv6 node.
The uRPF interface the DPO reports is the circuit, for both families.

#### The downstream (`bng-ipoe-encap6`)

ip6-lookup resolves the /128 or the delegated prefix to the DPO and
hands the packet here at the IPv6 header with the session index in
the adjacency slot. The node does ip6-rewrite's duty: a hop limit of
1 or less on a packet the UP did not originate is `ip6-icmp-error`
with Time Exceeded (rfc4443 3.3; rfc8200 8.2's decrement rule);
a packet longer than the circuit's IPv6 MTU is `ip6-icmp-error` with
Packet Too Big carrying the MTU (rfc4443 3.2) and is never fragmented
(rfc8200 5: a router never fragments); else the hop limit is
decremented, the session's rewrite is copied in with the ethertype
patched to 0x86dd (the last two bytes of the IPv4 rewrite, one store)
and the frame leaves on the port. The MTU is a second per-port
vector, `VNET_MTU_IP6`, kept as the IPv4 one is (ADR 0036 point 3).
Per-session tx6 counters per thread.

#### The upstream (`bng-ipoe-input6`, ADR 0042 points 3 and 4)

A feature on `ip6-unicast` ahead of `ip6-lookup`, enabled on the same
call as the IPv4 filter (`bng_ipoe_interface_enable_disable` enables
both arcs). Per packet, in order:

| Source | Rule | Section |
| --- | --- | --- |
| a PPPoE session frame | passed uncounted (bng_pppoe's packet, ADR 0036's record) | - |
| fe80::/10 | passed uncounted when the destination is fe80::/10 or ff00::/8 (DHCPv6 to ff02::1:2, RS to ff02::2, NS to a solicited-node group, echo to the gateway's link-local); dropped and counted `link-local off link` otherwise | rfc4291 2.5.6 |
| :: (unspecified) | passed uncounted when the destination is multicast (a DAD NS); dropped otherwise | rfc4291 2.5.2, rfc4862 5.4.2 |
| ff00::/8 | dropped and counted `multicast source` | rfc4291 2.7 |
| global | `ip6_fib_table_fwding_lookup` in the circuit's IPv6 FIB; the result's load balance has one bucket whose DPO is this plugin's and names a session on this circuit whose MAC is the frame's source MAC: counted rx6, the session's table set for the lookup, passed. A miss, another plugin's DPO (the default route, a core prefix), a session on another circuit or another MAC: dropped and counted `spoofed` | rfc8987 R-3 (DH6-208), TR-459 6.8.1.5, BCP 38 |

One lookup covers the /128 and the delegated prefix at whatever
length each session has (the FIB's own cost, one hash per distinct
prefix length present in the table); nothing is kept in step with the
FIB. The circuit's IPv6 FIB is its unnumbered lender's VRF, which is
the session's VRF (the driver moves a borrowing circuit into its
lender's tables); a session in another VRF than its circuit's never
matches and is a configuration the CP does not produce. The source
MAC is read through `l2_hdr_offset` as the IPv4 node reads it.
Per-session rx6 counters per thread.

#### The dump, the counters and the CLI

`bng_ipoe_session_details` gains `client_ip6`, `delegated_prefix`,
`client_ll` and the rx6 and tx6 packet and byte counters; `show
bng_ipoe sessions` prints the IPv6 members and both families'
counters; the CLI's `bng_ipoe session` takes `client-ip6`,
`delegated-prefix` and `link-local` for the perf rig and the lab's
staged session.

### bng_punt (ADR 0040 point 11, ADR 0042 point 4)

- The routed egress (`bng-punt-egress`, shm version 2 unchanged):
  the payload's version nibble chooses `FIB_PROTOCOL_IP6` and
  `ip6-lookup` for 6, `FIB_PROTOCOL_IP4` and `ip4-lookup` for 4; a
  table the dataplane does not hold in that family is counted and
  dropped as today. No new descriptor flag.
- The ff02::1:2 delivery: VPP's IPv6 mfib tables carry local paths
  for ff02::1, ff02::2, ff02::16 and ff02::1:ff00::/104 and nothing
  else; a Solicit to All_DHCP_Relay_Agents_and_Servers on a circuit
  dies in the mfib before `ip6-local`. Enabling the DHCPV6 punt on an
  interface adds `ff02::1:2/128` with a local path and
  `MFIB_ENTRY_FLAG_ACCEPT_ALL_ITF` to the IPv6 mfib of the
  interface's table (`ip6_mfib_table_get_index_for_sw_if_index`),
  refcounted per table and removed by the last disable, the twin of
  `bng_punt_dhcp_bcast_route` with its own mfib source. The uplink
  side of #204 (a server's Relay-reply to the gateway) is unicast and
  needs nothing.

### The driver (`internal/dataplane/vpp`)

- `Capabilities()`: `Ipv6` when bng_ipoe answered ipv6 true;
  `NdOffload` when bng_srg answered na_responder and ra_sender true
  (`querySrgCapabilities` joins the plugin queries at attach;
  `SrgCapabilities` carries the three booleans).
- `applyIpoeSession`: a session with no IPv4 address is accepted when
  it has an IPv6 address or a delegated prefix; a session with IPv6
  members on a UP whose bng_ipoe says ipv6 false is refused by name;
  `ipoeDetail` and `ipoeSess` carry `IPv6`, `DelegatedPrefix` and
  `LinkLocal`; `ipoeKey` is the circuit plus both addresses (the
  plugin's identity: IPv4, IPv6, or the delegated prefix's first
  address); adoption keys the orphans the same way and `takeOrphan`
  matches an orphan on the circuit with either address, so a changed
  shape is replaced. After the add, when the entity carries an IPv6
  member and the client's link-local, `SrgRaListenerAddDel(add)` with
  the session's tags; the teardown removes the listener before the
  session. A listener call refused because the circuit has no RA
  parameters is logged, not an error: the session forwards and the
  CPE's RS is answered once the profile gains ipv6.
- `reconcileCircuit`: `SrgNdEnableDisable(true)` on every circuit
  (adopted from `bng_srg_nd_dump`, programmed on the delta as the
  IPoE filter is); `SrgRaConfig` from `AttachmentCircuit.ipv6_ra`
  when present, re-applied when the rendered parameters change
  (kept in the registry's circuit as `RA *raParams`), removed with
  `is_add` false when the field goes or the circuit is torn down.
  `dns_search` is encoded here (rfc8106 5.2, rfc1035 3.1) with a
  byte-for-byte test; a non-empty `prefixes` is refused by name.
- `applySrg`: `GatewayIpv6Addresses` are added to the plugin beside
  the IPv4 ones (`SrgGatewayAddDel` takes any address), reconciled in
  place, adopted from `SrgGateways`; the registry's `gateways` holds
  both families as text.
- `announceEntries`: per encapsulation, every IPv4 gateway, every
  IPv6 gateway and the group's link-local (`linkLocalOf(vmac)`:
  fe80:: with the EUI-64 of the MAC, the universal/local bit
  inverted, rfc4291 2.5.1 and rfc2464 4; one test), sorted as today.
  The `srg announced` line counts entries.
- `routedInject` accepts a version-6 payload (the family is the
  nibble's, ADR 0040 point 11); `buildEthernet` maps an IPv6
  multicast destination (ff00::/8) to 33:33 plus the low four octets
  of the address (rfc2464 7) and refuses an IPv6 payload shorter
  than 40 octets.
- `SessionCounters` for `ipoe_session` fills the IPv6 fields from
  the dump's rx6 and tx6 counters (RAD-80 folds both families).
- The mock dataplane advertises `Ipv6` and `NdOffload` beside IPoE
  and the server CPRi; it records what a test stages.

Rule 5 at the edge: the listener and the RA parameters are keyed by
the circuit's `sw_if_index` inside the driver and never leave it; the
session's IPv6 identity in the plugin is the circuit's handle plus
the subscriber's address, as the IPv4 one is.

## The configuration (#202; ADR 0040 point 3, ADR 0041 point 3)

### The group (osvbng-access)

`gateway-ipv6-address`, a leaf-list of `vt:ipv6-address` beside
`gateway-ipv4-address`: the global gateway addresses the group
answers NS for while active (TR-459 6.2.2, R-110; ADR 0041 point 4),
projected into `Srg.gateway_ipv6_addresses`. The verifier
(`gateway-address`, the IPv4 one's twin) requires each to be an
address of a LOOPBACK under network-instances. The link-local has no
leaf.

### The ipoe profile (osvbng-ipoe 0.5.0)

Two containers beside the profile's `config`, in the OpenConfig
`config`/`state` shape the loader enforces (YM-11 keeps containers
out of `config`, YM-14 refuses presence containers), each with an
`enabled` leaf (default false) as the family enable of ADR 0040 point
3. The profile's own `config` keeps `name`, `description` and `mode`.

- `ipv4`: the DHCPv4 leaves as they are today, moved under
  `ipv4/config` (`enabled`, `address-model`, `lease-time`,
  `renewal-time`, `rebinding-time`, `lease-grace`, `offer-timeout`,
  `decline-hold`, `domain-name`, `server`, `max-hops`,
  `transaction-timeout`, `option-82-circuit-id`,
  `option-82-remote-id`, `client-lease`); `address-model` is no longer
  mandatory in the schema (that would force it on an IPv6-only
  profile), the verifier `ipoe-families` requires it when `ipv4` is
  enabled; every lab and rig configuration follows in the same PR.
- `ipv6`: the RA leaves under `ipv6/config` (#202) and the DHCPv6
  server leaves (#203): `server-duid` (1 to 128 octets, the DUID-EN
  identifier, required when the family is enabled, which the
  `ipoe-families` verifier holds), `preferred-lifetime` (default
  3600) and `valid-lifetime` (default 7200) in seconds, optional
  `renewal-time` and `rebinding-time` (unset means 0.5 and 0.8 of the
  preferred lifetime; the `dhcpv6-timers` verifier holds preferred at
  or below valid and T1 before T2 before preferred), `rapid-commit`
  (default true), `offer-timeout` (default 10) and `decline-hold`
  (default 600) with the DHCPv4 leaves' reasoning; the DNS lists are
  the RA's `dns-server` and `dns-search`. The pools are the
  subscriber profile's (`ipv6-pool`, `pd-pool`, osvbng-ipam). #204 adds
  `server`, `transaction-timeout`, `remote-id`, `subscriber-id`,
  `client-link-layer-address` and `client-lease` (the relay leaves,
  "RELAY and PROXY with the LDRA" below).
  - `ra-interval` (MaxRtrAdvInterval): uint16 4..1800, default 600
    (rfc4861 6.2.1, DH6-337).
  - `router-lifetime`: uint16 0..9000, unset means 3 x ra-interval
    (DH6-344); the verifier `ipv6-ra` refuses a set value below
    ra-interval unless zero.
  - `hop-limit`: uint8, default 64 (DH6-343; rfc8200 8.1's reference
    value).
  - `mtu`: uint32 1280..65535, unset means the circuit's IPv6 payload
    MTU, filled by the UP (DH6-310, DH6-376).
  - `dns-server`: leaf-list of `vt:ipv6-address`, ordered-by user,
    at most 8 (RDNSS; shared with DHCPv6's DNS_SERVERS at #203 so the
    two cannot disagree, DH6-443's ordering being the CPE's).
  - `dns-search`: leaf-list of domain names (DNSSL; at most 240
    octets encoded, the verifier checks), shared with DOMAIN_LIST at
    #203.
- `mode` stays at the profile level: one mode for both families (ADR
  0040 point 1).
- The verifier `ipoe-families` refuses a profile with neither family
  enabled (ADR 0040 point 3). `dhcpv4-mode` and `dhcpv4-timers` read
  their leaves under `ipv4/config` and skip a disabled family.
- A circuit whose profile has `ipv4` disabled refuses DHCPv4 with the
  counter `refused: ipoe profile <name> serves no ipv4`.

M=1 and O=1 are not leaves: they are set whenever the profile's
`ipv6` is enabled (rfc7084 WAA-6 and WPD-4, DH6-459 and DH6-464; ADR
0041 point 3).

### Impact classes

A change under a profile's `ipv6` container is hitless: the circuit
entity is re-rendered and the UP re-applies the RA parameters in
place (the initial burst restarts, DH6-357); the DHCPv6 leaves reach
new exchanges and renewals. Clearing a family's `enabled` leaf or
removing its container ends that family's arms on the profile's live
sessions at the commit (the frontend's sweep, "The frontend" below)
and leaves the other family forwarding; classified hitless because
the effect is the one the operator named, stated in the leaf's
description. The group's `gateway-ipv6-address` is hitless (the
responder's list changes in place).

### The reconciler

`access.go` reads the ipoe profiles and the circuits' `ipoe-profile`
binding by path (netinst's pattern: the ipoe package cannot be
imported) and renders a circuit bound to a profile with `ipv6` into
`AttachmentCircuit.ipv6_ra` with the profile's leaves, the unset ones
at their defaults above, `managed` and `other` true, no prefixes; the
group's `gateway-ipv6-address` into `Srg.gateway_ipv6_addresses`. A
circuit bound to a profile without `ipv6`, or to none, renders no
`ipv6_ra`.

## The frontend's IPv6 half (#203, #204; ADR 0040)

The #203 parts are at full depth; #204's section lands with its code.

### The dhcpv6 engine (`internal/cp/dhcpv6`, #203)

A stdlib-only package in the dhcpv4 package's shape: the wire format
and the server's decision per message type, frontend-neutral. It takes
a Delivery and the pipeline's Allocator and returns a Result; it names
no circuit shape, no Ethernet frame and no session, so the pppoe
frontend drives it in-band later (rfc5072) and #204's relay rules sit
beside it. Every branch cites rfc9915 from the corpus; the choices are
ADR 0040 points 4 to 7.

#### The codec (`dhcpv6.go`)

- `Parse(frame)` walks the punted frame as dhcpv4.Parse does: the
  Ethernet header with up to two tags, the IPv6 header (version 6,
  next header UDP, no extension headers), UDP to port 547 (7.2; DH6-1,
  DH6-219), the UDP checksum verified over the pseudo-header and a zero
  checksum refused (rfc8200 8.1), then msg-type and the 3-octet
  transaction-id (8). The Message keeps the source address and MAC
  (the reply's destination, 18.3.10; the unified key's MAC), the
  destination address (the unicast rule of 16, DH6-222) and the ports.
  The relay header of #204 is parsed by the same walk (9).
- Options (21.1), each read where its message may carry it and skipped
  by length otherwise (16; DH6-28): the two identifiers as opaque DUIDs
  (11; DH6-8), IA_NA and IA_PD as lists in order with their IA Address
  and IA Prefix options and the status inside each (21.4, 21.6, 21.21,
  21.22; DH6-151), IA_TA seen and ignored (21.5; DH6-225), ORO,
  Preference, Elapsed Time, Relay Message (#204), Authentication and
  Server Unicast skipped (21.11, 21.12; DH6-160), Status Code, Rapid
  Commit, User Class and Vendor Class as text evidence, Interface-Id,
  Remote-Id, Subscriber-Id and Client Link-Layer Address at the relay
  level (#204), Reconfigure Accept recorded and never acted on, DNS
  Recursive Name Server and Domain Search List (rfc3646), the Client
  FQDN's name as hostname evidence, SOL_MAX_RT and INF_MAX_RT as
  requested codes. The lifetimes and T1 and T2 a client puts in its
  IAs are parsed and ignored (DH6-152, DH6-155, DH6-167, DH6-168). A
  truncated option fails the parse; the frontend counts it.
- `Build` renders an Advertise or Reply: msg-type, the client's
  transaction-id (DH6-31), the Server Identifier, the Client
  Identifier when the client sent one (18.3; DH6-90), then the
  engine's options in order. The encoders cover the IAs with T1, T2
  and their encapsulated address or prefix options or a Status Code
  inside the IA, the top-level Status Code with a UTF-8 message never
  NUL-terminated (21.13; DH6-161), Preference, Rapid Commit, the two
  DNS options (rfc3646 3 and 4, the search list as rfc1035 3.1 labels
  never compressed, rfc9915 10; DH6-7, DH6-177, DH6-178) and the
  Information Refresh Time (21.23). SOL_MAX_RT and INF_MAX_RT are not
  sent (a MAY, no leaf; DH6-171, DH6-172 recorded as not sent).
- `Datagram` wraps a message in UDP and IPv6 for the IP-up inject: the
  UDP checksum over the pseudo-header, hop limit 64, destination the
  client's source address, ports 547 to 546 (7.2; DH6-130, DH6-219,
  DH6-220). The source is `Delivery.ReplySource`: the group's
  link-local for a link-local destination, the address the circuit's
  Router Advertisements come from, and the circuit's IPv6 gateway
  (the unnumbered loopback's address) for a leased address (ADR 0145)
  and on a port in no group. It was the global gateway for every
  reply, as DH4-12's twin, until osvbng #1041: a CPE's firewall may
  accept DHCPv6 from fe80::/10 alone (MikroTik's default rule), and
  such a client was given nothing. The UP builds the Ethernet header
  from the client MAC and its own identity (#202's routed inject).
- `DUID` renders the server identity: DUID-EN, type 2, enterprise
  66471, the profile's `server-duid` as the identifier (11.3; ADR 0040
  point 4; DH6-9, DH6-10, DH6-12). The frontend caches it per profile.

#### The engine (`server.go`)

`Server.Handle(now, req, m, d, alloc)` answers one client message
against the Address stage's bindings and one circuit's Delivery; it
holds no state (the binding is the server's "binding for that client",
the frontend owns the session). The Delivery carries the server DUID,
the preferred and valid lifetimes, the renewal and rebinding times
(zero means the 0.5 and 0.8 fractions), `rapid-commit`, the offer and
decline holds, the DNS servers and search list shared with the RA, and
the gateway the reply is sourced from.

Validation first (16.x; the frontend drops and counts by reason): a
message to a unicast destination (DH6-222); an unknown type (DH6-30);
an Advertise, Reply, Reconfigure or Relay-reply arriving from the
subscriber side (DH6-33, DH6-41, DH6-42, DH6-44); a Solicit, Confirm or
Rebind carrying a Server Identifier or lacking a Client Identifier
(DH6-32, DH6-35, DH6-37); a Request, Renew, Release or Decline lacking
either identifier or naming another server's DUID (DH6-34, DH6-36,
DH6-38, DH6-39); an Information-request carrying an IA or a foreign
Server Identifier (DH6-43). Preference 255 rides every Advertise as a
mechanism constant (21.8; ADR 0040 point 5; DH6-55, DH6-126). Every
Reply with addressing sets the same T1 and T2 on every IA (18.1,
18.3.2; DH6-48, DH6-104) with T1 at or before T2 (DH6-154) and
preferred at or below valid (DH6-156, DH6-169), never infinity by
default (7.7; DH6-4).

| Message | Rule | Section, rows |
| --- | --- | --- |
| Solicit | the profile refuses the family: discarded silently (18.3.1; DH6-95). Each IA_NA and IA_PD is reserved through Offer6 with the client's hint honoured when free (DH6-128); a second IA of a type, or a type the key has no pool for, gets NoAddrsAvail or NoPrefixAvail inside the IA (DH6-129). Rapid Commit in the Solicit and on the profile: the IAs are bound, the Reply carries the Rapid Commit option and the session is installed (18.3.1, 21.14; DH6-47, DH6-97, DH6-162); else an Advertise with the reservations held for `offer-timeout`, nothing committed (DH6-96, DH6-125). The DNS options when the ORO asks (18.3.9; DH6-92, DH6-127) | 18.3.1, 18.3.9 |
| Request | the key's reserved or bound IAs are bound with fresh lifetimes (DH6-99); an IA_NA address outside the key's pool gets NotOnLink (DH6-100); a prefix the client names that is not the reservation is replaced by ours (DH6-103); exhaustion answers the status inside the IA (DH6-101, DH6-102); a repeated Request is regenerated, never cached (DH6-106); the session is installed at the Reply (TR-459's delayed shape, ADR 0040 point 6) | 18.3.2 |
| Confirm | every address is tested against the key's IA_NA pool prefix and its bound address: all pass, Success; any fails, NotOnLink; no pool to test against or no addresses, no Reply (DH6-107, DH6-108, DH6-109) | 18.3.3 |
| Renew | the bound IAs are extended with new lifetimes (DH6-110); an IA the key holds no arm for gets NoBinding (DH6-112, the ADR's choice); an arm the server ended is answered with lifetimes 0 for its address or prefix (18.3.4, ADR 0040 point 6; DH6-111) | 18.3.4 |
| Rebind | a bound key is extended as a Renew (DH6-114); with no binding, an address or prefix inside the key's pools and free is bound through admission when the profile allows Rapid Commit (DH6-117, DH6-118: the hitless return after a CP failover with a lost lease), one outside the pools is answered with lifetimes 0 (DH6-116), one held by another client gets NoAddrsAvail or NoPrefixAvail, and with Rapid Commit off the IA gets NoBinding (DH6-117) | 18.3.5 |
| Release | the named arms are freed; the Reply carries Success at the top level and NoBinding inside any IA the key did not hold (DH6-121, DH6-122); the frontend narrows the session to what remains or ends it with User Request | 18.3.7 |
| Decline | the declined addresses are withheld for `decline-hold` and the IA_NA arm freed (DH6-123); an IA_PD in a Decline is ignored (DH6-69); the Reply is Success with NoBinding per unknown IA (DH6-124); the session is narrowed or ends with User Error | 18.3.8 |
| Information-request | answered with the Server Identifier, the Client Identifier when present, the DNS options requested and the Information Refresh Time when requested, 86400 and never below 600 (21.23; DH6-120, DH6-170); no admission, the circuit is the identity | 18.3.6 |

The reply size stays well under the 1280 octet IPv6 minimum MTU by
construction (one address, one prefix, at most 8 DNS servers and 240
octets of search list; rfc8200 5, DH6-91). The client's DAD before
use (DH6-81) is why the install at the Reply costs nothing: the UP
admits the address from the install and the first packet arrives a
second later.

### The frontend (`internal/cp/ipoe`, #203)

- `Protocols()` claims PROTOCOL_DHCPV6 beside PROTOCOL_DHCPV4;
  HandleFrame dispatches on the trigger's protocol. The Delivery
  carries both families: the DHCPv4 leaves as today and, from the
  profile's `ipv6` container, the dhcpv6 Delivery above plus the
  circuit's IPv6 gateway (the unnumbered interface's first
  `ipv6-address`). A family the profile does not enable drops that
  family's frame with the counter `refused: ipoe profile <name> serves
  no ipv4` or `no ipv6` (ADR 0040 point 3); a profile serving IPv6 on
  a circuit whose unnumbered interface has no IPv6 address refuses by
  that name (rule 8a).
- The subscriber key is the circuit plus the client MAC for both
  families (ADR 0040 point 2): chaddr for DHCPv4, the frame's source
  MAC for DHCPv6. The DHCPv4 client identity (option 61 else chaddr)
  and the DUID are the lease arms' identities, carried on the lease
  record and never in the key. The one visible change to IPv4: a
  client whose option 61 differs from its chaddr keys by its chaddr
  now, which no suite distinguishes.
- The gate (ADR 0040 point 11, amended 2026-11-10): a DHCPv6
  admission needs IPoE, `ipv6` and `nd_offload` on every associated
  member of the circuit's group, as the IPoE and `server_cpri` gates
  do; a member that is not associated is skipped and catches up from
  its full sync when it returns (research/srg-admission-with-a-member-
  absent.md, SGA-1 to SGA-6; the mapping is in
  access-handover-and-srg.md "Admission with a member away").
- Admission once per establishment: a Solicit, Request or Rebind on a
  key whose session is not installed admits through Admit; the core
  caches the AuthResult on the in-flight admission, so a retransmitted
  Solicit, the Request that follows an Advertise and the other
  family's first message while the attempt is in flight send no second
  Access-Request (ADR 0040 point 2's "AAA runs once", which also stops
  a retransmitting DHCPv4 client from re-querying RADIUS at every
  DISCOVER). A family joining an installed session reads the
  addressing decisions the context captured at Commit
  (`FrameContext.Admitted`) and runs no AAA at all.
- The install at the Reply (Commit): the IPv6 members ride the binding
  into `SubscriberAddressing` (the IA_NA address, the delegated prefix)
  and the client's link-local, learned from the Solicit's source, rides
  the `Dhcpv6Evidence` arm into `ipv6_next_hop`; the driver turns them
  into the plugin's session and the RA listener (#202). A family
  joining an installed session re-asserts the same entity with the new
  member, which the driver applies as the one add (ADR 0047).
- The `Dhcpv6Evidence` arm on the session context sits beside the
  protocol oneof, because a dual-stack IPoE session carries DHCPv4 and
  DHCPv6 evidence together: the profile, the DUID (hex), the IAIDs of
  the IA_NA and the IA_PD, the link-local, the Client FQDN's name, the
  Vendor Class. The osvbng-ipoe module shows it as the `dhcpv6`
  container of the subscriber's state.
- Endings: Release and Decline free the named arms and call
  `Reinstall` with User Request or User Error; a DHCPv4 RELEASE frees
  the IPv4 arm the same way. The session narrows to the families it
  still holds, or ends through the one routine when none remains (the
  session ends with its last family's lease, ADR 0040 point 2).
  Ending sends nothing on the wire for DHCPv6 (a Reconfigure needs
  RKAP, not implemented).
- The family toggle while sessions live: the frontend subscribes to
  the bus's config.committed and, after every generation, walks its
  installed sessions; a bound arm whose family the circuit's profile
  no longer serves (the `enabled` leaf cleared, the container removed,
  the circuit rebound to a profile without the family) is freed and
  the session narrowed or ended with Admin Reset, counted
  `family ended: ipv4` or `ipv6`. The other family's forwarding never
  pauses. The change is classified hitless: nothing drops that the
  operator did not name, and the leaf's description says so. Enabling
  a family changes nothing on live sessions; the next Solicit or
  DISCOVER is served (the RA starts through the access reconciler,
  #202).
- The verifier `ipoe-punt`: a circuit bound to a profile that serves a
  family lists that family's protocol in `punt-protocol`, since a
  profile the UP never punts for admits nobody and the refusal belongs
  at commit (rule 8a).

### The pipeline, ipam and RADIUS (#203)

- `Binding` gains two arms beside the IPv4 fields: `NA` and `PD`, each
  a `Lease6` (the address or the prefix, the pool, the IAID, the DUID,
  bound, the preferred and valid instants, release, T1 and T2, and the
  upstream DUID and instants for #204), plus `DNS6`. `AddressRequest`
  gains the IPv6 decisions the Authenticate stage made: a static IA_NA
  address, an IPv6 pool, a static delegated prefix, a PD pool, IPv6
  DNS servers. `AuthResult` gains the same fields.
- The Allocator interface gains `Offer6` (reserve the IAs a client
  asked for, with hints and the exact-match flag of the Rebind case;
  the result says per IA whether it was reserved, has no pool, is
  exhausted, is held by another client or lies outside the pool),
  `Bind6`, `Decline6`, `OnLink6` (the Confirm test) and `ReleaseArm`
  (one family's arm freed, the rest kept); `Release` stays the whole
  key's release the one routine calls; `Expire` frees arms by their
  own release instants and reports what remains.
- The core: `FrameContext.Reinstall(key, cause)` re-asserts the
  session entity from the binding the allocator now holds, or ends the
  session through the one routine when no bound arm remains; `Tick`
  takes an expired arm the same way (Lost Carrier when the session
  ends); `Admitted(key)` hands a frontend the installed session's
  captured addressing decisions; `Sessions(accessProtocol)` lists a
  frontend's installed sessions by key and circuit for the family
  sweep. Commit applies the frontend's fill on an installed session
  too, rewriting the context record when the evidence changed, and
  refreshes the context's addresses from the binding. The in-flight
  admission caches the AuthResult. The install fills the entity's IPv6
  members from the binding's bound arms; the context records
  `ipv6_address` and `delegated_prefix` beside `ipv4_address` for the
  accounting stop. Nothing in the core names a protocol: the arch test
  `pipeline core imports no protocol package` holds the rule (rule 6).
- osvbng-ipam 0.4.0: `ipv6-pools/ipv6-pool` (name, description,
  network-instance, prefix, resilience-group, active-policy,
  backup-policy) allocating /128s sequentially from the prefix's first
  interface identifier, skipping the subnet-router anycast and the
  reserved identifiers of rfc5453 (13.1; DH6-17); `pd-pools/pd-pool`
  (the same leaves plus `delegated-length`) allocating prefixes at
  that length sequentially; the subscriber profile's `ipv6-pool` and
  `pd-pool` leafrefs; the `ipv6-lease` state container with the IA_NA
  and IA_PD arms. Sequential allocation is the ADR's choice against
  rfc9915 13.1's SHOULD NOT (DH6-16, recorded: a BNG lease, not a
  host's privacy address, and the pool is the operator's). A static
  IPv6 address or prefix is served inside the selected pool, or
  standalone when another of the key's pools names the instance, and
  refused when nothing does. Verifiers: `ipv6-pool-range` (a
  delegated-length longer than the prefix, no overlap between pools of
  one instance, no interface address inside an ipv6-pool),
  `pool-resilience-group` extended to both kinds, `pool-instances` (a
  subscriber profile's pools share one network instance, the
  session's). The group binding and the SrgPrefix projection take both
  kinds; the Restore of the lease record replays both arms. The pools
  carry no DNS: DHCPv6's DNS_SERVERS and DOMAIN_LIST are the profile's
  `dns-server` and `dns-search`, the RA's lists, overridden by RADIUS
  or the local user (the ADR's parenthetical listed DNS on the pool;
  #202's design made the profile the shared source so the RA and
  DHCPv6 cannot disagree, recorded for Brandon).
- The journal `Lease` gains `ia_na`, `ia_pd` (a `Lease6` message each:
  the address or prefix, pool, IAID, DUID, status, the five instants,
  the upstream DUID and instants) and `dns6_servers`; `address` may be
  empty for a v6-only key.
- RADIUS (`accept.go`): Framed-IPv6-Address and a /128
  Framed-IPv6-Prefix as the static IA_NA address (a shorter
  Framed-IPv6-Prefix is a framed route), Delegated-IPv6-Prefix as the
  static delegated prefix, Stateful-IPv6-Address-Pool and, when it is
  absent, Framed-IPv6-Pool as the IPv6 pool, Delegated-IPv6-Prefix-Pool
  as the PD pool, DNS-Server-IPv6-Address in the order received
  (rfc3162 2.3, 2.6; rfc4818 3; rfc6911 3.1 to 3.6; RAD-72 to RAD-74);
  a pool name the configuration lacks is a reject by name. Accounting
  carries Framed-IPv6-Address, Framed-IPv6-Prefix (the /128) and
  Delegated-IPv6-Prefix from the context. The local user gains
  `ipv6-address`, `ipv6-pool`, `delegated-prefix`, `pd-pool` and
  `ipv6-dns-server`, the local forms of the same attributes.

### RELAY and PROXY with the LDRA (#204; ADR 0040 points 8 to 11)

The shape is design/dhcpv4-relay-and-proxy.md's, family by family:
the frontend branches once on the profile's mode, the client-to-server
rules run in `relay6`, the server-to-client rules in `upstream6`, the
transaction record is Redis state keyed by what the server's reply
carries, the lease record gains the upstream arm per IPv6 lease and
the engine, the stages and the core are unchanged for every mode
(rule 6; the arch test). What DHCPv6 adds over DHCPv4 is the relay
chain: a message may arrive wrapped in one or more Relay-forwards
(an access node's LDRA, rfc6221) and the reply must travel back
through the same levels (rfc9915 19.3), so the codec parses and
rebuilds the chain and every mode says what it does with it.

#### The codec's relay half (`internal/cp/dhcpv6/relay.go`)

- `Message` gains `Relays []Relay`, outermost first. `ParseMessage`
  unwraps a Relay-forward or Relay-reply level by level (9: msg-type,
  hop-count, link-address, peer-address, then the options; 21.10 the
  Relay Message) and keeps each level as a `Relay`: `HopCount`,
  `LinkAddress`, `PeerAddress`, the relay-level options the design
  reads (`InterfaceID` 21.18, `RemoteID` rfc4649 with its enterprise
  number, `SubscriberID` rfc4580, `ClientLinkLayer` rfc6939), the
  level's other options verbatim (`Extra`, so a level is rebuilt
  without re-encoding what the sender put there) and the encapsulated
  bytes (`Message`). The Message's `Type`, `XID` and client-level
  fields are the innermost message's; `Raw` stays the bytes as
  received at the outermost level, which is what a relay forwards
  whole (19.1.2, DH6-263) and a server records (19.3). A relay level
  without a Relay Message option is malformed (9.1, 9.2: MUST), as is
  a chain deeper than HOP_COUNT_LIMIT plus one levels (7.6).
- The four relay options are read at the relay level only and never
  from a client message: 21.18 says Interface-Id "MUST NOT appear in
  any message except a Relay-forward or Relay-reply", rfc6939 6 has
  the server "silently ignore" option 79 anywhere but a Relay-forward
  (DH6-164, DH6-184), and rfc4649 and rfc4580 define their options as
  relay options (DH6-187, DH6-190). The client-level reader skips them
  by length.
- `RelayForward(hop, link, peer, inner, options...)` renders a
  Relay-forward (9.1) with the Relay Message first; `RelayReply(level,
  inner, echo)` renders a Relay-reply whose hop-count, link-address
  and peer-address are the level's (9.2: copied from the Relay-forward,
  DH6-6) with the Interface-Id echoed when `echo` says so and the
  Relay Message the inner bytes; `WrapReply(relays, inner)` applies it
  innermost first to a whole chain (19.3, figure 10; DH6-148, DH6-265)
  so a reply to a client behind two relays is a Relay-reply inside a
  Relay-reply. The options a relay adds at its level are rendered by
  `RemoteIDOption(enterprise, id)` (rfc4649 3: enterprise-number then
  the opaque remote-id), `Option(OptSubscriberID, text)` (rfc4580 2)
  and `ClientLinkLayerOption(mac)` (rfc6939 4: link-layer type 1 for
  Ethernet, rfc826, then the address).
- `Rewrite(raw, top, ia)` is the proxy's edit of a server's Advertise
  or Reply (ADR 0040 point 10): a walk of the top-level options with a
  function per option that replaces, drops or keeps it, and a function
  per IA that rewrites T1, T2 and the lifetimes inside every IA
  Address and IA Prefix (21.4, 21.6, 21.21, 21.22); the msg-type, the
  transaction-id and every other option pass through untouched (16.10
  holds at the client: the transaction-id and the Client Identifier
  are the client's own).
- `Datagram` is unchanged; a Relay-reply toward an LDRA is sourced
  from the group's link-local (below) and goes 547 to 547 (7.2:
  relays listen on 547; DH6-147).

#### The configuration (osvbng-ipoe 0.7.0, #204)

The `ipv6` container gains the relay leaves beside the DHCPv6 server
leaves of #203, the twins of the `ipv4` container's with the family's
own types:

| Leaf | Type | Rule |
| --- | --- | --- |
| `server` | leaf-list `vt:ipv6-address`, ordered-by user | the upstream DHCPv6 servers, reached through the UP in the circuit's network instance; every forwarded message goes to every one (ADR 0039 point 5 carried over). Unicast only: rfc9915 19's default of All_DHCP_Servers (ff05::1:3, hop limit 8; DH6-135, DH6-136, DH6-262) applies when a relay "has not been explicitly configured", and the verifier makes the configuration mandatory under RELAY and PROXY, so the case cannot arise; a multicast destination would also need a multicast route toward the core the UP does not hold. Recorded, not built. The server's subnet must contain the group's IPv6 gateway or list it under `relay.ip-addresses` (Kea selects by link-address), which the description states and nothing verifies, as the v4 leaf's does |
| `transaction-timeout` | uint32 seconds, 1..max, default 10 | how long a forwarded message's record waits for a Relay-reply; the v4 leaf's reasoning |
| `remote-id`, `subscriber-id` | string formats | rfc4649's Remote-ID (option 37, enterprise number 66471, the rendered text as the opaque remote-id) and rfc4580's Subscriber-ID (option 38, NVT ASCII), each inserted at our relay level only when its format is set (ADR 0040 point 8; DH6-187, DH6-188, DH6-190, DH6-191); the option 82 variables (`$circuit$`, `$port$`, `$svlan$`, `$cvlan$`, `$mac-address$`), the same verifier |
| `client-link-layer-address` | boolean, default true | rfc6939's Client Link-Layer Address (option 79) at our level when the received message is a client's own (19.1.1 SHOULD, rfc6939 5: first-hop relays, never on a Relay-forward we nest; DH6-182, DH6-183, DH6-224); its value is the frame's source MAC, a fact, not operator identity, so on by default (ADR 0040 point 8) |
| `client-lease` | uint32 seconds, 60..max, no default | PROXY only: the client's valid lifetime, capped at the upstream's remaining valid lifetime (ADR 0040 point 10); the verifier requires it under PROXY and refuses it elsewhere |

The verifier `dhcpv6-mode` mirrors `dhcpv4-mode` for the ipv6
container of a profile with ipv6 enabled: a RELAY or PROXY profile
names at least one server and a SERVER profile none; `client-lease`
present under PROXY and absent otherwise; the formats expand to known
variables only. `dhcpv6-timers` is unchanged: T1 and T2 are measured
against `preferred-lifetime`, which under PROXY is the client's
preferred lifetime before the cap. `mode` stays the profile's, one
mode for both families (ADR 0040 point 1); the circuit's `untrusted`
leaf is rfc6221 6.1.2's trust for DHCPv6 as it is rfc3046 2.1's for
DHCPv4 (ADR 0040 point 9). Every leaf is hitless: a session captures
its mode at admission and the lease record's upstream arm says which
mode bound it.

The netinst reconciler puts `DHCPV6` in `punt_protocols` on every
uplink of an instance in which some circuit is bound to a RELAY or
PROXY profile whose ipv6 is enabled, beside `DHCPV4` for one whose
ipv4 is (per family, where step 5 set DHCPV4 for any relaying profile;
TR-459 R-55, R-56 per network instance, DH6-280, DH6-281). bng_punt's
dhcp6 node already punts UDP 546 and 547 on an enabled interface, so
a server's Relay-reply to the gateway arrives with the uplink as its
receive interface and is punted as a `core_interface` arrival, the
DHCPv4 shape (ADR 0040 point 11).

#### The group's link-local for the Relay-reply (DH6-254, DH6-257)

An LDRA intercepts on its network-facing interface only a datagram
from a link-local source to a link-local destination on UDP 547
(rfc6221 6.2), and copies the Relay-reply's source MAC and IPv6 source
into the frame the client sees, so a Relay-reply toward an LDRA on a
grouped port is sourced from the group's link-local, the EUI-64 of the
virtual MAC (ADR 0041 point 4, rfc4291 2.5.1, rfc2464 4; the same
derivation the driver's `linkLocalOf` applies for the announce), and
leaves from the virtual MAC on the active member. The frontend derives
it from the running tree: the circuit's port, the resilience group
whose member lists that port, its `virtual-mac`; the Delivery carries
it as `GatewayLinkLocal`. A circuit whose port is in no group has no
MAC the CP can name (the port MAC is the UP's), so a Relay-forward on
it is dropped and counted `relay dropped: no link-local source, port
<port> is in no resilience group` (rule 8a); the operator link-local
leaf on the group of ADR 0041 point 4 stays the deferred remedy. A
bare client message (no LDRA) is answered from that same link-local
when its source is link-local, under every mode, and from the
gateway's global address on a port in no group (osvbng #1041,
`Delivery.ReplySource`).

#### Client to server (`relay6`)

In this order, each step counted when it drops:

1. **The chain and the trust (rfc6221 6.1.2, rfc9915 16.13, 16.14,
   19.1.2, 7.6; DH6-253, DH6-259, DH6-266, DH6-141).** `Parse` has
   unwrapped the chain. An Advertise, Reply, Reconfigure or
   Relay-reply at the innermost level is a server message from the
   client side and is dropped (`Validate`). A Relay-forward on an
   untrusted circuit is dropped: rfc6221 6.1.2 makes an untrusted
   client-facing port discard any Relay-forward, and the BNG applies
   the rule where the access node did not (ADR 0040 point 9); a
   trusted circuit accepts any depth. Under RELAY and PROXY a chain
   whose outermost hop-count is at or above HOP_COUNT_LIMIT (8) is
   dropped (19.1.2: the relay rule); under SERVER the server
   terminates whatever the parser accepted (9 levels at most). A bare
   client message is always accepted (TR-459 assumes an LDRA, rfc9915
   does not; the lab's clients without `ldra` are bare).
2. **Validation (16.x; DH6-32 to DH6-44, DH6-223).** `Validate` runs
   on the innermost message with the mode: a unicast client message
   is dropped (16; a relay "SHOULD NOT accept unicast messages from
   clients", DH6-223), with one exception under RELAY (ADR 0145): a
   Request, Renew, Release or Decline addressed to one of the
   circuit's own servers, which the user plane hands over instead of
   routing (DH6-473), is forwarded as a multicast one is, since
   dropped it reaches nobody and a Release would leave the session
   until its lease ends. Its peer-address is the datagram's source,
   the leased address, and the session's next hop stays the
   link-local it was bound with. Inside a PPP session the same message
   is taken from a source that is not the peer's link-local and
   relayed with the link's peer as the peer-address. The identifiers per message type as SERVER
   checks them, except that under RELAY a Server Identifier that is
   not ours is forwarded, not dropped (19.1.1: a relay forwards "a
   recognized message type for which it is not the intended target";
   the server is the upstream), while under PROXY it must be ours (the
   proxy is the server toward the client, ADR 0040 point 10) and a
   foreign one is dropped and counted.
3. **The key and the evidence (TR-459 6.8.1.5, rfc6221 6.1; DH6-249,
   DH6-242, DH6-165, DH6-189).** The subscriber key is the circuit
   plus the frame's source MAC (ADR 0040 point 2), the client's MAC
   behind an LDRA (rfc6221 6.1 copies it). The Authenticate stage's
   evidence comes from the relay level closest to the client (the
   innermost `Relay`; rfc6939 6 and Kea's RELAY_GET_FIRST read the
   same level): its Interface-Id as `CircuitID` and the remote-id
   field of its Remote-ID as `RemoteID`, each as text when printable
   and as hex otherwise, opaque and matched exactly (21.18, rfc4649
   5, rfc6221 5.3.2: never parsed), so `$circuit-id$` and
   `$remote-id$` name a v6-only subscriber behind an LDRA as option 82
   names a DHCPv4 one (DH4-21); the Client FQDN stays the hostname.
   A bare Solicit carries no line id and `$remote-id$` yields the
   empty-username refusal, by design (the #203 note). The
   Subscriber-ID is forwarded and not read: no username variable
   names it.
4. **Admission (DH4-53's twin; ADR 0040 points 2, 7 and 11).** A
   Solicit, Request or Rebind on a key with no installed session admits
   through Admit, once per establishment, the DHCPv4 family's DISCOVER
   admission reused by the IPv6 family and vice versa; a refused
   subscriber never reaches a server. Every member of the circuit's
   group must advertise IPoE, `server_cpri`, `ipv6` and `nd_offload`.
   An IPv6 address, prefix or pool on the AuthResult is counted
   `framed address ignored under relay` and never applied nor sent
   upstream as a hint (ADR 0040 point 7, DH4-63's twin).
5. **The proxy's local answers (ADR 0040 point 10; DH4-58's twin).**
   Under PROXY a Renew or Rebind for a key whose IPv6 arms are bound
   and whose upstream T1 has not passed is answered by the server
   engine from the lease record with the capped lifetimes (below) and
   nothing goes upstream; after T1 it is forwarded (step 7) and the
   Reply refreshes the binding. When the key's previous renewal
   transaction timed out unanswered (the upstream stopped answering),
   the retransmitted Renew or Rebind is answered locally as well as
   forwarded: the capped lifetimes shrink with the upstream lease's
   remaining time, and once the remaining valid lifetime is at or
   below the proxy's floor of 30 seconds (a mechanism constant: REN_
   TIMEOUT is 10 s and one retransmission doubles it, so a shorter
   lease could not be renewed before it ended) the arm is answered
   with lifetimes 0 and freed, so the client Solicits anew (18.2.10.1,
   18.3.4), never NoBinding and never UnspecFail. An Information-
   request is answered locally under PROXY (18.3.6: the circuit is the
   identity) and forwarded under RELAY (DH6-137); a Confirm is
   forwarded under both (the proxy holds no pool to test the link
   against, 18.3.3).
6. **The proxy's identifier (ADR 0040 point 10; DH4-56's twin).** The
   client names the proxy's DUID (the profile's DUID-EN) in Request,
   Renew, Release and Decline; before the forward the Server
   Identifier is rewritten to the upstream's DUID: for a Request the
   server that advertised the requested address or prefix (the
   transaction's offers, address or prefix to DUID), for the others
   the lease record's upstream arm (`Lease6.UpstreamDUID`). A Request
   for an address no upstream advertised is dropped and the attempt
   abandoned. Solicit, Confirm, Rebind and Information-request carry
   no Server Identifier and need no rewrite.
7. **The transaction (DH4-35, DH4-59's twins).** Before the forward
   the record is written to Redis, keyed by the gateway, the datagram's
   source address and the inner transaction-id (`osvbng:<shard>:dhcp6tx:
   <gateway>:<peer>:<xid>`), with a key index and the TTL
   `transaction-timeout`: the subscriber key, the circuit and its
   arrival (for the reply's inject), the mode, the client MAC and DUID,
   the client's link-local (the datagram's source for a bare message,
   the innermost level's peer-address behind an LDRA, rfc6221 6.1:
   the `ipv6_next_hop` the install needs), the message type forwarded
   (a Release's or Decline's Reply grants nothing), whether the
   arrival was a Relay-forward chain (the reply is unwrapped one level
   and sent to 547), the servers forwarded to, the Admission the Commit
   needs, the proxy's offers. The key is what the Relay-reply carries
   back unchanged: our level's link-address and peer-address (9.2) and
   the inner message's transaction-id; the client MAC is not in a
   Relay-reply (rfc6939 6: a server need not return option 79), so
   ADR 0040 point 8's "(the gateway, the client MAC, the inner
   transaction-id)" is realised with the peer-address in the MAC's
   place, which is the field rfc9915 19.3 itself has the server record
   for the return path, and the reply's Client Identifier is checked
   against the record's DUID (a mismatch is dropped and counted: two
   clients behind one real LDRA sharing a peer-address and a
   transaction-id). Live state (ADR 0031 point 3): its loss costs one
   client retransmission. Every message a server answers gets a
   record, Release and Decline included (18.3.7, 18.3.8: both draw a
   Reply, unlike DHCPv4's).
8. **The forward (19.1, 19.1.1, 19.1.2, 21.10, 21.18; DH6-5,
   DH6-138 to DH6-140, DH6-142, DH6-143, DH6-149, DH6-260, DH6-261,
   DH6-263; TR-459 R-45, R-50, R-55; DH6-272, DH6-277, DH6-280).** Our
   Relay-forward: hop-count 0 for a client message (19.1.1), the
   received outermost hop-count plus one for a Relay-forward (19.1.2);
   link-address the group's IPv6 gateway, the circuit's unnumbered
   loopback's global address in the subscriber's network instance
   (19.1.1: a GUA "from a prefix assigned to the link"; 19.1.2 for a
   Relay-forward from a link-local source: a GUA "assigned to the
   interface on which the message was received"; ADR 0040 point 8),
   or the unspecified address when the received Relay-forward's source
   is itself a GUA or ULA (19.1.2's first branch: a real relay behind
   the access port, whose own link-address selects the subnet);
   peer-address the datagram's source (19.1); the Relay Message the
   received message exactly as received, the client's bytes or the
   whole LDRA chain (19.1.2, 19.4: "MUST NOT change anything in the
   message being encapsulated"); Interface-Id always, the portable
   circuit id (19.1.1's MUST, since one gateway fronts many circuits;
   21.18: opaque, stable, the operator's name identical on every
   member); Remote-ID and Subscriber-ID when their formats are set;
   the Client Link-Layer Address when the leaf is true and the
   received message is a client's own (rfc6939 5). No RSOO (rfc6422 is
   not implemented: nothing of ours is RSOO-enabled; DH6-192 to
   DH6-195 recorded). A Relay-forward whose UDP payload would exceed
   1232 octets (the 1280 octet IPv6 minimum MTU less the headers;
   rfc6221 5.3.1's rule for a relay nesting a header, DH6-240; the
   core MTU is the UP's to know and 1280 is what every link carries)
   is dropped and logged. One datagram per configured server, every
   time: IPv6 source the gateway, destination the server, UDP 547 to
   547, routed by the UP in the circuit's network instance through
   `FrameContext.Route` (the payload at the IPv6 header, the family
   from the version nibble, #202's routed inject); never back on the
   circuit. Per server a forward counter.
9. **Endings on the way up (18.3.7, 18.3.8; DH6-121, DH6-123; TR-459
   4.5.35).** A Release is forwarded, then the named arms freed and
   the session narrowed or ended with User Request; a Decline
   forwarded, the IA_NA arm freed and the session narrowed or ended
   with User Error (the upstream withholds the address; the CP's
   allocator holds nothing of it). The upstream's Reply to either is
   relayed down when it arrives (step 5 below).

#### Server to client (`upstream6`)

1. **Addressing and the record (9.2, 16.14, 19.2; DH6-6, DH6-146,
   DH6-264; DH4-38's twin).** The core arrival must be a Relay-reply
   (a bare Advertise or Reply from the core side is addressed to no
   relay: dropped and counted); its outermost link-address must be one
   of our gateways (any unnumbered interface's IPv6 address in the
   running tree), else dropped, the datagram's destination standing in
   when the link-address is zero (19.1.2 had us set it so for a chain
   from a global source; the server copies the zero back and answers
   the forward's source, 9.2 and 18.3.10); then the record by that
   gateway, the outermost peer-address and the inner message's
   transaction-id,
   else counted as a reply for an unknown transaction (late, or lost at
   a failover); the inner Client Identifier must be the record's DUID.
   Everything after runs under the key's serialization. The relay
   processes the Relay-reply whatever the inner message is (19.2).
2. **Counters.** Per server (the datagram's source) a reply counter
   and the instant of the last reply; a server that answered nothing
   within the timeout is counted when the key's next transaction
   replaces the record.
3. **Advertise (18.2.9, ADR 0040 point 10; ADR 0039 point 10's twin).**
   `Grant6` records every IA_NA address and IA_PD prefix the Advertise
   carries without a status (with its lifetimes, the server's DUID and
   T1) as the key's offered arms until the transaction's timeout; an IA
   with a status alone is not recorded. Under PROXY the offers are
   recorded (address or prefix to the upstream's DUID) and the message
   rewritten (the Server Identifier ours, Preference 255 as ADR 0040
   point 5's mechanism constant, the lifetimes capped and T1, T2 the
   fractions of the capped preferred lifetime); then relayed, every
   Advertise, so the subscriber selects by the offered address.
4. **Reply with an IA granted (18.3.1 with Rapid Commit, 18.3.2,
   18.3.4, 18.3.5; TR-459 4.5.6.1 step 15; DH6-99, DH6-110, DH6-114;
   DH4-54, DH4-59's twins).** `Grant6` records what the upstream
   granted per arm: the address or prefix, the IAID, the client DUID,
   the preferred and valid lifetimes as instants, T1 (else half the
   preferred lifetime) and T2 (else 0.8 of it) as the upstream's
   `UpstreamRenewalAt`, the upstream's DUID; `Bind6` then binds the
   arms with the client's instants: under RELAY the upstream's
   lifetimes and timers unchanged (19.2: "MUST NOT modify the
   message"), under PROXY the capped client lease (valid the
   `client-lease` capped at the upstream's remaining valid lifetime,
   preferred the profile's `preferred-lifetime` capped at the client
   valid lifetime and at the upstream's remaining preferred lifetime,
   T1 and T2 the point 5 fractions of the client's preferred lifetime)
   with the release instant the valid lifetime's end. `FrameContext.
   Commit` installs the session with the Admission the record carried
   and the `Dhcpv6Evidence` arm (the profile, the DUID, the IAIDs, the
   record's link-local as the next hop, the Client FQDN and Vendor
   Class of the forwarded message), or re-asserts a bound client's
   session on a renewal; then the Reply is relayed, under RELAY
   unchanged and under PROXY rewritten as the Advertise is. An IA
   carrying a status is not granted; an arm the upstream answers with
   lifetimes 0 (18.3.4: the server ended the lease) is freed and the
   session narrowed or ended with Lost Service after the Reply is
   relayed (research/radius.md's cause map; DH4-60's twin); a Reply
   granting nothing to a key holding nothing abandons the attempt.
5. **Reply to a Release, Decline, Confirm or Information-request
   (18.3.3, 18.3.6 to 18.3.8).** Relayed (under PROXY with the
   identifier rewritten to ours), the record ended, nothing granted:
   the arms a Release or Decline named were freed on the way up.
6. **Delivery (19.2, 19.3, 7.2; rfc6221 6.2; DH6-144, DH6-145,
   DH6-147, DH6-254, DH6-257; DH4-39's twin).** One level is unwrapped
   (our own) and the Relay Message's content sent to the record's
   circuit through its active member with the record's client MAC
   (rfc6221 6.2: the LDRA forwards by the destination MAC or the
   Interface-Id): a Relay-reply for the LDRA chain from the group's
   link-local to our level's peer-address, UDP 547 to 547; a bare
   Advertise or Reply to the client from the gateway's global address
   to the peer-address, 547 to 546. Under RELAY the content is not
   modified (19.2); under PROXY the inner Advertise or Reply was
   rewritten and the LDRA's Relay-reply levels around it are rebuilt
   from their parsed levels with their options verbatim (`Extra`), the
   proxy being the server toward the client (ADR 0040 point 10).

#### The LDRA under SERVER (rfc6221; ADR 0040 point 9)

A Relay-forward chain on a trusted circuit whose profile says SERVER is
terminated: the zero link-address of every level is ignored for link
selection and the link is the circuit's (rfc6221 4, rfc9915 13.1;
DH6-234, DH6-15); the innermost message is validated and served by the
engine exactly as a bare one, keyed by the frame's source MAC (the
client's), with the evidence of step 3; the Advertise or Reply is
wrapped by `WrapReply` in one Relay-reply per level, innermost first
(19.3; DH6-93, DH6-148, DH6-265: through the same relays in reverse
order), each with hop-count, link-address and peer-address copied from
its Relay-forward (9.2) and the Interface-Id echoed when the level
carried one (21.18's MUST, rfc6221 5.2 and 5.3.2: the LDRA forwards on
the interface it names; DH6-131, DH6-164, DH6-237, DH6-239) and nothing
else of the level's (rfc4649 5, rfc4580 4: no requirement to return
them), and sent to the datagram's source address (18.3.10, DH6-131:
"the address in the source address field of the IP datagram", which
is the client's link-local under bngblaster's LDRA and the LDRA's own
under a real one; both work because the reply goes to the source,
never to the peer-address) from the group's link-local, UDP 547 to
547, with the frame toward the source MAC. The proxy's local answers
(client-to-server step 5) take the same path. The server's own counters
gain `dhcpv6 relay-reply` beside `dhcpv6 reply`.

#### Restore and failover

Each IPv6 lease record carries its upstream arm (`Lease6`: the
upstream's DUID, its valid lifetime's end, its T1 and, new at #204, its
preferred lifetime's end, `upstream_preferred_until`), so `Restore`
rebuilds a proxied binding and a relayed lease with their instants, a
renewal after a CP restart is answered locally (before T1) or forwarded
(after it) with the right identifier from the same record, and the
Release or Decline that follows carries the upstream's DUID (v0's
D6-25 cannot recur). A transaction in flight is Redis state: after a
failover the Relay-reply finds no record, is dropped and counted, and
the client retransmits (18.2.x). A UP switchover changes nothing: the
link-address, the IP source and the proxy's DUID are the group's, the
link-local is the virtual MAC's on every member, the lease is the CP's,
the record names no member, and the Relay-reply follows the gateway's
advertisement to the new active member (ADR 0038) after the announce
(ADR 0037, the NA of ADR 0041 point 6).

#### The group's gateway inside the pool prefix

Kea's Relay-reply to the gateway needs a route to the active member,
which the group's advertised prefixes give it (ADR 0038): for IPv4 the
gateway 10.1.1.1 lies inside the `homes` pool 10.1.1.0/24 that rides
the group and Kea's pool is a range inside the same /24. For IPv6 the
same shape needs the gateway inside an `ipv6-pool` that rides the
group, which #203's `ipv6-pool-range` verifier refused ("no interface
address inside an ipv6-pool", so the sequential allocator could not
hand the gateway to a subscriber). #204 makes the allocator skip the
addresses the running tree's interfaces hold in the pool's instance,
as the IPv4 pool's range keeps the gateway out of it, and the verifier
drops that one refusal (the overlap and length rules stay). ADR 0040's
consequences already assume it ("the gateway /128 must be routable
from it (the group's v6 SrgPrefix over the core)").

#### Counters

Added to the frontend's `Counters()` map (the state leaves fill at
step 7): `dhcpv6 relay forward <server>`, `dhcpv6 relay reply
<server>`, `dhcpv6 relay timeout <server>`, `dhcpv6 relay last reply
<server>`, `dhcpv6 relay dropped: <reason>` per rule, `dhcpv6 relay
options inserted`, `dhcpv6 relay-forward too large`, `framed address
ignored under relay`, `dhcpv6 reply for an unknown transaction`,
`dhcpv6 relayed <advertise|reply>`, `dhcpv6 relay-reply` (the
termination's), `dhcpv6 proxy answered locally`, `dhcpv6 proxy retired:
upstream silent`.

#### The lab (#204)

The Kea image (`tests/kea`) installs `isc-kea-dhcp6-server` beside
the DHCPv4 server; the entrypoint starts each daemon whose
configuration is mounted (`/etc/kea/kea-dhcp4.conf`,
`/etc/kea/kea-dhcp6.conf`), after the listening interface carries an
address of the family it needs, and the server DUID is pinned by
`server-id` (DUID-EN, enterprise 1, "kea1" and "kea2") so the suites
know the upstream's identifier; `store-extended-info` writes the
relay-info of every level (hop, link, peer, options) into the lease's
user context, the oracle for the link-address and options 18, 37, 38
and 79 as the v4 rig reads option 82; `debuglevel` 55 prints the
Relay-forward levels (DHCP6_QUERY_DATA). The lease file
`/var/lib/kea/kea-leases6.csv` is the oracle for what the upstream
granted and saw of a renewal (the note's Kea section).

##### tests/14-dhcp-relay-proxy's IPv6 half

The topology gains IPv6 as tests/03's did: the loopback ci-lo0 holds
`2001:db8:1::1/64` and the group lists it as its IPv6 gateway, the
member loopbacks hold /128s and the core routes them, the uplinks and
the core's links are numbered, the iBGP sessions carry ipv6 unicast
with the per-member next-hop policy (the handoff's gotcha), the
subscribers' network holds the blaster's IPv6 side, the Kea links
carry `2001:db8:fe:4::/64` and `:5::/64` and each Kea host defaults
through the core. The pools `homes6` (2001:db8:1::/64, the gateway
inside it) and `homes-pd` (2001:db8:100::/40, length 56) ride the
group as its v6 SrgPrefixes; Kea's subnet6 is 2001:db8:1::/64 with
kea1's pool ::100 to ::14f and kea2's ::150 to ::19f, their pd-pools
2001:db8:100::/41 and 2001:db8:180::/41 at length 56, `relay.
ip-addresses` the gateway, `authoritative false`, `valid-lifetime`
180, `preferred-lifetime` 120, `renew-timer` 60. The three profiles
gain `ipv6` containers (server-duid, the servers, `client-lease` 60
and `preferred-lifetime` 60 under PROXY, `remote-id` and
`subscriber-id` formats on the insert profile), every circuit punts
DHCPV6, bngblaster runs dual stack with `ldra` off (the bare shape;
tests/16 has the LDRA) and the scripted DHCPv6 client drives the
cases blaster cannot.

| Case | Proves |
| --- | --- |
| Relayed And Proxied Dual-Stack Sessions Come Online Through up1 | DH6-272, DH6-277, DH6-280, DH6-281, DH6-5, DH6-138, DH6-139; every Solicit and Request to both servers, the session installed with Kea's address and prefix, never the CP's |
| Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79 | DH6-139, DH6-140, DH6-224, DH6-182, DH6-183: the lease's relay-info hop 0 with link 2001:db8:1::1, option 18 the circuit id, option 79 type 1 and the client MAC |
| Our Remote-Id And Subscriber-Id Are Inserted From Portable Variables | DH6-187, DH6-188, DH6-190, DH6-191: the insert circuit's lease carries option 37 with enterprise 66471 and option 38 |
| Proxied IPv6 Sessions Hold Our DUID And The Capped Client Lease | ADR 0040 point 10: the scripted client on its own proxied circuit (a MAC policy: a bare Solicit carries no line id for `$circuit-id$`) asks for the IA_NA alone (every Advertise is passed through and the scripted client takes the first, which may be kea2's with NoPrefixAvail; bngblaster's proxied session holds the delegated prefix in the online case) and sees the profile's DUID-EN and Preference 255 in the Advertise and the DUID in the Reply, valid 60, preferred 60, T1 15, T2 45 (the profile's renewal-time and rebinding-time); the relayed client sees kea's DUID |
| A Proxied IPv6 Renewal Before The Upstream's T1 Is Answered Locally | ADR 0040 point 10: no RENEW reaches Kea, the lifetimes capped at the upstream's remaining ones |
| A Proxied IPv6 Renewal After The Upstream's T1 Reaches Kea | ADR 0040 point 10: Kea logs the RENEW, the Reply refreshes the binding under our DUID |
| A Framed-IPv6-Address From The Local User Is Counted And Kea's Kept | ADR 0040 point 7: a LOCAL user with `ipv6-address` on its own circuit, so the count is deterministic (a RADIUS attribute rides the dual-stack session's one admission, whichever family triggers it) |
| Switchover To up2 Keeps Every Relayed And Proxied Session And Renewals Follow | ADR 0040 point 8, rule 10: sessions-flapped 0, a Relay-reply arrives through up2 |
| Switchover Back To up1 | the same |
| A Relay-Reply To A Forward Sent Before A Switchover Is Delivered Through The New Active Member | rule 10, "Restore and failover" (osvbng #657): both servers paused, a relayed client's Solicit forwarded through up1 and held, the group moved to up2 and the core's best path with it, the servers resumed: the Advertise is punted through up2 alone and the client, which sends once, hears it; the session's Renew held the same way across the move back to up1 |
| The CP Restarted Mid-Lease Serves The Next Proxied IPv6 Renewal From The Record | the upstream arm restored |
| With kea1 Paused A New IPv6 Session Comes Up Through kea2 And NoPrefixAvail Is Relayed Inside The IA | DH6-135 (the list), DH6-129 at the upstream: kea2 has no pd-pool, so its Advertise carries NoPrefixAvail inside the IA_PD beside the IA_NA's address, relayed unchanged under kea2's DUID; the Request for the address alone installs the session; kea1's silence is counted |
| An IPv6 Release Reaches Kea And The Arms End | DH6-121, 18.3.7: Kea logs the RELEASE, its Reply is relayed, the v6-only scripted session ends |
| An IPv6 Decline Reaches Kea | DH6-123, 18.3.8: forwarded under PROXY with the upstream's identifier restored, Kea logs the DECLINE |

##### tests/16-dhcpv6-ldra

v0 suite 26 on tests/14's topology (its clab file, a second suite on
one topology): the CP configuration binds four circuits to a SERVER
profile with the CP's pools, a RELAY profile, a PROXY profile (both
toward the two Kea servers) and an untrusted circuit; bngblaster runs
with `ldra` true and `access-line` true, so every DHCPv6 message
arrives in a Relay-forward from the client's link-local with
link-address ::, peer-address the client's link-local, Interface-Id
and Remote-Id (the note's bngblaster section), one N:1 circuit per
mode; the scripted client gains `--relay` (hop count, link-address,
peer-address, Interface-Id, Remote-Id, the relay's source address, a
nesting depth) and parses the Relay-reply it gets back, level by
level.

| Case | Proves |
| --- | --- |
| LDRA Sessions Come Online Under SERVER, RELAY And PROXY | DH6-234, DH6-237, DH6-249: three bngblaster sessions established, the SERVER one from the CP's pools, the others from Kea |
| The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed | DH6-6, DH6-131, DH6-164, DH6-239, DH6-254, DH6-257: the bridge capture shows dhcp6 relay-reply from the virtual MAC's link-local to the client's link-local, UDP 547 to 547, under every mode; the scripted client's parse shows hop-count, link-address :: and peer-address copied and the Interface-Id echoed |
| Kea Sees The LDRA's Level Inside Ours | DH6-142, DH6-259, DH6-260: the relayed lease's relay-info has two hops, hop 1 ours with link 2001:db8:1::1 and option 18 the circuit id, hop 0 the LDRA's with link :: and its Interface-Id |
| The LDRA's Interface-Id Is The Circuit-Id Evidence | DH6-242, DH6-165: FreeRADIUS admits the relayed LDRA session by `$circuit-id$` equal to bngblaster's Interface-Id |
| A Nested Relay-Forward On A Trusted Circuit Is Served And The Reply Unwrapped Level By Level | DH6-93, DH6-148, DH6-265: the scripted client's hop-1 chain draws a Relay-reply inside a Relay-reply |
| A Relay-Forward On The Untrusted Circuit Is Dropped | DH6-253 as the BNG applies it |
| A Relay-Forward At The Hop-Count Limit Is Dropped Under RELAY | DH6-141, DH6-259: hop-count 8 |
| A Relay-Forward From A Global Source Carries Link-Address Zero At Our Level | DH6-142, DH6-260: the scripted client's relay sourced from a GUA (an installed session's address, so the UP admits it); the Relay-reply with the zero copied back finds its record by the datagram's destination and reaches the relay's address. Kea 3 selects the subnet by the relay source against `relay.ip-addresses` when every link-address is zero and grants an address |
| A Proxied LDRA Renewal Is Answered Locally As A Relay-Reply | ADR 0040 point 10 with the chain |

##### tests/15-dhcpv6-client

The ND client gains `na <target>`: an unsolicited NA from the client
for its own address (rfc9131 6.1.2: to all-routers, R=0, S=0, O as the
state says), the case "A Subscriber's Unsolicited NA Is Counted And
Dropped Without A Punt": the UP's `na dropped` counter moves on
bng-srg-nd, no frame reaches the CP and the session's forwarding is
untouched (DH6-231, DH6-233).

#### Resilience contract (rule 10)

- Projected to every member: the same `IpoeSession` entity as SERVER
  mode, with the address and prefix from the upstream's Reply; the
  uplinks' DHCPV6 punt on every member of the instance.
- What changes on a group state change: nothing. The link-address, the
  IP source and the proxy's DUID are the group's gateway and profile;
  the link-local is the virtual MAC's on every member; the upstream's
  Relay-replies follow the gateway's advertisement (ADR 0038), the
  subscriber's renewals the announce (ADR 0037, ADR 0041 point 6); a
  backup punts nothing from the access side and receives nothing from
  the core once the core's best path has moved. Until it has (the
  group's state moves first; tests/14's held-reply case saw 180 ms on
  its first run, 2026-12-14), a Relay-reply still arrives at the member
  that stood down, which punts it, and the CP delivers it through the
  active member: the record names no member, so the client is answered
  either way.
- What survives CP failover: the lease with its upstream arm per IPv6
  lease (the journal); a transaction in flight does not (Redis) and
  costs one retransmission.
- The two-UP exit: tests/14's switchover mid-lease in both directions
  with relayed and proxied dual-stack sessions, renewals arriving
  through the new active member answered or forwarded from the same
  record, sessions-flapped 0.

#### No-lock-in answers (rule 9)

- A second access protocol: PPPoE's in-band DHCPv6 (rfc5072) drives
  the same engine and the same relay rules under its own frontend; the
  relay reads the circuit id, the arrival's port and tags and the
  frame's source MAC, and nothing else of the access protocol.
- A second transport: the chain is parsed from the UDP payload
  whatever carried it; the gateway and the link-local belong to the
  network instance and the group.
- A non-VPP UP: the punt from its uplinks and the routed IPv6 inject,
  both capability-advertised (`server_cpri`, `ipv6`); a UP without
  them refuses a RELAY or PROXY admission by name.
- Hardcoded policy: mode, servers, timeout, the formats, the option 79
  leaf, the client lease and the circuit's trust are leaves; the
  constants are HOP_COUNT_LIMIT (rfc9915 7.6), the 1232 octet budget
  (rfc8200 5's minimum MTU), Preference 255 (ADR 0040 point 5) and the
  proxy's 30 second floor, recorded here; a RADIUS address under RELAY
  or PROXY is counted, never silently applied.

## The lab (#202)

### The scripted ND client (`tests/lib/nd-client.py`)

The DHCPv6 client of #203 (`tests/lib/dhcp6-client.py`) gains its
IPv6 and ICMPv6 half here, in the dhcp-client.py shape: raw
AF_PACKET in the subscribers container (the blaster image has python3
and no scapy), one command per invocation, the observation printed as
JSON for a Robot keyword (`tests/ndclient.robot`). Commands: `rs`
(a Router Solicitation from the client's link-local with the Source
Link-Layer Address option, or from `::` with `--unspecified`; waits
for the RA and reports its destination, M, O, Cur Hop Limit, Router
Lifetime, MTU, RDNSS, DNSSL, the source MAC and address, and the
delay), `ns <target>` (unicast source, or `--dad` for the unspecified
source to the solicited-node group; reports the NA's R, S, O flags,
target and Target Link-Layer Address, or silence), `ra-listen
<seconds>` (every RA seen with its timestamp and content), `ra-send`
(a rogue RA from the client, for the guard), `send --src <addr> --dst
<addr> [--count n --pps p]` (UDP datagrams from any source the suite
names, for the anti-spoof and the switchover cases). Every message is
built from rfc4861 4.1 to 4.4 and 4.6, rfc8106 5, rfc4443 2.3 and
rfc2464 7, with the pseudo-header checksum.

### tests/03-srg-switchover's IPv6 half

The two-UP group gains IPv6: the loopback ci-lo0 holds
`2001:db8:1::1/64`, the group lists `2001:db8:1::1` as its IPv6
gateway, the profile `dhcp-std` gains an `ipv6` container
(`ra-interval` 6 so the suite observes the interval in seconds,
`router-lifetime` 18, `dns-server` 2001:db8::53, `dns-search`
lab.example). bngblaster keeps DHCPv6 off. A static IPv6 session is
staged on both members through the plugins' CLI (`bng_ipoe session`
with `client-ip6 2001:db8:1::100`, `delegated-prefix
2001:db8:100::/56`, `link-local fe80::2a0:ff:fe00:1` for the scripted
client's MAC 02:a0:00:00:00:01 on the untagged circuit; `bng srg
ra-listener` for the same client), the CP's own IPv6 session entity
being #203's; the driver's programming of the same entry is unit
tested. The cases, before the first switchover:

- "The Circuit's RA Is On The Bridge At The Interval With The
  Configured Content": the listener's add sends the unicast RA at
  once and the unsolicited RAs follow at 6 s from the virtual MAC's
  link-local with M, O, hop limit 64, lifetime 18, the MTU option
  1500, the RDNSS and DNSSL, the source link-layer option the virtual
  MAC (DH6-305, DH6-306, DH6-308, DH6-337, DH6-344, DH6-351, DH6-355,
  DH6-356, DH6-437, DH6-440).
- "An RS Is Answered Within Half A Second And Unicast To The
  Solicitor" (DH6-361, DH6-362).
- "An NS For The Gateway's Link-Local And Global Is Answered By The
  Active Member Only": the bridge's entry for the virtual MAC deleted
  before each NS (ADR 0037 point 8's method) so the NS floods to both
  members; one NA per NS with R, S and O set and the virtual MAC; the
  backup's `dropped backup` count moves (DH6-289, DH6-292, DH6-293,
  DH6-393 to DH6-396).
- "A DAD NS For The Gateway Is Defended": the unspecified source
  draws an NA to all-nodes with S=0 (DH6-396, DH6-427, DH6-428).
- "An NS For A Subscriber Address Is Unanswered" (DH6-389, no proxy
  ND).
- "An RA From The Subscriber Side Is Dropped And Counted" (DH6-445).
- "IPv6 Upstream From The Address And From The Delegated Prefix Is
  Forwarded And Counted": datagrams from 2001:db8:1::100 and from
  2001:db8:100::1 move the session's rx6 counter on the active member
  (DH6-208, DH6-462).
- "A Spoofed IPv6 Source Is Dropped And Counted" and "A Link-Local
  Source To A Global Destination Is Dropped" (the input6 table).

The switchover cases in both directions gain, in "Activate Member And
Time The Move": the IPv6 announce on the bridge within the activation
second (one NA per gateway address per encapsulation: three
encapsulations times the global and the link-local, six NAs, R=1 S=0
O=1 from the virtual MAC, beside the three ARP Announcements), the RA
burst on the listener's circuit within the activation second, and the
IPv6 upstream (the scripted client sending at 10 pps from the /128
through the move) counted on the new member within a second
(DH6-403 to DH6-405, DH6-288, DH6-354, DH6-356). Rule 10: the
sessions are untouched, `sessions-flapped` stays 0, both directions.

### The perf rig

`vpp/perf/ipoe6-baseline.sh`: forward6 (the FIB source lookup, the
MAC check, the count), spoofed6 (the drop), encap6 (ip6-lookup to the
DPO, the rewrite), with the shows (Packet Too Big, a link-local source
to a global destination dropped, a DAD NS passed). `vpp/perf/
srg-nd-baseline.sh`: NS for the gateway at rate on a group circuit
(the NA responder's Clocks/Packet), an NS for another target (the
drop). The numbers are pasted into the osvbng-vpp PR (rule 4; ADR 0036's
envelope is the reference).

## The lab (#203)

### The scripted DHCPv6 client (`tests/lib/dhcp6-client.py`)

The ND client's IPv6 and UDP builders carried into the dhcp-client.py
shape: raw AF_PACKET in the subscribers container, one message per
invocation, the reply parsed into JSON for `tests/dhcp6client.robot`.
The DUID is DUID-LL from the MAC unless `--duid` names another; the
link-local is the MAC's EUI-64 unless `--link-local` says otherwise.
Commands: `solicit` (IA_NA and IA_PD by default, `--no-na`, `--no-pd`,
`--rapid-commit`, `--iaid-na`, `--iaid-pd`, an address or prefix hint,
`--unicast <gateway>` for the dropped case), `request --server <duid
hex>` with the IAs to confirm, `renew --server`, `rebind`, `confirm`,
`decline --server`, `release --server`, `info-request`; the reply is
the message type, the server DUID, the status per IA and at the top
level, T1, T2, the addresses and prefixes with their lifetimes, the
DNS options, the Information Refresh Time, the presence of Rapid
Commit and option codes, or null after `--timeout` seconds. Every
message is built from rfc9915 8, 18.2 and 21 and rfc3646; the
checksum from rfc8200 8.1.

### tests/04-ipoe-local's IPv6 half

bngblaster dual stack on the 01 topology: the loopback holds
`2001:db8:1::1/64`, the group lists it as its IPv6 gateway, the pools
`homes6` (2001:db8:1::/64) and `homes-pd` (2001:db8:100::/40,
delegated-length 56) join the subscriber profile, the profile's `ipv6`
container gains `server-duid lab-bng`, lifetimes 300 and 600 and the
RA leaves, the circuits punt DHCPV6. DEV-1 comes online with IA_NA and
IA_PD under Rapid Commit and both families' traffic flows (`ipv4-pps`,
`ipv6-pps` from the address, `ipv6pd-pps` from the prefix's ::1);
the RA reaches the client; the IPv6 renewal is answered; the Release
ends the session. A second blaster run with `rapid-commit` off takes
the Advertise and Request path. The disabled user and the empty
username cases stay as they are.

### tests/15-dhcpv6-client

The scripted client on the 01 topology, one case per server rule the
ledger names and bngblaster cannot shape: the RA before any Solicit
carries M and O; Rapid Commit on and off; Confirm answered Success
for the bound address and NotOnLink for a foreign one, silent with
nothing to test; a Rebind after the CP lost the lease returns the
same address and prefix in place; a Decline withholds the address and
the next Solicit gets another; an Information-request is answered
with the DNS options and the refresh time; a second IAID from the same
DUID takes the binding over; a foreign Server Identifier is dropped; a
unicast Solicit is dropped; a PD-only and a v6-only subscriber;
NoAddrsAvail inside the IA on exhaustion; a Renew for a key with no
binding gets NoBinding.

SLAAC for an IPoE subscriber (ADR 0104, research/ipoe-slaac.md) is
four more cases on a fifth circuit, `ac-slaac` (104), whose subscriber
profile has a `slaac-pool`: a subscriber DHCPv4 brought up solicits
and is answered at its own MAC with its own /64, A set and L clear; a
second subscriber has another prefix and over an interval each hears
only its own; any address in the prefix is forwarded and counted on
the session while the same address from the other MAC and a source in
no prefix are dropped; the DHCPv4 RELEASE ends the session, the
subscriber hears the prefix withdrawn with zero lifetimes and its
next solicitation is answered by the circuit's RA with no prefix.

### tests/17-ipoe-families

v0 suite 35 with the live toggles Brandon asked for (2026-10-24):
three profiles, v4-only, v6-only and dual stack, each with a
bngblaster session asking for both families; the dropped family is
counted by name and the served one comes online. Then, with the
dual-stack session's traffic flowing: `ipv6/config/enabled` cleared
over gNMI ends the IPv6 arms (`family ended: ipv6`), the session keeps
forwarding IPv4 with zero violated flows, the Solicit is dropped and
counted; set again, the client's next Solicit is served and IPv6
flows return. The same for `ipv4/config/enabled` with IPv6 the
survivor. DHCPV6 removed from the circuit's `punt-protocol` is refused
by `ipoe-punt` while the profile serves IPv6.

### tests/11-ipoe-radius

The Accept carries Framed-IPv6-Address, Delegated-IPv6-Prefix and
DNS-Server-IPv6-Address for DEV-1; the session takes them; the Start
and the Stop carry Framed-IPv6-Address, Framed-IPv6-Prefix and
Delegated-IPv6-Prefix; one Access-Request per session.

### tests/03-srg-switchover's dual-stack half

bngblaster runs dual stack on the three encapsulations; the staged
session cases of #202 stay. The switchover both ways carries the
dual-stack sessions: `sessions-flapped` 0, the IPv6 renewal answered
through the new active member, the IPv6 and PD flows' loss within a
second's worth at 10 pps, the group's v6 prefixes moving at the core
with the IPv4 one.

### tests/02, tests/12 and the core

tests/02's VPP-kill cases carry a dual-stack session, adopted from the
dump with both families. tests/12 gains the IPv6 twin: the ipv6 and pd
pools ride the group as its v6 SrgPrefixes, advertised in the BGP
ipv6 unicast family by the active member only. The FRR core gains the
ipv6 unicast family on the members' peer group, IPv6 on its links and
loopback and on the blaster network, and a route to each member's
loopback v6 over its uplink.

## Resilience contract (rule 10)

- Projected to every member: the session entity with both families'
  addresses (the plugin entry on every member, the routes in every
  member's FIB), the circuit's RA parameters, the group's IPv6
  gateways, the listener (every member holds it; only the active
  sends).
- What changes on a group state change: the active member answers NS
  and RS, sends the unsolicited RAs and holds the announce list; the
  backup drops NS (counted), drops pending RS, sends nothing. At
  activation: the NA per gateway address per encapsulation and the RA
  burst, in the plugin, from the driver's one call and the group's
  own timer.
- What survives CP failover: everything above is UP state re-asserted
  by the mirror and adopted from the dumps (`bng_srg_nd_dump`,
  `bng_srg_gateway_dump`, `bng_ipoe_session_dump` with the IPv6
  members); the RA cadence is the UP's own timer and runs while the
  CP is away (ADR 0003).
- #203: the session's IPv6 arms are the lease record, keyed by the
  circuit and the client MAC and never by a member; the DUID-EN is
  configuration, identical on every replica and member, so a Renew
  through the new active member names the same server; the entity
  with both families is projected to every member and the
  switchover re-asserts nothing. The family sweep runs on every
  replica from the same committed generation.
- The two-UP exit: tests/03's IPv6 half above, both directions, with
  the dual-stack bngblaster sessions of #203.

## No-lock-in answers (rule 9)

- A second access protocol: PPPoE's IPv6 drives the same RA sender
  (the prefix list in `Ipv6Ra` for SLAAC) and bng_pppoe's own IPv6
  node after step 6 (#205); nothing in bng_srg's ND half names IPoE
  and the listener is any session the control plane counts.
- A second transport: the RA's unit is the circuit whatever its
  encapsulation; the announce entries dedup on encapsulation; the
  gateway addresses belong to the group and the network instance.
- A non-VPP UP: advertises `ipv6` and `nd_offload` and implements the
  RA sender, the NA responder, the anti-spoof and the counters;
  nothing on the SCi names VPP.
- #203's seams: the dhcpv6 engine takes a Delivery and an Allocator
  and knows no frame, so PPPoE's in-band DHCPv6 (rfc5072) drives it
  unchanged; the Allocator's arms are families, not protocols, and the
  core's Reinstall narrows any session with several addresses; the
  independent dual-stack mode is a key qualified by the family (ADR
  0040 point 2), touching no engine.
- Hardcoded policy: the RA leaves, the gateways and the family
  enables are the operator's; Preference 255, the Information Refresh
  Time of 86400, the admission cache and the sequential allocator are
  mechanism, recorded in ADR 0040 and here; MinRtrAdvInterval's fraction, the RS
  delay and floors, the intake limit of 64 RS per second per circuit
  per thread, the pending solicitor count of 4, one final RA, and the
  unicast RS reply are mechanism constants recorded here; the
  link-local derivation is recorded in ADR 0041 point 4.

## Ledger mapping

The rows the three issues close, by issue. Evidence names the Go
test, the plugin's rig scenario or the Robot case; a row the UP
relies on but does not implement stays n/a in the note with its
reason.

### #202, the UP half

| Id | Where | Evidence |
| --- | --- | --- |
| DH6-196, DH6-197 | the relay forwards messages and options it does not understand (#204's relay; the UP's part is the routed inject that carries any payload) | `TestRoutedInjectWritesTheTableDescriptor`'s IPv6 case (server_cpri_test.go); #204 |
| DH6-206, DH6-207, DH6-212 | the delegated prefix route at the IA_PD's length in the session's VRF, removed at the delete, untouched by a link event | `TestIpoeSessionProgramsIPv6Members`; tests/03 "IPv6 Upstream From The Address And From The Delegated Prefix Is Forwarded And Counted" |
| DH6-208 | `bng-ipoe-input6`'s FIB source lookup admits the /128 and the delegated prefix and drops the rest | perf ipoe6-baseline forward6 and spoofed6; tests/03 "A Spoofed IPv6 Source Is Dropped And Counted" |
| DH6-209 | the delegated prefix is never advertised into a routing protocol by the UP; the group's pool prefix is (ADR 0038) | n/a, the note's reason |
| DH6-210 | a looping packet into a delegated prefix is a route in the session's VRF to the session's DPO: delivered to the CPE, which drops it (rfc7084 WPD-5); no UP policy | recorded, no test |
| DH6-228, DH6-229 | the NA from the subscriber side is dropped; no entry is created (the recorded deviation) | tests/03's ND node counters in "An NS For A Subscriber Address Is Unanswered"; `na dropped` in show errors |
| DH6-231, DH6-233 | a subscriber's unsolicited NAs for its new address are counted and dropped | the `na dropped` counter; tests/15 (#203) with the scripted client's NA |
| DH6-267 to DH6-269, DH6-284, DH6-285, DH6-299 | the session entity with the IPv6 members and the Srg with its IPv6 gateways over the SCi, the VRF named | `TestIpoeSessionProgramsIPv6Members`, `TestSrgProgramsIPv6Gateways` |
| DH6-286 | the group's link-local answered for by the NA responder (derived, no /128 signalled) | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only" |
| DH6-288 | a backup sends no RA and no NA, drops pending RS | tests/03's switchover cases, the backup's counters |
| DH6-289, DH6-292, DH6-293 | the NA responder from the virtual MAC on the active member only | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only" |
| DH6-301, DH6-305 | the group's link-local set on every member circuit, the RA source | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" |
| DH6-302, DH6-303, DH6-331, DH6-332 | the ND node's RS validation | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor"; perf srg-nd-baseline's invalid case |
| DH6-304, DH6-418, DH6-419 | unknown options skipped by length, order ignored | the ND node's option walk (the plugin parses, the driver only builds, so there is no Go test); the Robot RS case carries an unknown option |
| DH6-306 to DH6-311, DH6-351, DH6-352 | the RA's header and options | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" |
| DH6-312 to DH6-319, DH6-393 to DH6-396 | the NS validation and the solicited NA's flags, destination and option | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended" |
| DH6-320, DH6-414 to DH6-417 | redirects never sent, received ones dropped | the `ra guard` counter; recorded |
| DH6-321, DH6-382 to DH6-385, DH6-421 | hop limit 255, code 0, length and option checks on every ND message | perf srg-nd-baseline's invalid case; tests/03's NS cases |
| DH6-322 to DH6-329, DH6-345, DH6-346, DH6-347 | no Prefix Information option on an IPoE circuit; the driver refuses a prefix list | `TestRaPrefixesAreRefusedUntilSlaac` |
| DH6-333, DH6-334 | the RA a host accepts: link-local source, hop limit 255, the defined options only | tests/03's RA case (the scripted client validates as 6.1.2) |
| DH6-335 to DH6-344 | the RA leaves and their ranges, the verifier | `TestIpv6RaLeavesAndRanges`, `TestIpoeFamiliesAreVerified` (ipv6_config_test.go) |
| DH6-348, DH6-370 to DH6-381 | host behaviour the design relies on | n/a, the note |
| DH6-349, DH6-350, DH6-354 to DH6-357 | the RA sender's timer, the initial burst, the backup gate; VPP joins all-routers on an ip6-enabled interface | tests/03's RA case and the switchover's RA burst |
| DH6-358 to DH6-360 | one final RA with Router Lifetime 0 at the circuit's or the active group's deletion | `TestRaConfigRemovalSendsTheFinal` (the driver's call); the plugin's finals counter in the rig |
| DH6-361 to DH6-364 | the RS answer: the delay, the unicast reply, the 3 s floor for multicast | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor" |
| DH6-365 to DH6-367 | an RS never updates a cache (there is none) | recorded; the ND node holds no state per neighbor |
| DH6-368, DH6-445 | RA guard | tests/03 "An RA From The Subscriber Side Is Dropped And Counted" |
| DH6-369 | the link-local never changes while a group exists; the group's deletion restores the port's with no RA from the old address (the circuit is being deleted or regrouped) | recorded |
| DH6-386, DH6-387 | VPP's ip6 link joins all-nodes and the solicited-node groups of its addresses, the set link-local included | the responder's NS cases reach the node through the mfib specials |
| DH6-388, DH6-410, DH6-412, DH6-413 | no NS sent toward subscribers, no NUD | recorded |
| DH6-389 to DH6-392, DH6-397, DH6-408 | an NS for a non-gateway target dropped, no proxy, no cache | tests/03 "An NS For A Subscriber Address Is Unanswered" |
| DH6-398 to DH6-402 | host receipt of the NA | n/a, the note |
| DH6-403 to DH6-407, DH6-409, DH6-411 | the activation NA per gateway address per encapsulation, once | `TestAnnounceEntriesCarryTheIPv6GatewaysAndLinkLocal`; tests/03's switchover cases |
| DH6-420 | the RA under the link MTU by construction | the builder's limits |
| DH6-422 to DH6-430 | no DAD for the gateway; the gateway defended against a DAD probe | tests/03 "A DAD NS For The Gateway Is Defended" |
| DH6-431 to DH6-436, DH6-442 to DH6-444, DH6-450 to DH6-466 | host and CPE rules the design relies on | n/a, the note (DH6-460 and DH6-462 are what the delegated prefix source test proves the UP admits) |
| DH6-437 to DH6-441 | RDNSS and DNSSL in every RA with lifetime 3 x the interval, the rfc1035 encoding padded to 8 | `TestDnsslEncodesRfc1035Labels`; tests/03's RA case |
| DH6-446 to DH6-449 | Prf zero, no Route Information options | the RA case's parse; recorded |
| DH6-467, DH6-469, DH6-470, DH6-472 | vbng #599 (ADR 0089): one RA per solicitor at its MAC, the intake limit per subscriber, the link's floor plus the random value | tests/15 "A Storm Of Solicitations From Distinct C-VLANs Of One S-VLAN Is Answered Within A Second Each", "A Solicitation From The Unspecified Address Is Answered To All-Nodes At The Solicitor's MAC", "A Subscriber's Second Solicitation Inside The Interval Spends Only Its Own Budget"; tests/46 "A Flood Of Solicitations Gets One Advertisement In Three Seconds And The Rest Are Counted" |

### #203, the server, the unified session, the pools and RADIUS

The rfc9915 server rows DH6-1 to DH6-227 less the relay rows (DH6-5,
DH6-6, DH6-93, DH6-131, DH6-135 to DH6-149, DH6-164, DH6-165, DH6-182
to DH6-195, #204), the TR-459 rows DH6-270, DH6-271, DH6-273 to
DH6-279, DH6-282, DH6-283, DH6-287, DH6-290, DH6-291, DH6-294 to
DH6-298, DH6-300 and the rfc8987 rows DH6-198 to DH6-205, DH6-211,
DH6-214 to DH6-218. Evidence names the Go test or the Robot case; a
row that binds the client or the CPE stays n/a in the note with its
reason, and a Reconfigure row is deferred with ADR 0040 point 5.

| Id | Where | Evidence |
| --- | --- | --- |
| DH6-1, DH6-2, DH6-219, DH6-220 | the ports and the multicast group: the codec refuses a message not to 547, the reply goes 547 to 546; the UP's ff02::1:2 delivery is #202's | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; tests/04 "The Enabled User Comes Online Dual Stack By Its Remote Id" |
| DH6-3, DH6-135, DH6-136 | All_DHCP_Servers and the relay's destinations | #204 |
| DH6-4, DH6-153, DH6-154, DH6-156, DH6-167, DH6-169 | lifetimes and T1, T2 from the profile, the fractions, T1 at or before T2, preferred at or below valid, never infinity | `TestTimersAndLifetimes`, `TestIpv6ServerLeavesAndVerifiers` |
| DH6-7, DH6-177, DH6-178, DH6-179 | the DNS options' encoding and placement | `TestDomainListEncoding`, `TestInformationRequest`; tests/15 "An Information-request Is Answered With The DNS Options" |
| DH6-8, DH6-21 | DUIDs compared for equality only; a message naming another server's DUID is not ours | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped" |
| DH6-9, DH6-10, DH6-12 | DUID-EN from the mandatory leaf, identical on every replica and member | `TestDUIDEN`; tests/03's dual-stack renewal through the new active member |
| DH6-11, DH6-13 | DUID-LLT and DUID-LL not chosen | n/a, ADR 0040 point 4 |
| DH6-14 | the binding keyed by the subscriber key with the IA type and IAID on the arm; a new IAID takes the binding over | `TestIpv6PoolAllocatesAndRestores`; tests/15 "A Second IAID From The Same DUID Takes The Binding Over" |
| DH6-15 | the link is the circuit the frame arrived on | `TestDhcpv6SessionComesUpUnified` |
| DH6-16 | sequential allocation, the recorded deviation | recorded, ADR 0040 point 7 |
| DH6-17 | the reserved interface identifiers skipped | `TestIpv6PoolAllocatesAndRestores` |
| DH6-18, DH6-29, DH6-45, DH6-51, DH6-76, DH6-133, DH6-134, DH6-173 | removed in rfc9915 | n/a, the note |
| DH6-20 | the L2 address is never checked for multicast | `TestParseReadsTheClientMessage` (a multicast source MAC parses) |
| DH6-22, DH6-23, DH6-24, DH6-25, DH6-53, DH6-55, DH6-58, DH6-59, DH6-62, DH6-63, DH6-65, DH6-68, DH6-70, DH6-71 to DH6-75, DH6-77 to DH6-79, DH6-81 to DH6-87, DH6-89, DH6-158, DH6-221, DH6-226 | client behaviour the design relies on | n/a, the note |
| DH6-26, DH6-27 | an invalid message is dropped and counted; UnspecFail is never sent | `TestValidationDrops`; recorded |
| DH6-28, DH6-30, DH6-151, DH6-225, DH6-227 | unknown options skipped, unknown types dropped, repeated IAs kept apart, IA_TA ignored | `TestParseReadsTheClientMessage`, `TestValidationDrops` |
| DH6-31, DH6-90, DH6-99, DH6-109, DH6-113, DH6-119, DH6-120, DH6-125 | the transaction-id and both identifiers on every Advertise and Reply | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-32 to DH6-44 | the 16.x validation per message type | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-46, DH6-85 | a Solicit from a bound key reuses its arms (the client stopped using them) | `TestSolicitWithRapidCommitReplies` |
| DH6-47, DH6-54, DH6-96, DH6-97, DH6-98, DH6-162 | Rapid Commit on and off | `TestSolicitWithRapidCommitReplies`, `TestSolicitAdvertisesWithPreference255`; tests/04 both blaster runs; tests/15 "Rapid Commit Off Takes The Advertise And Request Path" |
| DH6-48, DH6-104 | the same T1 and T2 across the IAs of a Reply | `TestTimersAndLifetimes` |
| DH6-49, DH6-80 | an IA the key never held in a Renew gets NoBinding, in a Solicit a reservation | `TestRenewExtendsNoBindingAndRetires` |
| DH6-50, DH6-88, DH6-94, DH6-105, DH6-132, DH6-166 | Reconfigure | deferred, ADR 0040 point 5 |
| DH6-52, DH6-56, DH6-57, DH6-60, DH6-61, DH6-64, DH6-66, DH6-67, DH6-69, DH6-157, DH6-174 to DH6-176 | what each client message carries; the IA_PD in a Decline ignored; option placement | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-91 | the reply under the IPv6 minimum MTU by construction | `TestBuildAndDatagramRoundTrip` |
| DH6-92, DH6-127 | the ORO answered from configuration | `TestSolicitAdvertisesWithPreference255`, `TestInformationRequest` |
| DH6-95 | a refused Solicit discarded silently | `TestFamilyDropsAreCounted`; tests/17 "The Refused Family Is Dropped By Name And Counted" |
| DH6-100 to DH6-103, DH6-106 | the Request's statuses, ours over the client's prefix, no cache | `TestRequestBindsAndInstalls`, `TestRequestNotOnLinkAndStatus`; tests/15 "NoAddrsAvail Inside The IA On Exhaustion" |
| DH6-107, DH6-108 | Confirm | `TestConfirmSuccessNotOnLinkAndSilence`; tests/15 "A Confirm Is Answered Success, NotOnLink Or Not At All" |
| DH6-110, DH6-111, DH6-112 | Renew | `TestRenewExtendsNoBindingAndRetires`; tests/04 "The IPv6 Renewal Is Answered"; tests/15 "A Renew For A Key With No Binding Gets NoBinding" |
| DH6-114 to DH6-118 | Rebind | `TestRebindExtendsCreatesAndRefuses`; tests/15 "A Rebind After The Lease Was Lost Returns In Place" |
| DH6-121, DH6-122 | Release | `TestReleaseAndDecline`; tests/04 "The Release Ends The Session" |
| DH6-123, DH6-124 | Decline | `TestReleaseAndDecline`; tests/15 "A Declined Address Is Withheld" |
| DH6-126 | Preference 255 on every Advertise | `TestSolicitAdvertisesWithPreference255` |
| DH6-128, DH6-129 | hints honoured when free, status inside an IA nothing will be assigned to | `TestSolicitStatusInsideTheIA`; tests/15 "A PD-Only Subscriber Gets NoAddrsAvail In Its IA_NA" |
| DH6-130 | the reply unicast to the source, through the arrival circuit | `TestBuildAndDatagramRoundTrip`, `TestDhcpv6SessionComesUpUnified` |
| DH6-150 | no authentication | recorded |
| DH6-152, DH6-155, DH6-168 | the client's T1, T2 and lifetimes ignored | `TestParseReadsTheClientMessage` |
| DH6-159, DH6-160, DH6-161, DH6-163 | the Relay Message, Server Unicast and vendor options; the Status Code's text; `ProxyRewrite` removes an upstream's Server Unicast option | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`, `TestProxyRewriteRemovesTheServerUnicastOption`; #204 for the Relay Message |
| DH6-170 | the Information Refresh Time | `TestInformationRequest` |
| DH6-171, DH6-172 | SOL_MAX_RT and INF_MAX_RT not sent | recorded |
| DH6-180, DH6-181 | client-only DNS rule; Prefix Exclude not implemented | n/a, the note |
| DH6-222 | a unicast client message dropped and counted | `TestValidationDrops`; tests/15 "A Unicast Solicit Is Dropped" |
| DH6-473 | a session's datagram to UDP 547 handed to the control plane whatever its destination (bng_ipoe's `bng_ipoe_is_dhcp6` in bng-ipoe-input6, counted `dhcp_punt`; bng_pppoe's and bng_l2tp's in-band rule), forwarded there under RELAY when it is one of the four addressed to the circuit's server (ADR 0145) and dropped by `validate` otherwise | tests/14 "A Relayed Client Sent The Server Unicast Option Renews And Releases Through The Relay"; `TestRelay6ValidatesByMode` |
| DH6-223, DH6-224 | the relay's rules | #204 |
| DH6-198 to DH6-203 | one IA_NA and one IA_PD per key with configurable counts refused by the model | n/a, ADR 0040 point 7 (one prefix per session, the model TR-459 draws; the limit is the model) |
| DH6-204, DH6-205 | the PD arm's lifetimes updated at every Reply, expired on the valid lifetime, released on the Release | `TestIpv6PoolAllocatesAndRestores`, `TestExpiredArmsNarrowOrEnd`, `TestReleaseAndDecline` |
| DH6-211 | the lease record replayed from the journal | `TestPdPoolAllocatesAndRestores`; tests/02's VPP kill with a dual-stack session |
| DH6-214, DH6-215 | the lease on the state tree and the operator's clear | the `ipv6-lease` state container; the clear is step 7's action |
| DH6-216, DH6-217 | time synchronisation and IPsec, deployment recommendations | recorded |
| DH6-218 | rfc8987 3's defects: a new Solicit on a port with a lease is served, NoBinding is never fabricated, routes survive a restart, one DUID is not pinned to a port | `TestDhcpv6SessionComesUpUnified`, `TestRenewExtendsNoBindingAndRetires`, `TestPdPoolAllocatesAndRestores` |
| DH6-270, DH6-291 | the session entity with both families projected to every member | `TestDhcpv6SessionComesUpUnified`; tests/03's dual-stack switchover |
| DH6-271, DH6-273, DH6-274, DH6-275, DH6-279, DH6-287, DH6-290, DH6-294, DH6-300 | the Solicit punted with its circuit on the CPRi, the reply injected by circuit and client MAC | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-276, DH6-277, DH6-278, DH6-295, DH6-296 | the per-session redirect and the A10 side | #204 |
| DH6-282, DH6-283 | IPv6 pool management, the prefix and length allocation, static and dynamic | `TestIpv6PoolAllocatesAndRestores`, `TestPdPoolAllocatesAndRestores`, `TestAcceptReadsTheIPv6Attributes`, `TestLocalUserIPv6Leaves` |
| DH6-297, DH6-298 | the virtual MAC and the traffic endpoint: the key is the circuit plus the client MAC | `TestDhcpv6SessionComesUpUnified` |

### #204, RELAY and PROXY with the LDRA

The rfc9915 relay rows (DH6-5, DH6-6, DH6-93, DH6-131, DH6-135 to
DH6-149, DH6-164, DH6-165, DH6-223, DH6-224), the relay option RFCs
(DH6-182 to DH6-195), rfc8987's S-3 (DH6-213), rfc6221 (DH6-234 to
DH6-266), the TR-459 relay rows (DH6-272, DH6-276 to DH6-278, DH6-280,
DH6-281, DH6-295, DH6-296) and the rfc9131 receiver rows (DH6-231,
DH6-233). A row that binds the access node's LDRA stays n/a in the
note with its reason; a row the design records and does not build is
named so.

| Id | Where | Evidence |
| --- | --- | --- |
| DH6-5, DH6-138, DH6-139, DH6-140 | `relay6` step 8: the Relay-forward with the Relay Message, hop-count 0 for a client message, the gateway as link-address, the Interface-Id always, peer-address the source | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-6, DH6-131, DH6-164, DH6-239 | the LDRA under SERVER: the Relay-reply's header copied, the Interface-Id echoed, sent to the datagram's source | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`, `TestRelayChainParsesAndRebuilds`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-93, DH6-148, DH6-265 | `WrapReply`: one Relay-reply per level, innermost first | `TestRelayChainParsesAndRebuilds`; tests/16 "A Nested Relay-Forward On A Trusted Circuit Is Served And The Reply Unwrapped Level By Level" |
| DH6-135, DH6-262 | the `server` leaf-list, unicast, mandatory under RELAY and PROXY; the multicast default recorded and not built | `TestIpv6RelayLeavesAndVerifiers`; tests/14 "With kea1 Paused A New IPv6 Session Comes Up Through kea2 And NoPrefixAvail Is Relayed Inside The IA" |
| DH6-136 | hop limit 8 for a multicast destination | n/a, no multicast destination (DH6-135) |
| DH6-137 | an unknown or unaddressed message type forwarded under RELAY, an Information-request and a Confirm among them, a Request naming another server | `TestRelay6ForwardsWhatItIsNotTheTargetOf`, `TestRelay6ValidatesByMode` |
| DH6-196, DH6-197 | the relay forwards what it does not understand and changes nothing of the encapsulated message | `TestRelay6ForwardsWhatItIsNotTheTargetOf`, `TestRelayForwardCarriesTheGatewayAndOurOptions`, `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer` |
| DH6-141, DH6-259 | the hop-count limit and the increment | `TestRelayForwardAtTheHopLimitOrOnAnUntrustedCircuitIsDropped`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "A Relay-Forward At The Hop-Count Limit Is Dropped Under RELAY" |
| DH6-142, DH6-260 | link-address zero for a GUA source, the gateway for a link-local one | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "Kea Sees The LDRA's Level Inside Ours", "A Relay-Forward From A Global Source Carries Link-Address Zero At Our Level" |
| DH6-143 | prefix delegation relayed as addresses are; the route is the session's (ADR 0042) | `TestRelayedReplyInstallsTheIPv6Session` (the delegated prefix on the entity) |
| DH6-144, DH6-145, DH6-147, DH6-263 | `upstream6` step 6: one level unwrapped, the content unmodified under RELAY, to the peer-address, 547 or 546 by what is inside | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-146, DH6-264 | a Relay-reply processed whatever it encapsulates | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer` (a Release's Reply, a status-only Advertise) |
| DH6-149 | options at our level only; the encapsulated message untouched | `TestRelayForwardCarriesTheGatewayAndOurOptions` (the LDRA's bytes verbatim) |
| DH6-165, DH6-242 | the Interface-Id opaque and exact, the circuit id stable on every member | `TestLdraIdsAreTheEvidence`; tests/16 "The LDRA's Interface-Id Is The Circuit-Id Evidence" |
| DH6-182, DH6-183, DH6-224 | option 79 at our level for a client's own message, by the leaf | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-184, DH6-185 | option 79 read at the relay level only and never sent toward a client | `TestRelayLevelOptionsAreReadAtTheRelayLevelOnly` |
| DH6-186 | trust: the circuit's `untrusted` leaf drops a client-originated Relay-forward | `TestRelayForwardAtTheHopLimitOrOnAnUntrustedCircuitIsDropped`; tests/16 "A Relay-Forward On The Untrusted Circuit Is Dropped" |
| DH6-187, DH6-188 | Remote-ID with enterprise 66471 when the format is set | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Our Remote-Id And Subscriber-Id Are Inserted From Portable Variables" |
| DH6-189 | the Remote-ID as evidence, opaque and exact | `TestLdraIdsAreTheEvidence` |
| DH6-190, DH6-191 | Subscriber-ID when the format is set, forwarded and not read | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Our Remote-Id And Subscriber-Id Are Inserted From Portable Variables" |
| DH6-192 to DH6-195 | RSOO not implemented: none inserted, the server rules unneeded | recorded |
| DH6-213 | Active Leasequery | deferred (the handover's list) |
| DH6-223 | a unicast client message dropped under every mode, but for the four a relay forwards to one of its own servers (ADR 0145) | `TestRelay6ValidatesByMode`, `TestValidationDrops`; `TestRelay6ForwardsAMessageUnicastToOneOfItsServers`, `TestAMessageUnicastToTheRelaysServerInsideAPppoeSessionIsForwarded`; tests/14 "A Relayed Client Sent The Server Unicast Option Renews And Releases Through The Relay" |
| DH6-231, DH6-233 | a subscriber's unsolicited NAs counted and dropped, no punt | tests/15 "A Subscriber's Unsolicited NA Is Counted And Dropped Without A Punt" |
| DH6-234 | the zero link-address ignored, the link the circuit's | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "LDRA Sessions Come Online Under SERVER, RELAY And PROXY" |
| DH6-235, DH6-236, DH6-238, DH6-241, DH6-243 to DH6-258 | the LDRA's own rules | n/a, the note |
| DH6-237 | the Interface-Id used when present, echoed when present | `TestLdraIdsAreTheEvidence`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay` |
| DH6-240 | a Relay-forward over the 1232 octet budget dropped and logged | `TestRelayForwardOverTheBudgetIsDropped` |
| DH6-261 | the gateway as link-address for a bare client message, the Interface-Id always | `TestRelayForwardCarriesTheGatewayAndOurOptions` |
| DH6-266 | a Relay-forward from the core side and a Relay-reply from the access side dropped | `TestRelay6ValidatesByMode`, `TestRelay6RefusesAForeignOrUnknownReply` |
| DH6-272, DH6-277, DH6-280 | the forward through the UP over the server CPRi, the DHCPV6 punt on relaying uplinks per family | `TestRelay6PuntsOnlyTheUplinksOfRelayingInstances`, `TestEveryRelay6RequestGoesToEveryServer`; tests/14 "Relayed And Proxied Dual-Stack Sessions Come Online Through up1" |
| DH6-276, DH6-278, DH6-295 | per-subscriber redirect rules | n/a, the note: the redirect is per instance (the gateway) and the reply is matched at the CP by its record |
| DH6-281 | the upstream's Relay-reply redirected to the CP as a core arrival | `TestRelayedReplyInstallsTheIPv6Session`; tests/14 "Relayed And Proxied Dual-Stack Sessions Come Online Through up1" |
| DH6-296 | one redirect per instance for both families | `TestRelay6PuntsOnlyTheUplinksOfRelayingInstances` (DHCPV4 and DHCPV6 on the same uplink entity) |

The proxy (ADR 0040 point 10, no ledger row of its own): `TestProxy6
PresentsItsDuidAndRestoresTheUpstreams`, `TestProxy6CapsTheClientLease
AndRenewsLocallyUntilT1`, `TestProxy6ShrinksThenRetiresWhenTheUpstream
IsSilent`; tests/14's proxy cases. The record and the lease:
`TestGrant6RecordsTheUpstreamArmsAndRestores` (ipam), `TestIpv6Pool
SkipsInterfaceAddresses` (ipam), `TestRelay6ReleaseAndDeclineAre
ForwardedThenEnded`, `TestFramedIPv6IsCountedAndTheUpstreamsKept`,
`TestRelayReplyNeedsAGroupLinkLocal`, `TestRelay6PerServerCounters`.

## Open until the implementation

- The echo to the gateway's link-local from a subscriber's link-local
  (the ND node section): a /128 in the circuit's link-local FIB with
  the session's DPO when a deployment needs it.
- The unicast RS reply on every circuit, where ADR 0041 point 2 drew
  a 1:1 and N:1 line the plugin cannot see: recorded above; a `1:1`
  marker on the circuit is the leaf if the multicast reply is ever
  wanted on a 1:1 circuit.
- Closed by #304 (ADR 0047): a family joining or leaving an existing
  session was a delete and an add, and #203 found the add after the
  delete lost a packet or two of the first family. #304's storm found
  the gap dropping a DHCPv4 RELEASE when the IPv6 release's narrow
  landed with it. bng_ipoe 1.3's add is an upsert and the change is
  that one call.
- The Advertise and Reply are sourced from the circuit's global IPv6
  gateway (the CP cannot derive an ungrouped port's link-local). The
  Relay-reply to an LDRA is link-local to link-local (DH6-254) from
  the group's virtual MAC's EUI-64; an LDRA on an ungrouped port is
  refused by name until the group gains an operator link-local leaf
  ("The group's link-local for the Relay-reply" above).
- The transaction record is found by the Relay-reply's link-address,
  peer-address and inner transaction-id, the peer-address standing
  where ADR 0040 point 8 named the client MAC, which no Relay-reply
  carries (rfc6939 6); the reply's Client Identifier is checked
  against the record's DUID. Recorded for Brandon with the #204
  handover.
- The proxy's floor of 30 seconds before it answers a silent
  upstream's lease with lifetimes 0, and the 1232 octet Relay-forward
  budget, are mechanism constants recorded in the #204 section; a
  leaf for either waits for a deployment that needs it.
- The lab commits no entity-disruptive change over gNMI yet: gnmic
  carries no SetOptions extension. The family toggle is hitless by
  design, so tests/17 needs none; the day a suite needs one, a small
  gNMI client in tests/lib is the tool.
- The per-SGRP UP-wide announce budget (ADR 0037) now shared by the
  ARP and NA entries.
- A DHCPv6 line id reaches the server only inside a Relay-forward
  (rfc9915 21.18, rfc4649 4), so a v6-only subscriber behind an access
  node that is not an LDRA cannot be named by `$remote-id$`: tests/04's
  DEV-2 Solicit is refused for its empty username while its DISCOVER is
  refused for the disabled user, and the IPv6 half of a dual-stack
  subscriber rides the DISCOVER's admission (ADR 0040 point 2). #204's
  LDRA carries the Interface-Id and Remote-Id; a v6-only deployment
  without one names its subscribers by MAC or by RADIUS.
- bngblaster 0.9.30 ignores zero lifetimes and a status code inside an
  IA on a Reply (bbl_dhcpv6.c, validate_ia) and solicits again only at
  its own lease expiry, so the retired-arm answer of the family sweep
  is proven by `TestRenewExtendsNoBindingAndRetires` and the scripted
  client, and tests/17 waits for the client's lease to run out before
  the family comes back.
- A unicast client message to the gateway's global address never
  reaches the CP: bng-ipoe-input6 drops a link-local source bound off
  the link first (rfc4291 2.5.6, ADR 0042 point 3), counted there; to
  the gateway's link-local it is punted and the CP's validation drops
  it (rfc9915 16). tests/15 asserts both.
