# Research note: the NIC qualification matrix (dataplane ports, the M2 qualified-hardware list)

Written before implementation, per ADR 0024.

- Issue: vbng #506
- Phase 1 step or work package: M2, the qualified-hardware list
  (todo.md standing items, "NIC hardware qualification matrix";
  design/v0-parity-plan.md work package 12)
- Feeds ADRs: 0068

## Question

M2 ships a list of hardware osvbng is qualified on, and nothing records
what each NIC and driver does with subscriber traffic. A UP's worker
spread depends on what the NIC hashes: if it does not hash a QinQ or
a PPPoE frame, every such frame of a port arrives on one queue and
one worker carries the port's whole upstream. ADR 0052 keeps these
facts out of the model on purpose (DPP-28), so without the matrix a
deployment's sizing is a guess and "qualified" has no meaning an
operator can hold us to. This note measures the NICs on the hosts we
have, says what could not be measured, and puts to Brandon what
"qualified" requires and which rows block a NIC.

## Sources read

- research/vpp-dataplane-performance.md, "Concurrency doctrine" rule 4
  and "Deployment documentation and hardware qualification".
- research/dataplane-port.md, DPP-15, DPP-20, DPP-22, DPP-23, DPP-28
  and option 7.
- ADR 0052 and its amendment of 2026-11-10 (the X520's VF filter, the
  MAC pool, the PF's MTU and all-multicast rules, patch 0004).
- design/test-hosts.md.
- research/specs/dpdk/nic-ixgbe.md ("RSS isn't supported when QinQ is
  enabled"), nic-mlx5.md (the feature tables naming symmetric RSS and
  configurable RETA), nic-features.md (the Inner RSS and RSS reta
  update rows), nic-iavf.md (queue pairs per VF).
- VPP dpdk plugin at the pin (osvbng-vpp 94f8d08): device/init.c 395-396
  (`rss_hf` is IP, UDP and TCP), 575-587 (masked by the device's
  `flow_type_rss_offloads`), 714-719 (rss-queues).
- DPDK 26.03.0 as VPP builds it: drivers/net/intel/ixgbe/ixgbe_ethdev.c
  3977-4032 and 4106-4124 (`dev_info` of the PF and the VF).
- The affinity block of every plugin's main header in osvbng-vpp at the
  pin: bng_ipoe.h, bng_pppoe.h, bng_srg.h, bng_punt.h, bng_qos.h,
  cgnat.h.
- Measurements of 2026-11-27 on hw-x520 and hw-mlx5, method below.

Not read: the 82599 datasheet (not in the corpus; the register names
below are DPDK's and ethtool's), any i40e, ice or iavf hardware.

## Method

`dpdk-testpmd` from the VPP build's own DPDK (the
`osvbng-vpp-work` volume, `install-vpp-native/external/bin`), so the
driver code is byte for byte what VPP links. Four receive queues,
`rxonly`, `set verbose 1`, which prints each packet's queue, its RSS
hash when the NIC gave one, and the hardware packet type.

On hw-x520 the far port (ens2f1, kernel ixgbe) sends twelve frame
shapes with research/nic-qualification/send.py: 32 flows a shape
(the source address and port vary), then the same 32 reversed
(addresses and ports swapped). The source MAC carries shape,
direction and flow, so research/nic-qualification/parse.py groups
the log. Per shape it reports how many frames carried a hash, how
many queues the flows used, and whether a flow and its reverse had
the same hash.

The shapes: untagged IPv4 UDP, IPv6 UDP and IPv4 TCP; one 0x8100 tag
over IPv4 and IPv6; two tags 0x8100, 0x8100 over IPv4 and IPv6; two
tags 0x88a8, 0x8100 over IPv4 and IPv6; a PPPoE session frame (IPv4)
untagged, under 0x8100, 0x8100, and (IPv6) under 0x88a8, 0x8100.

Hosts and versions: the X520 is an 82599 (firmware 0x8000095d,
19.5.12) on kernel 6.8.0-117 ixgbe; the ConnectX-5 Ex (MT28800,
firmware 16.31.1014) is in the mlx5 host on kernel 6.8.0-147.

A figure in a table below is one that was read. A dash is not
measured.

## Measured: device facts

