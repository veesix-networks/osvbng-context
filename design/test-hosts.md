# Test hosts

The machines the project's own runners use for what a contributor's
laptop cannot do: every lab suite, real NICs (PF and VF passthrough,
DPDK drivers), NUMA and line rate, and the PR gate of every repository
(ADR 0053, ADR 0063, ADR 0094, ADR 0107). They are veesix ::networks'
machines and not reachable by contributors; a contributor runs the same
suites on any Linux host with Docker and containerlab (CONTRIBUTING.md
in osvbng), and can deploy the same lab on their own hardware with
osvbng-dut. Addresses and the nodes' day-to-day state are kept
privately by the maintainers.

## Nodes

Every machine is a generic node: Debian 13 installed by hand, then
everything else by Ansible from veesix-networks/osvbng-dut (ADR 0107).
Its inventory (`inventory/lab/hosts.yml`) is the source of truth for
what each node carries: NICs by PCI address, virtual functions per
port, disks, the runners and their labels, and the cables. This table
is a summary of it.

| Node | ADR 0107 role | Hardware | Test NICs | Runners (repository: labels) |
| --- | --- | --- | --- | --- |
| osvbng-dut-2 | node A: one acceptance box and the rig's machinery | HPE DL360 Gen10, 2x Xeon Gold 5120, 188 GB | Intel X520 2x10G (82599, ixgbe), ConnectX-5 Ex 2x100G | osvbng: `vbng-lab`, `vbng-hw`, `numa2`, `nic-x520`, `nic-cx5`; osvbng: `vbng-ci`; osvbng-vpp and osvbng-context: `vbng-ci` |
| osvbng-dut-1 | node B: the other acceptance box, powered off whole for a box failure | HPE, 2x Xeon Gold 5120, 188 GB | ConnectX-5 Ex 2x100G, Intel X710 2x10G (i40e) | osvbng: `vbng-hw`, `numa2`, `nic-cx5`, `nic-x710`; osvbng: `vbng-ci` |

Both run Debian 13's kernel 6.12 with `intel_iommu=on iommu=pt`, 4096
2 MiB pages, vfio-pci, mlx5_ib, ib_uverbs and mpls_router loaded,
Docker, containerlab 0.73.0, helm 4.3.1 and libvirt with KVM. Every
test port has 8 virtual functions at boot (osvbng-dut-vfs.service).
The spare SSDs of each node are striped into `/srv`, which holds
Docker, the libvirt images and the runners' work. The dev box runs no
CI.

The like cards sit in like slots, so a PCI address names a port on
both nodes: the ConnectX-5's ports are 0000:12:00.0 and .1, the 10G
card's 0000:37:00.0 and .1 (the X520's on osvbng-dut-2, the X710's on
osvbng-dut-1).

## Cabling

Every cable crosses the two nodes; none loops a card to itself.

| Link | Role | osvbng-dut-2 | osvbng-dut-1 |
| --- | --- | --- | --- |
| L1 | access | ConnectX-5 port 0 | ConnectX-5 port 0 |
| L2 | core of the load rig (ADR 0112) | ConnectX-5 port 1 | ConnectX-5 port 1 |
| L3 | core | X520 port 0 | X710 port 0 |
| L4 | the hardware suites' return path; tests/60-acceptance's management network while it stands | X520 port 1 | X710 port 1 |

`make cabling` in osvbng-dut checks each cable by LLDP against the
inventory.

L1 and L2 are 100G, so a box on one node has its access and its core
each on a 100G link to a generator on the other. L2 was cabled on
2026-12-15 with 100GBASE-SR4 optics and came up at 100G with RS FEC:
800,000 frames of 8,900 bytes crossed it with none lost, no CRC or
symbol error and no bit corrected by FEC at either end.

## What runs where

- The PR gate (ci.yml) of each repository runs on any of its `vbng-ci`
  runners and takes no host claim.
- nightly.yml (every suite but the NICs' own, and the coverage
  ratchet) and release.yml run on `vbng-lab`, by dispatch and on a
  `v*` tag. The VPP build's `osvbng-vpp-work` and `osvbng-vpp-ccache`
  volumes are named, so a runner's build and a session's `make
  vpp-build` on one node share them and must not run at once.
- hw.yml runs each NIC's suites on a node with that label, one leg at
  a time: `nic-x520` runs tests/22-dpdk-vdev, tests/23-hw-x520 and
  tests/57-host-packages-x520; `nic-cx5` runs tests/44-hw-mlx5 and
  tests/49-box-compose. A pull request runs there only when a writer
  labels it `hw`, and never from a fork (ADR 0094 point 1).
- hw.yml's `acceptance` job runs tests/60-acceptance whole on the
  `nic-x520` node with the other node as box B, after the NIC legs,
  by dispatch and in the release cycle
  (design/m2-acceptance.md, "The release's leg").

