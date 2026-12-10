# Research note: VXLAN access at scale (50,000 subscribers inside one terminator)

Written with the measurements, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08), its seventh item
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: 0010 (amendment of 2026-12-10)

## Question

What does a box do when 50,000 subscribers reach it inside a VXLAN
tunnel instead of on a port: how fast do they come up, how fast are
they released, and what does the tunnel add. tests/51 and tests/52
carry four sessions; tests/55-scale-mlx5 had never carried a
terminator.

## Sources read

- osvbng at cc7eca97: `internal/cpri/server.go` (`Inject`, `Stream`),
  `internal/cpri/queue.go` (`dropQueue`), `internal/cpri/client.go`,
  `internal/dataplane/vpp/driver.go` (`Inject`, `framedInject`, the
  egress ring), `internal/cp/pipeline/punts.go` and `state.go` (the
  drops list).
- osvbng-vpp at c1f6c6e: `plugins/bng_punt/bng_punt_shared.h` (the
  punt and egress rings, 4,096 descriptors each by default), patch
  0009.
- ADR 0010 and its amendment of 2026-10-30 (one punt queue on the UP,
  4,096 frames), ADR 0091, ADR 0099, design/vxlan.md.
- rfc8200 8.1 (an IPv6 UDP checksum of zero is discarded by the
  receiver; a sender whose sum is zero sends all ones).