| Fact | X520 PF (net_ixgbe) | X520 VF (net_ixgbe_vf) | ConnectX-5 PF (mlx5_pci) |
| --- | --- | --- | --- |
| Receive queues, maximum | 128 | 4 | 1024 |
| Transmit queues, maximum | 64 | 4 | 1024 |
| RETA size | 128 | none reported | the queue count (4 with 4 queues, 16 with 16) |
| RSS key | 40 bytes | 40 bytes | 40 bytes |
| RSS types offered | ipv4, ipv6 and their tcp, udp and ex forms | the same | ipv4, ipv6, their frag, tcp, udp, other and ex forms, esp, l3 and l4 source-only and destination-only |
| MAC addresses | 127 | 128 by the driver; 48 extra across all VFs of the PF with 63 VFs (ADR 0052 amendment point 4) | 128 |
| Descriptors per queue | 64 to 8192 | 64 to 8192 | up to 32768 |
| Largest receive frame | 15872 | 9728 | 10000 |
| Symmetric Toeplitz by rte_flow | refused ("non-default RSS hash functions are not supported") | refused (no flow API) | validated ("symmetric RSS supported with SORT") |
| rte_flow RSS over two VLAN items | validated; the rule was not created, so its effect is not measured | - | refused ("multiple VLAN layers not supported") |
| rte_flow RSS over a PPPoE session item | - | - | refused ("item not supported") |
| Kernel modules DPDK needs | vfio-pci | vfio-pci, the PF on kernel ixgbe | mlx5_core, mlx5_ib and ib_uverbs; the last two are in `linux-modules-extra` and were absent from the cloud image |

## Measured: what the X520 hashes

Frames of 32 flows that carried a hash, and the queues they used
(four queues). VPP's own setting is the first column: VPP asks for
IP, UDP and TCP and turns no VLAN offload on (DPP-23).

| Shape | PF, as VPP sets it | PF, extended VLAN on | PF, extended VLAN on, outer TPID 0x88a8 | VF |
| --- | --- | --- | --- | --- |
| Untagged IPv4 or IPv6 | 32, four queues | 32, four | 32, four | 32, four |
| One 0x8100 tag | 32, four queues | 32, four | 0, queue 0 | 32, four |
| 0x8100, 0x8100 | 0, queue 0 | 32, four | 0, queue 0 | 0, queue 0 |
| 0x88a8, 0x8100 | 0, queue 0 | 0, queue 0 | 32, four | 0, queue 0 |
| PPPoE session, untagged | 0, queue 0 | 0, queue 0 | 0, queue 0 | 0, queue 0 |
| PPPoE session under two tags | 0, queue 0 | 0, queue 0 | 0, queue 0 | 0, queue 0 |

What the table says:

1. As VPP configures it, the 82599 hashes a frame with no tag or one
   0x8100 tag and nothing else. Every QinQ frame and every PPPoE
   session frame arrives unhashed on queue 0, on the PF and on a VF.
   The hardware packet type shows why: the NIC reports such a frame
   as `L2_ETHER` only, it does not find the IP header.
2. The 82599's extended VLAN mode (`RTE_ETH_RX_OFFLOAD_VLAN_EXTEND`,
   testpmd `vlan set extend on`) makes the PF parse past one outer
   tag of one TPID. With the default outer TPID, 0x8100, 0x8100 is
   hashed on the inner IP header; with the outer TPID set to 0x88a8,
   the 0x88a8, 0x8100 shape is hashed and a single 0x8100 tag no
   longer is. One port hashes one outer TPID. DPDK's ixgbe guide says
   RSS is not supported with QinQ on; on this part and firmware it
   was measured working. VPP has no startup.conf option that sets
   the offload.
3. PPPoE is never hashed, in any mode. The 82599 has no PPPoE parser
   and ixgbe offers no flow rule for it.
4. Hashing is not symmetric with the driver's default key: 0 of 32
   flows had the hash of their reverse. With the key 0x6d5a repeated
   (testpmd `port config 0 rss-hash-key`) 32 of 32 IPv4 flows did, on
   the same queue. VPP exposes no key (DPP-28).
5. A VF has four queues at most, so a VF port spreads over four
   workers at most.

Two side effects found while measuring, both recorded as gotchas in
design/test-hosts.md:

- The extended VLAN bit (CTRL_EXT 0x04000000) and the outer TPID
  survive the device going back to the kernel's ixgbe. The PF was
  left in that mode by one run and a VF under it then received no
  0x8100, 0x8100 frame at all, with the outer VID in its filter. A
  second DPDK run turning the mode off cleared it (CTRL_EXT read
  0x14010000 before and 0x10010000 after).