## tests/60-acceptance

The M2 acceptance rig takes both nodes at once: box A and the rig's
machinery on osvbng-dut-2, box B on osvbng-dut-1, held as the peer.
Which function of which port each box, bngblaster and the core take,
and L4 bridged as the boxes' management network, are
design/m2-acceptance.md's "The rig". While it stands no hardware leg
runs on either node: L4 is in a bridge, not patched by peer.sh.

## The far end of a hardware suite's port

A suite's port is cabled to the other node, so the suite drives that
node too (tests/lib/peer.sh, over osvbng-dut's `ssh peer`):

- The peer joins the far end of the suite's port to its own 10G port
  1 with tc (an ingress `matchall` redirect each way, a cable through
  a box with no learning), so the frames come back over L4 to this
  node's 10G port 1, where bngblaster or the access bridge has them.
  Both peer ports are promiscuous, at their largest MTU, with VLAN
  strip and filter off; untagged, 802.1Q, QinQ on 0x8100 and 0x88a8
  and 1500 byte frames all pass (measured 2026-12-12 through the X710).
- A carrier case moves the far end, not a local port: the X520's far
  end is the peer's 10G port 0 set down (tests/23), the ConnectX-5's
  is the peer's port 0 forced off 100G (tests/44).
- The peer is held while it is patched, by a host claim of kind
  `peer` naming this node, and given back by the suite's reset. A lab
  on the peer is refused meanwhile; a hardware suite that finds the
  peer held fails naming the holder.

## What the hardware does

X520 facts the suite measured (ADR 0052 amendment of 2026-11-10): the
VF filters by the outer 802.1Q VID and passes 802.1ad as untagged; the
PF caps its VFs' frames at 1518 bytes while its own MTU is 1500, and a
VF's all-multicast works only while the PF is all-multicast (the node
unit sets both); the VFs share one MAC pool of 48 with 63 VFs; a PF
reset (its MTU change, or a carrier loss with transmit pending) needs
each VF restarted (osvbng-vpp patch 0004), and the PF's one notice of it
is lost to a VF busy on its mailbox, which then restarts at its next
refused request (patch 0008, ADR 0052 amendment of 2026-11-30);
`ip link set <pf> vf <n> state auto` makes the PF ask one VF alone to
restart, with no reset and no link change.

- The 82599's extended VLAN mode (CTRL_EXT 0x04000000) and its outer
  TPID survive the device going back to the kernel's ixgbe. A DPDK run
  that sets `vlan set extend on` must set it off before it ends: left
  on, a VF under that PF received no 0x8100, 0x8100 frame. `ethtool -d
  <pf> | grep CTRL_EXT` reads 0x10010000 when clean.
- The X520 and X710 check the optic's coding. The X520 on osvbng-dut-2
  takes its Cisco-coded LR optic through ixgbe's
  `allow_unsupported_sfp` (osvbng-dut sets it); the X710 cannot be
  relied on to and takes Intel-coded optics or DACs.
- An X710 keeps its link up when it is set admin down while its
  `link-down-on-close` private flag is off, which is its default:
  tests/lib/peer.sh turns it on for the time a port is patched.
  Its firmware also runs its own LLDP agent, which takes every LLDP
  frame first; osvbng-dut sets `disable-fw-lldp`. A retail X710 in an
  HPE server needs Virtualization Mode set to SR-IOV in the card's own
  page of System Utilities before it offers virtual functions.
- The ConnectX-5's carrier does not follow the far end's admin state
  (the firmware has KEEP_ETH_LINK_UP): tests/lib/hw-mlx5.sh narrows
  port 0 and its far end to 100G and forces the far end to 40G to drop
  it. Its `reset` gives the card back after a run.
- SR-IOV on a ConnectX-5 is a firmware setting (`mlxconfig` SRIOV_EN
  and NUM_OF_VFS) that needs a reboot; osvbng-dut sets it.
- A mlx5 PF drops frames that miss its steering table
  (`rx_steer_missed_packets`) unless promiscuous; a capture without
  promisc shows nothing even when `rx_packets_phy` counts.
- A probe with the VPP build's own testpmd needs no image: the binary
  is in the `osvbng-vpp-work` volume on every node that built VPP
  (`install-vpp-native/external/bin/dpdk-testpmd`, static).
- tests/44-hw-mlx5 pulls the Multus, generic-device-plugin and SR-IOV
  device plugin images into its k3s node at every run, so the node
  needs registry access during it.
- The lab's SSDs are consumer SATA without power-loss protection:
  fsync on `/srv` p50 0.98 ms, p99 2.8 ms (osvbng-dut README). A
  setup-rate figure from these nodes may be the disk's.