- bngblaster 0.9.30 as the oracle, behind a Linux VXLAN device.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VM 124) with a new wave: half
IPoE (dual stack) and half PPPoE on two circuits inside the terminator
`vx-scale` (VNI 10155, the VTEP the group's local address 192.0.2.1).
The underlay is an uplink on VLAN 10 of the ConnectX-5's port, the
port the other waves' circuits sit on, so the encapsulated frames
arrive on a real NIC and are spread over the workers by its RSS of the
outer header. The subscribers container is the leaf: a Linux VXLAN
device bridged to a veth whose far end is bngblaster's access
interface. `-v rate:5000 -v outstanding:10000`, osvbng cc7eca97. The
comparison is the suite's mixed wave at 50,000, the same subscribers
on the port.

M1. **The wave holds at the first try.** 1,000, 10,000 and 50,000
held. Twelve waves of 50,000: full and installed in 30 to 42 s,
released in 11 to 15 s. The same subscribers on the port, five waves:
27 to 32 s, released in 11 to 15 s.

M2. **The dataplane loses nothing and the tunnel costs nothing that
shows.** Four waves with every hop counted: bngblaster sent 608,880 to
639,809 frames and `vxlan4-input` decapsulated the same number, to the
frame; VPP transmitted 597,262 to 643,551 on the port and the leaf's
VLAN device received the same number. `vxlan4-input` is 460 to 510
clocks a packet. The interface "drops" of a circuit are its punts,
on a port and in a tunnel alike. One worker took 70 percent of the
frames: the leaf's source port is a hash of the inner frame, and the
PPPoE half hashes on MACs alone.

M3. **The oracle's reader was short, not the box.** In three of the
first four counted waves bngblaster read 107 to 1,882 frames fewer
than the leaf's veth delivered. With `io-slots` 32768 in the wave's
configuration it read every one (three waves).

M4. **bngblaster sends a DHCPv6 Solicit with a UDP checksum of zero
now and then.** Three in one wave of 85,601 DHCPv6 frames, captured on
the veth before the leaf. The control plane refuses each (rfc8200 8.1,
`dhcpv6 punt not parseable`), and the client asks again 5 s later. It
is the oracle's, on a port as in a tunnel, and it is not what made a
wave slow: a wave of 40 s had none.

M5. **The slow waves lost replies inside the control plane.** A
capture of both directions at the leaf in a wave of 40 s, read for the
last sessions to complete: a PPPoE subscriber sent its CHAP Response
at 23.084 s and received no Success; the first IPCP and IP6CP
Configure-Requests the control plane sends behind the Success were
missing too, and their retransmissions (ids 5 and 6) arrived four
seconds later. bngblaster sent the Response again at its 10 s timeout
and the session completed at 38.1 s. Three frames written for one
subscriber in the same instant, gone together, with every frame VPP
transmitted accounted for (M2) and no `inject failed` at the agent.

M6. **The control plane's send queue toward a UP was 256 frames and
shed its oldest uncounted.** `cpri.Server` queues every frame for a UP
behind one goroutine that calls the stream's Send; 32 punt workers
fill it. The drop count was read by nothing. Counted (a build that
puts it in subscriber-management/drops): 2,771, 767, 466 and 609
frames shed in four VXLAN waves, none in three port waves on the same
build. A `clear circuit` of the leftovers of a killed wave shed
32,614.

M7. **Neither side was out of CPU.** A wave sampled each second: the
agent 52 percent of its one CPU on average (84 at most), the control
plane four cores of sixteen. The port wave's figures were the same.
The queue overflows on bursts, not on a sender that cannot keep up.
Why the tunnel's waves burst more than the port's was not found; M2's
70 percent on one worker, which hands the control plane its punts in
larger groups, is the candidate.

M8. **At 4,096 nothing is shed.** The send queue at bng_punt's egress
ring depth: five VXLAN waves full in 33, 33, 29, 32 and 32 s with no
frame shed, the port wave 30 s. 50,000 held inside the tunnel and the
PPPoE circuit cleared at once: 25,000 clients saw their session end
within 5 s, none shed.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| VAS-1 | The control plane's send queue toward a UP holds as many frames as the dataplane's egress ring takes, 4,096, and sheds the oldest of any more | M6, M8; ADR 0010 amendment of 2026-12-10 | done | TestServerCountsTheFramesItsSendQueueShed |
| VAS-2 | Every frame shed there is counted over the server's life, past the end of the stream that shed it, and is a reason of subscriber-management/drops once there is one | ADR 0010 "counters in both directions"; M6 | done | TestServerCountsTheFramesItsSendQueueShed; TestInjectDropsAreInTheDropsList |
| VAS-3 | One wave of 50,000 subscribers inside a VXLAN terminator, half IPoE and half PPPoE, holds at the defaults: the dataplane holds every session, none after the release, and no frame shed toward the UP | M1, M8 | done | tests/55-scale-mlx5 "IPoE And PPPoE Subscribers Inside A VXLAN Tunnel Ramp Until A Wave Does Not Hold", three consecutive runs (Exit) |
| VAS-4 | No wave of the scale suite holds if the control plane shed a frame on its way to the UP | M5, M6 | done | tests/55-scale-mlx5 `frames_shed`, every wave (Exit) |

## Options the spec leaves open, and the choice

TR-459 leaves the CPRi's queues to the implementation. ADR 0010 chose
bounded queues that shed the oldest frame, with counters in both
directions.

(a) **The egress ring's depth, counted** (chosen). What the amendment
of 2026-10-30 did for the other direction, for the reason it gave. It
is within ADR 0010, so it was not put to Brandon as a decision.

(b) **Make the producers wait.** A full queue would hold the punt
workers and the overload would arrive at the punt queue, where ADR
0099 sheds what starts a session first. One UP whose stream stalls
would then hold workers that serve every UP. Not while a queue of the
ring's depth sheds nothing.

(c) **Several frames a message.** A contract change for a bound that
(a) does not reach.

## v0 behavior and audited defects

v0's pseudowire headend was never measured beyond a lab's handful of
sessions.

## Oracles and real equipment

bngblaster's reader loses frames behind a veth at its default ring
(M3) and sends a zero UDP checksum over IPv6 about once in 30,000
DHCPv6 frames (M4). A Linux VXLAN device hashes the inner frame into
the outer source port, on MACs alone when the inner frame is not IP,
which is every PPPoE frame. No vendor leaf has been on the bench.

## No-lock-in and resilience answers

The queue is the CPRi server's, below every access protocol, transport
and dataplane. A backup member's frames wait in the same queue of its
own stream. Nothing is persisted and a takeover starts with empty
queues, as before.

## Exit

tests/55-scale-mlx5 whole at `-v waves:50000 -v rate:5000 -v
outstanding:10000` on VM 124, the VXLAN wave among its cases and
`frames_shed` zero in every wave, three consecutive runs at the
defaults with every case passing; tests/51 and a PPPoE suite green.

As built (osvbng with ADR 0010's amendment of 2026-12-10), three
consecutive runs at the defaults, 11 of 11 each and no frame shed in
any wave. The VXLAN wave of 50,000 full in 33, 33 and 33 s, installed
in 34, 34 and 33 s, released in 11 s each time. The others beside it,
installed: IPoE 27, 26, 25 s; PPPoE 52, 51, 48 s; IPoE with NAT 28,
31, 32 s; L2TP 71, 69, 66 s; 100,000 mixed 81, 77, 77 s.
tests/51-vxlan-access 15 of 15 on the same images.