- The two X520 ports are joined by two unlike optics over fibre, not
  the DAC the host record named, and about one raise of the far port
  in forty leaves the link down until it is raised again (vbng #508).

## Measured: what the ConnectX-5 hashes

Added 2026-11-30 (vbng #509), once the two ports of the mlx5 host were
cabled to each other (1000 of 1000 raw frames each way at 100G). The
method above with testpmd on 0000:01:00.0 (the port stays on
mlx5_core), four queues, `port config all rss ip udp tcp`, and
send.py on the far port enp2s0np1 with `txvlan off`. Firmware
16.31.1014, kernel 6.8.0-151. 32 flows a shape, all 64 frames of
every shape received.

| Shape | Hashed, distinct hashes | Queues the 32 flows used | Hardware packet type |
| --- | --- | --- | --- |
| Untagged IPv4 UDP and TCP | 32, 32 | four (5, 5, 11, 11) | L2_ETHER L3_IPV4_EXT_UNKNOWN L4_UDP or L4_TCP |
| Untagged IPv6 UDP | 32, 32 | four (8, 6, 6, 12) | L2_ETHER L3_IPV6_EXT_UNKNOWN L4_UDP |
| One 0x8100 tag, IPv4 and IPv6 | 32, 32 | four, the untagged spread | as untagged |
| 0x8100, 0x8100, IPv4 and IPv6 | 32, 32 | four, the untagged spread | as untagged |
| 0x88a8, 0x8100, IPv4 and IPv6 | 32, 32 | four, the untagged spread | as untagged |
| PPPoE session, untagged and under either two tag stack | 32, 1 | queue 0 | L2_ETHER |

What the table says:

1. The mlx5 parses past one tag and past two, of either outer TPID,
   with no VLAN offload asked for: a tagged flow has the hash and the
   queue of the same flow untagged. QinQ upstream spreads, which the
   82599 does not do as VPP configures it.
2. A PPPoE session frame is not parsed: the packet type is `L2_ETHER`
   and every such frame carries one constant hash and arrives on
   queue 0. The hash flag is set, so "hashed" alone does not mean
   spread; the distinct hash count does.
3. Hashing is not symmetric with the driver's default key: 0 of 32
   flows had the hash of their reverse, in every IP shape. The
   symmetric Toeplitz the device facts table shows validated was not
   created as a rule, so its effect is not measured.

## Not measured

- Every sub-interface shape, the virtual MAC filter, a link event and
  a switchover on the ConnectX-5 under VPP. A UP cannot attach an
  mlx5 port: ADR 0052 point 6 deferred the kind, and VPP at the pin
  (osvbng-up:local of 2026-11-30) stops at `rte_eal_init failed: Cannot
  allocate memory` with `dev 0000:01:00.0` listed, while testpmd from
  the same DPDK attaches the port inside the same image with VPP's
  EAL arguments. The cause is not found; vbng #519 carries it.
- The ConnectX-5's VFs: SR-IOV is off in its firmware (test-hosts.md).
- iavf, i40e and ice: no such NIC on any host. The issue's "iavf: 16"
  MAC filters is ADR 0052's reading of the driver, not a measurement.
- The sub-interface shapes and the MAC pool on the X520 are not
  measured again here: tests/23-hw-x520 proves them every night
  (every circuit shape on the PF and the VFs, the VF's outer VID
  filter, the 48 entry pool).
- The rate at which one worker carries a port's unhashed upstream.
  That is hw.yml's perf job with an access-side stream, and decides
  how much rows 1 and 3 above cost.
- MPLS on the core side. Downstream to a subscriber arrives on the
  core port as IP or as MPLS; only untagged IP was sent here.

## Requirement ledger

The requirements are ours: no standard says what a NIC must do. The
sources are the documents that already commit us.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| NICQ-1 | A per-NIC matrix records the RSS hash fields available on tagged and QinQ traffic, symmetric hashing, RETA size, maximum queues and ring sizes | vpp-dataplane-performance.md "Deployment documentation and hardware qualification" | n/a | A documentation requirement, met by the tables above: the X520 PF and VF and, since 2026-11-30, the ConnectX-5's device facts and traffic rows |
| NICQ-2 | RSS, symmetric hashing and RETA are qualification facts of a NIC, not leaves of the model | DPP-28 | n/a | A documentation requirement with no code: this note is the record DPP-28 points at and nothing here asks for a leaf |
| NICQ-3 | The matrix records each driver's sub-interface shapes and its MAC filter count | todo.md standing items; ADR 0052 amendment points 1, 2 and 4 | deferred | net_ixgbe and net_ixgbe_vf are proven nightly by tests/23-hw-x520; mlx5 waits for vbng #519 (a UP cannot attach an mlx5 port) and then vbng #509's suite, iavf and i40e for a host that has one |
| NICQ-4 | No plugin's correctness may depend on what a NIC hashes: state has one writer, reached by RSS affinity or by handoff | vpp-dataplane-performance.md concurrency doctrine rules 1 and 4 | n/a | A documentation requirement, read from every plugin affinity block at the pin: bng_ipoe, bng_pppoe, bng_srg and bng_punt act on whichever worker a frame arrives on, bng_qos and cgnat hand off to an owner worker; none names an RSS requirement, so an unhashed shape costs spread and never correctness |
| NICQ-5 | An unqualified NIC runs in a documented degraded mode (fewer effective queues, uneven worker load) | vpp-dataplane-performance.md, the same section | n/a | A documentation requirement, met by design/qualified-hardware.md: the X520 degraded mode is QinQ and PPPoE upstream on one queue per port (ADR 0068 point 3) |
| NICQ-6 | A DPDK port gets one receive queue per forwarding worker | DPP-15 | n/a | A documentation requirement, met by the worker cap column of design/qualified-hardware.md: four on an X520 VF |
| NICQ-7 | The qualified-hardware document cross-references which plugin affinity assumption each NIC can satisfy | vpp-dataplane-performance.md, the same section | n/a | A documentation requirement, met by design/qualified-hardware.md "Plugins": by NICQ-4 every NIC satisfies every plugin |
| NICQ-8 | What cannot be measured on our hosts is stated as not measured | vbng #506 | n/a | A documentation requirement, met by the "Not measured" section |

## Options the spec leaves open, and the choice

Put to Brandon through the question tool on 2026-11-27; he took the
recommendation on each, and ADR 0068 records them. Chosen: 1 (a),
2 (a), 3 (a). A fourth question fixed which rows block a NIC under
1 (a): a circuit shape VPP cannot receive on it, no room for a
group's virtual MAC, a link event not reported within the poll, a
failed switchover. Unhashed shapes, no symmetric hash, the RETA size
and a queue maximum under the worker count block nothing and are
published; the queue maximum is the port's worker cap. The next
issue is the ConnectX-5's qualification, vbng #509, which waits for
the two ports of the mlx5 host to be cabled to each other.

1. **What "qualified" requires.**
   (a) A correctness gate and a published spread. A NIC and driver is
   qualified when a hardware suite on a host of ours proves every
   circuit shape, the virtual MAC filter, the link events and a
   switchover on it, nightly. What it hashes is published per shape
   beside the row and blocks nothing.
   (b) The gate of (a), and the NIC must also hash QinQ and PPPoE.
   Nothing we have measured passes: the 82599 never hashes PPPoE.
   (c) A list of what was tried, with no gate.
2. **The unhashed QinQ and PPPoE upstream on the X520.**
   (a) Recorded as the NIC's degraded mode: a port's QinQ and PPPoE
   upstream is one worker's, with the measured rate once hw.yml's
   perf job has it. Reopened when that rate is below what a
   deployment needs.
   (b) A patch to VPP's dpdk plugin that turns extended VLAN on for a
   port and sets its outer TPID. It fixes QinQ on the PF for one
   outer TPID a port, does nothing for PPPoE or for a VF, and leaves
   a mode in the NIC that outlives the driver.
   (c) A software spread: a node on the access port that hashes the
   inner headers and hands the frame to a worker. It fixes every
   shape on every NIC and costs a handoff on every upstream packet.
3. **The ConnectX-5's row.**
   (a) Listed as not qualified, device facts only, until its traffic
   rows are measured; that needs the two ports of the mlx5 host cabled to
   each other, or a second host in service.
   (b) Listed as qualified on the device facts and tests/22, which
   uses no NIC.
4. **Where the list lives.** A design doc,
   design/qualified-hardware.md, with one row per NIC and driver and
   this note as its evidence. Made in Brandon's place.

## v0 behavior and audited defects

v0 had no qualified-hardware list and no matrix. Its defects that
touch this ground are in research/dataplane-port.md and are not
repeated by anything here: V0-DPP-7 (one receive queue per DPDK port
whatever the workers, so RSS never mattered) and V0-DPP-14 (hardware
VLAN strip turned on). v0 never ran on a VF with QinQ (ADR 0052,
context).

## Oracles and real equipment

- testpmd at DPDK 26.03.0 is the oracle for what the NIC does; VPP
  reads the same `dev_info` and asks for IP, UDP and TCP.
- The kernel's ixgbe is the sender. A raw socket sends the tag stack
  as written once `txvlan` is off.
- The X520's VF filter, the PF's MTU rule and all-multicast rule are
  ADR 0052's and are not re-measured.
- bngblaster was not used: the probe needs a known flow in each
  shape and its reverse, which a raw sender gives in sixty lines.

## No-lock-in and resilience answers

- A second access protocol or transport: the matrix is per frame
  shape, so a new encapsulation is a new row and a new probe shape,
  nothing else.
- A non-VPP UP: the list is per NIC and driver under VPP's dpdk
  plugin. Another dataplane has its own column; nothing in the
  contract carries a matrix fact (DPP-28).
- Hardcoded policy: none. Whether a NIC is used is the operator's
  choice; the list says what we proved.
- Resilience: the matrix changes nothing a member projects and
  nothing on a state change. The one resilience fact in it is the MAC
  filter count, which bounds the groups a port can be active for
  (DPP-20, proven by tests/23 on the X520).

## Exit

- This note, ADR 0068 and design/qualified-hardware.md with its
  first rows.
- No code: no row showed a defect in osvbng. The defect found on the
  way was the host's link, fixed in the suite's fixture by vbng #508.
