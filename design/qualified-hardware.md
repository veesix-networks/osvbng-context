# Qualified hardware

The NICs and drivers osvbng is qualified on, and what each does with
subscriber traffic. ADR 0068 says what the word means: a row is
qualified when a hardware suite on a host of ours proves every
circuit shape, the virtual MAC filter, the link events and a
switchover on it, every night. What a NIC hashes is published here
and blocks nothing. The evidence for every figure is
research/nic-qualification-matrix.md; a dash is not measured.

A NIC that is not in this file has not been measured. That is a
different thing from "not qualified".

## The list

| NIC | Driver | Status | Proven by | Worker cap a port | MACs for virtual MACs | Circuit shapes |
| --- | --- | --- | --- | --- | --- | --- |
| Intel X520 (82599), PF | net_ixgbe | Qualified | tests/23-hw-x520, nightly on hw-x520 | 128 queues offered; the most RSS spreads over is not measured (four were) | 127 | Every shape |
| Intel X520 (82599), VF under the kernel's ixgbe | net_ixgbe_vf | Qualified | tests/23-hw-x520, nightly on hw-x520 | 4 | 48 across all VFs of the PF, with 63 VFs | Every shape; the VF filters by the outer 802.1Q VID, an 802.1ad outer tag passes as untagged (ADR 0052 amendment of 2026-11-10) |
| Mellanox ConnectX-5 Ex (MT28800), PF | mlx5_pci | Qualified | tests/44-hw-mlx5, nightly on hw-mlx5 | 1024 queues offered | 128 | Every shape |

## What each hashes

Measured with four queues, as VPP configures the port (IP, UDP and
TCP; no VLAN offload). "Spread" is hashed across the queues; "one
queue" is unhashed, on queue 0.

| Frame shape | X520 PF | X520 VF | ConnectX-5 |
| --- | --- | --- | --- |
| Untagged IPv4 or IPv6 | Spread | Spread | Spread |
| One 0x8100 tag | Spread | Spread | Spread |
| 0x8100, 0x8100 | One queue | One queue | Spread |
| 0x88a8, 0x8100 | One queue | One queue | Spread |
| PPPoE session, any tags | One queue | One queue | One queue |
| The calls of one L2TP tunnel, any tags | One queue | One queue | One queue |
| Symmetric (a flow and its reverse on one queue) | No | No | No |
| RETA size | 128 | None reported | The queue count |

## Degraded modes

- **X520, PF and VF: QinQ and PPPoE upstream on one worker.** An
  access port carrying two tags or PPPoE delivers all of that
  upstream to one queue, so one worker carries it whatever the worker
  count. Downstream arrives on the core port as IP and spreads. The
  rate one worker carries joins this line from hw.yml's perf job on
  the next `v*` tag (ADR 0068 point 3).
- **X520 VF: four workers a port.** A VF has four queues.
- **ConnectX-5: PPPoE upstream on one worker.** The mlx5 hashes on
  the IP header under no tag, one tag and both QinQ shapes; a PPPoE
  session frame arrives on queue 0 with one constant hash, under any
  tags (measured 2026-11-30, testpmd, as the other columns).

The table above is the cards as VPP alone configures them. What the user
plane adds, and what is then the card's, the kernel's or a worker's to do,
is docs/hardware/spreading.md of osvbng, kind by kind and card by card,
with every cell measured or a dash:

- ADR 0130: rules that spread what a card reads no IP in by MAC address,
  on a ConnectX and an X710, and an 82599's double VLAN mode.
- ADR 0119: a PPPoE session's frames to its owner, by the card's rule or
  in software.
- ADR 0131: the calls of one L2TP tunnel by session id. A ConnectX behind
  any tags; an X710 untagged, behind one tag and behind the one two tag
  layout its port asks for; an 82599 a rule a call, 2,047 over IPv4; an
  af_packet port by the kernel. What none of them reads is spread at
  receive by bng_l2tp.

## Plugins

No plugin depends on what a NIC hashes. bng_ipoe, bng_pppoe, bng_srg
and bng_punt act on whichever worker a frame arrives on; bng_qos and
cgnat hand a packet off to its owner worker. bng_l2tp works a
call's data on its bucket's worker and hands it there when it arrives
elsewhere (ADR 0131). Every NIC above
satisfies every plugin's affinity statement; what differs between
NICs is the spread, never the behaviour.

## Host prerequisites

- X520: vfio-pci; for VFs the PF stays on the kernel's ixgbe at its
  maximum MTU and all-multicast, which the node unit sets (ADR 0052
  amendment points 6 and 7).
- ConnectX-5: the port stays on its kernel driver and reaches the
  pod as a device plugin resource with `isRdma` and its netdev beside
  it (ADR 0052 amendment of 2026-11-30; osvbng deploy/helm/README.md,
  "Mellanox ConnectX ports"). The kernel's mlx5_core with mlx5_ib and ib_uverbs. On
  Ubuntu's cloud image the last two are in `linux-modules-extra`,
  which `linux-virtual` does not depend on: install
  `linux-image-generic` so every kernel brings them (the mlx5 host lost
  both at a kernel update on 2026-11-30).
- ConnectX-5: each receive queue takes 8192 packet buffers, a queue
  per worker (the mlx5 PMD reserves eight descriptors a packet, so
  the driver renders `num-rx-desc 8192` for a ring of 1024 packets;
  ADR 0052 amendment of 2026-12-03, MLX-15). A UP with workers on a
  ConnectX port sets `packet-buffers` above that or its launch is
  refused. What a full ring drops is in no counter on this card:
  `out_of_buffer` does not exist before ConnectX-7.

## Adding a row

A host with the NIC (tests/hw/host-setup.sh, runner-setup.sh, a row
in test-hosts.md), the probe of research/nic-qualification for the
hash table, and a hardware suite in hw.yml's list for that host. The
row is qualified when the suite is green on the nightly.
