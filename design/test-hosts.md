# Test hosts

The hosts the project's own runners use for what a pull request's
hosted gate cannot do: every lab suite, real NICs (PF and VF
passthrough, DPDK drivers), NUMA and line rate (ADR 0053, ADR 0063,
ADR 0094). They are veesix ::networks' machines and not reachable by
contributors; a contributor runs the same suites on any Linux host with
Docker and containerlab (CONTRIBUTING.md in osvbng). Addresses,
logins and the hosts' day-to-day state are kept privately by the
maintainers.

## Hosts

| Role | Hardware | Test NICs | Runner labels |
| --- | --- | --- | --- |
| The dev box | bare-metal Ubuntu 24.04, kernel 6.8, 24 cores | none | `osvbng-lab` |
| The mlx5 host | a KVM guest, q35 with a virtual IOMMU, 2 sockets x 8 cores bound to the host's two NUMA nodes, 32 GB each; host 2x Xeon Gold 5120 | ConnectX-5 Ex 2x100G passed through, both ports cabled to each other (SR4 over one MPO trunk) | `osvbng-hw`, `hw-mlx5`, `numa2` |
| The X520 host | bare-metal Ubuntu 24.04, HPE DL360 Gen10, 2x Xeon Gold 5120 | Intel X520 2x10G (82599, ixgbe), SR-IOV with 63 VFs per port, the two ports looped by fibre | `osvbng-hw`, `hw-x520`, `numa2` |

The dev box runs nightly.yml (every suite but tests/23, and the
coverage ratchet) at 01:00 UTC on main, on a `v*` tag and by dispatch,
and release.yml on a `v*` tag. The VPP build's `osvbng-vpp-work` and
`osvbng-vpp-ccache` volumes are named, so a runner's build and a
session's `make vpp-build` on one box share them and must not run at
once.

hw.yml runs on the hardware hosts: the X520 host runs tests/22-dpdk-vdev
and tests/23-hw-x520 (the PF and its VFs, rebound and given back to
ixgbe at the end, tests/lib/hw-x520.sh `reset`); the mlx5 host runs
tests/22, tests/44-hw-mlx5 (a pod of the chart on the ConnectX-5 PF, an
af_packet member beside it on the second port) and tests/49-box-compose
(`deploy/box` under Docker Compose, the PF as access0 by PCI address).
Each host is set up by tests/hw/host-setup.sh (docker 27.5.1,
containerlab 0.73.0, helm 4.3.1, 4096 2 MiB pages across both nodes,
vfio-pci, `intel_iommu=on iommu=pt`) and registered by
tests/hw/runner-setup.sh. A pull request runs there only when a writer
labels it `hw`, and never from a fork (ADR 0094 point 1).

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
restart, with no reset and no link change. An admin down of one port
holds the other's carrier down over the loop.

- About one raise of the second X520 port in forty leaves the loop down
  for good, both ends on the kernel's ixgbe (measured 2026-11-27: 40
  raises, 38 up within 0.9 s, one in 3.2 s, one still down after 55 s);
  a second down and up brings it back. tests/lib/hw-x520.sh `far-up`
  raises again when the carrier does not hold. The unlike optics are
  the likely cause, not proven.
- The 82599's extended VLAN mode (CTRL_EXT 0x04000000) and its outer
  TPID survive the device going back to the kernel's ixgbe. A DPDK run
  that sets `vlan set extend on` must set it off before it ends: left
  on, a VF under that PF received no 0x8100, 0x8100 frame. `ethtool -d
  <pf> | grep CTRL_EXT` reads 0x10010000 when clean.
- The mlx5 guest runs with its IOMMU driver off: its virtual IOMMU is
  39 bits wide and, with the driver on, DPDK refuses VPP's memory with
  any PCI port listed (research/mlx5-dataplane-port.md measurements 2
  and 11). host-setup.sh reads the width and keeps it off. No vfio port
  works in that guest while it is; none is needed without SR-IOV.
- The ConnectX-5's carrier does not follow the far port's admin state
  (the firmware has KEEP_ETH_LINK_UP): tests/lib/hw-mlx5.sh narrows both
  ports to 100G and forces the far port to 40G to drop it. Its `reset`
  gives the card back after a run.
- A hypervisor does not expose PCI NUMA locality to the guest: both
  ConnectX-5 ports read `numa_node` -1 there although they are on host
  node 0, so worker placement pins the NIC's queues to guest node 0 by
  hand.
- DPDK's mlx5 driver needs the kernel's mlx5_ib and ib_uverbs, which
  Ubuntu's cloud image leaves in `linux-modules-extra`; without them
  testpmd and VPP say "Verbs device not found". host-setup.sh installs
  `linux-image-generic` and loads both.
- SR-IOV is not enabled in this ConnectX-5's firmware (no
  `sriov_totalvfs`); VFs need `mlxconfig` SRIOV_EN and NUM_OF_VFS, a
  cold boot, and `intel_iommu=on` in the guest for vfio over a virtual
  IOMMU.
- A mlx5 PF drops frames that miss its steering table
  (`rx_steer_missed_packets`) unless promiscuous; a capture without
  promisc shows nothing even when `rx_packets_phy` counts.
- A probe with the VPP build's own testpmd needs no image: the binary
  is in the `osvbng-vpp-work` volume on every host that built VPP
  (`install-vpp-native/external/bin/dpdk-testpmd`, static).
- tests/44-hw-mlx5 pulls the Multus, generic-device-plugin and SR-IOV
  device plugin images into its k3s node at every run, so the host
  needs registry access during it.
- A host that boots with `default_hugepagesz=1G` counts
  `vm.nr_hugepages` in 1 GiB pages; the 2 MiB pages VPP takes are set
  by size (`/sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages`).
  `mpls_router` must be loaded for the MPLS suites.
