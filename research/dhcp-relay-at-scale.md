# Research note: DHCP relay at scale (50,000 dual-stack subscribers relayed to a server)

Written with the measurements, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08), its eighth item
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: 0039 (amendment of 2026-12-10), 0010 (amendment of
  2026-12-10, point 17)

## Question

What does a box do as a DHCP relay in both families for 50,000
subscribers: how fast do they come up, how fast are they released,
and what is left behind. tests/14 relays a handful of sessions;
tests/55-scale-mlx5 had never carried a relayed one.

## Sources read

- osvbng at 91438a50: `internal/cp/pipeline/punts.go` (`worker`,
  `Handle`, the class shares), `internal/cp/ipoe/ipoe.go`
  (`HandleFrame`), `relay.go`, `relay6.go`; `tests/lib/dhcp-client.py`.
- osvbng-vpp at c1f6c6e: `plugins/bng_ipoe/bng_ipoe_input.c`,
  `plugins/bng_punt/bng_punt_dhcp.c`; VPP 26.06
  `src/vnet/ip/ip4_forward.c` (ip4-local's checksum and length checks).
- rfc2131 4.1 (a server answers the relay named in giaddr), 4.3.2
  (the RENEWING DHCPREQUEST is unicast to the server), 4.4.5, 4.4.6
  (DHCPRELEASE is unicast to the server); rfc3046 2.1, 2.2; rfc5107 1
  (the same problem stated, and its Server Identifier Override);
  rfc768 (the checksum); rfc8415 18.2.7 (a Release is retransmitted
  until a Reply); TR-459 A.5.1 (the BNG snoops the RENEW).
- ADR 0039, ADR 0010 point 7, ADR 0099; design/dhcpv4-relay-and-proxy.md
  ("The punt", DH4-46, DH4-54); research/dhcpv4-ipoe.md.
- Kea 3 as the server and bngblaster 0.9.30 as the clients.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VM 124) with a new wave: the
IPoE ramp (DHCPv4, DHCPv6 IA_NA and IA_PD) on a circuit
`ac-ipoe-relay` whose profile's mode is RELAY, one Kea behind the core
with its leases in memory, its subnets chosen by the relay's address
(the group's gateways). `-v rate:5000 -v outstanding:10000`, osvbng
91438a50.

M1. **On main 1,000 relayed subscribers take 17 s and do not
release.** 44 a second by bngblaster's count. Kea answered 3,805
DHCPv4 messages where 2,000 were needed and the control plane counted
3,046 `punt queue full: continuing`. After the clients' stop every
session was still held, by the control plane and by the dataplane.

M2. **Every reply of a server lands on one punt worker.** A reply
arrives on the uplink with the core router's MAC as its Ethernet
source, and a frame with no session arrival is queued by its source
(ADR 0010 point 7): one of 32 workers and its share of one queue for
all of them. With a frame from the core side queued by the hash of
its whole payload: 1,000 full in 1 s, 3,000 DHCPv4 messages to Kea
and 2,000 back, 2,000 Relay-forwards and 2,000 Relay-replies, none
shed; 10,000 full in 10 s; 50,000 in 55 s.

M3. **A client's unicast to the server never reaches the control
plane.** After M2's change the sessions still did not end. Kea
received 3,000 DHCPv4 messages where the control plane's own counter
says it forwarded 2,000: the 1,000 DHCPRELEASEs went from the client's
address to Kea's by the FIB (`bng-ipoe-input: IPv4 of a session
forwarded`, 1,000 a wave). bng_punt's DHCPv4 node is reached by local
delivery, and under RELAY the server the client names is not this
node.

M4. **So the relay cuts the subscriber's address at the first
expiry.** Ten sessions on a Kea lease of 60 s (T1 30): the capture of
the Kea link shows each client renewing three times, client address
to server address, and Kea answering. At 40 s the dataplane's session
holds its IPv4 address; at 100 s it holds IPv6 alone. The binding's
expiry is the one the relayed ACK set, and no renewal's ACK passes
the relay (design/dhcpv4-relay-and-proxy.md DH4-46 took the UP to
punt every DHCPv4 frame on the circuit, which it did not).

M5. **tests/14 could not see it.** Its scripted client sent the
DHCPRELEASE to 255.255.255.255, where rfc2131 4.4.6 has it unicast to
the server, and its renewals under RELAY were bngblaster's, whose
sessions the suite never held past a lease.

M6. **With the redirect the wave holds.** bng-ipoe-input hands every
DHCPv4 client message (UDP 68 to 67) to bng_punt's DHCPv4 node
whatever its destination. 1,000 full in 1 s, released in 5 s; 10,000
in 13 s, released in 7 s; 50,000 in 44 and 47 s, released in 56 and
25 s. M4 again: the session holds its IPv4 address at 100 s.

M7. **What bounds the release is the pipeline lock, and the replies
that are shed are the overload order.** The control plane's block
profile in a release of 50,000: 111 s of mutex wait in 10 s, 65 s of
it in `Pipeline.narrow` (the DHCPv6 Release takes the IPv6 arm away)
and 25 s in `Pipeline.terminate` (the DHCPRELEASE ends the session),
both waiting for the pipeline's own lock. In that release Kea saw
357,279 Relay-forwards for 50,000 subscribers: the server's Reply to
a Release is a continuing frame, a worker whose queue is past a
quarter with Releases drops it (ADR 0099 point 5: what ends a session
before what continues one), and the client sends its Release again
(rfc8415 18.2.7). Nothing is left behind. The lock is the track's
item after this one.

M8. **Spread over the workers, two servers' OFFERs raced for one
record.** tests/14, where two Keas answer every request, failed 12 of
38 on M2's change: a proxied client's REQUEST "for an address no
upstream offered". The reply path read the transaction record before
it took the subscriber's lock, for the key the lock needs; on one
worker that was harmless. Two OFFERs handled at once each wrote the
record from their own stale copy and the later write took the earlier
offer out. The record is read again as the key's one holder.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RLS-1 | A frame redirected from the core side is queued by the hash of its whole payload, so the replies of one next hop are spread over the punt workers; every other frame is queued as before | M2; ADR 0010 amendment of 2026-12-10, point 17 | done | TestRepliesFromTheCoreSideAreSpreadOverTheWorkers; TestAnEthernetHeadedPuntIsQueuedByItsSourceAsBefore |
| RLS-2 | A DHCPv4 client message from a session's address, with the session's MAC, is handed to the punt whatever its destination, and is not forwarded, metered or counted as the session's traffic | rfc2131 4.3.2, 4.4.5, 4.4.6; TR-459 A.5.1; M3, M4; ADR 0039 amendment of 2026-12-10 | done | tests/14-dhcp-relay-proxy "A Relayed Renewal Unicast To The Server Passes Through The Relay", "A Release Reaches Kea And The Session Ends" |
| RLS-3 | The same from an address without a session is handed to the punt, not passed to the FIB | M3; rfc2131 4.4.6 | done | tests/06-dhcpv4-client "Inform From An Unknown Client Reaches The CP And Is Answered With Silence" (the `dhcp_no_session` counter) |
| RLS-4 | A message taken that way has its UDP checksum and length checked as ip4-local checks them, and one that fails is dropped and counted | rfc768; VPP ip4-local | done | tests/06-dhcpv4-client "A Client Message With A Wrong UDP Checksum Is Dropped And Counted" (the `dhcp_bad` counter) |
| RLS-5 | A relayed session keeps its address past the first expiry of a lease its client renewed, and ends when its client releases | M4, M6; DH4-46, DH4-54 | done | tests/14 as RLS-2; tests/55-scale-mlx5's relay wave releases |
| RLS-6 | One wave of 50,000 dual-stack subscribers relayed to a server holds at the defaults: the dataplane holds every session, and none after the release | M1, M6 | done | tests/55-scale-mlx5 "IPoE Subscribers Relayed To A DHCP Server Ramp Until A Wave Does Not Hold", three consecutive runs (Exit) |
| RLS-7 | A server's reply acts on the transaction record it reads as the subscriber key's one holder, so the replies two servers send to one request, handled at once, are both recorded | M8; ADR 0039 point 10 | done | TestOffersOfTwoServersHandledAtOnceAreBothRecorded; tests/14-dhcp-relay-proxy "Relayed And Proxied Sessions Come Online With Kea's Address Through up1" |

## Options the spec leaves open, and the choice

rfc3046 2.1 does not require a relay to see a client's unicast
messages; rfc5107 1 names what follows for a relay that keeps state.
TR-459 A.5.1 has the BNG snoop the RENEW. Put to Brandon, 2026-12-10:

(a) **The dataplane hands every DHCPv4 client message of a circuit to
the control plane, whatever its destination** (chosen). Works with
any server. One branch in bng_ipoe's input node.

(b) **rfc5107's Server Identifier Override** in our option 82, so the
server names our gateway and the client unicasts to us. Nothing in
the dataplane, and nothing for a server that does not honour it.

(c) **Both.** Two paths to prove for one result.

How the worker of a frame from the core side is chosen, the same day:

(a) **The hash of the packet** (chosen). No protocol knowledge in the
pipeline core. Two replies for one client may run on two workers; the
per-subscriber lock serializes them and a server's replies to one
client follow each other by cause. What that asked of the frontend
is M8: everything a reply acts on is read under the lock.

(b) **The client the frontend names** (chaddr, the peer address). The
strict order of point 7, for an optional method on every frontend and
a parse on the stream's receive goroutine.

## v0 behavior and audited defects

v0's relay had the same hole: its DHCP punt was the local UDP port,
and its relayed sessions were tracked by a lease the relay never saw
renewed. Not audited further.

## Oracles and real equipment

bngblaster unicasts its RENEWING DHCPREQUEST and its DHCPRELEASE to
the server identifier, as rfc2131 has it, and retransmits a DHCPv6
Release until a Reply. Kea selects a subnet by `relay.ip-addresses`
when giaddr or the link-address is not inside it, and answers a
renewal that carries giaddr to the relay (rfc2131 4.1). The suites'
scripted client broadcast its release until this note; it takes
`--unicast` now. No vendor DHCP server has been on the bench.

## No-lock-in and resilience answers

The redirect is on the circuit's own interface, port, VXLAN
terminator or any later parent alike, and a UP that is not VPP owes
the same: every DHCPv4 frame of a circuit that punts DHCPV4 reaches
the control plane. It needs no contract field. A backup member's
frames are dropped by the driver as every punt of a backup is, and a
switchover moves the relay with the group as before (tests/14). The
worker choice is the pipeline's and no frontend sees it.

## Exit

tests/55-scale-mlx5 whole at `-v waves:50000 -v rate:5000 -v
outstanding:10000` on VM 124, the relay wave among its cases, three
consecutive runs at the defaults with every case passing; tests/14,
04, 06 and 17 green; bng-ipoe-input's Clocks/Packet on the forward
path before and after.

As built (osvbng with the amendments of 2026-12-10 to ADR 0039 and
ADR 0010, osvbng-vpp #50), three consecutive runs at the defaults, 12
of 12 each and no frame shed in any wave. The relay wave of 50,000
full in 44, 43 and 45 s, installed in 44, 43 and 46 s, released in
71, 54 and 32 s. The others beside it, installed: IPoE 28, 23, 25 s;
PPPoE 47, 50, 46 s; IPoE with NAT 27, 26, 32 s; L2TP 68, 66, 67 s;
VXLAN 36, 32, 33 s; 100,000 mixed 68, 87, 76 s. tests/14-dhcp-relay-
proxy 38 of 38, tests/06-dhcpv4-client 13 of 13, tests/04-ipoe-local
14 of 14, tests/17-ipoe-families 11 of 11 on the same images.
bng-ipoe-input's forward path, saturated, the same host: 34.9 clocks a
packet before and 36.2 after, the rig's stream UDP (osvbng-vpp
plugins/bng_ipoe/docs/PERF.md).
