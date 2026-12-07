# Research note: mlx5 as a dataplane port kind (the UP's device path for a ConnectX port)

Written before implementation, per ADR 0024.

- Issue: vbng #519 (unblocks vbng #509)
- Phase 1 step or work package: M2, the qualified-hardware list
  (design/v0-parity-plan.md work package 12)
- Feeds ADRs: an amendment of 0052 point 6, to write after review

## Question

A UP cannot use a Mellanox ConnectX port. ADR 0052 point 6 names two
kinds, functions on vfio-pci and af_packet, and left mlx5 "until a
qualification row needs it". vbng #509 is that row: the ConnectX-5 on
hw-mlx5 stays "not qualified" because no hardware suite can bring a
UP up on it. This note says what an mlx5 port needs from the node,
the pod, the image and the driver, what was measured on the mlx5 host, and
what is left for Brandon to choose.

## Sources read

- research/specs/dpdk/nic-mlx5.md: "Flow Steering" (the bifurcated
  driver, lines 108 to 119), the `vf_nl_en` parameter, "Bifurcated
  Driver" (1469 to 1490), the feature table rows for promiscuous,
  multicast promiscuous and multiple MAC addresses (1094 to 1096).
- research/specs/dpdk/linux-drivers.md: the note that a bifurcated
  PMD is not unbound from its kernel driver (31 to 35), "Bifurcated
  Driver" (373 to 396).
- research/specs/dpdk/enable-func.md, "Running DPDK Applications
  Without Root Privileges" (22 to 84).
- research/specs/dpdk/linux-eal-parameters.md, `--iova-mode`;
  eal-prog-guide.md "IOVA Mode Detection".
- research/specs/kubernetes/sriov-network-device-plugin.md (the
  `isRdma` selector, the `mlnx_sriov_rdma` example),
  sriov-network-device-plugin-rdma.md ("Privileges", "Rdma Mounts"),
  cni-host-device.md.
- ADR 0052 with its amendments, ADR 0050 point 10, ADR 0051,
  research/dataplane-port.md (DPP-7, DPP-8, DPP-10, DPP-26, option 6).
- osvbng at 2dfcc2f: internal/dataplane/vpp/dpdk.go (`renderDPDK`,
  `establishDPDK`), launch.go (`renderStartupConf`),
  deploy/helm/osvbng-up (daemonset.yaml's capabilities, networks.yaml),
  deploy/helm/prerequisites, tests/23-hw-x520.
- Measurements of 2026-11-30 on the mlx5 host, method below.

Not read: VPP's rdma plugin source, the mlx5 kernel driver, the
ConnectX-5 firmware notes, QEMU's intel-iommu documentation (the
address width below is the guest's own dmesg line).

## Measured on the mlx5 host (2026-11-30)

ConnectX-5 Ex MT28800, firmware 16.31.1014, kernel 6.8.0-151, both
ports cabled to each other, the image `osvbng-up:local` built by the
hardware nightly of that day (VPP 26.06, DPDK 26.03 static).

1. **The port stays on mlx5_core.** With mlx5_ib and ib_uverbs
   loaded, `dpdk-testpmd -a 0000:01:00.0` attaches it inside the
   image and the kernel netdev enp1s0np0 stays present and up.
2. **VPP as the driver renders it does not start on this VM.**
   `dpdk { dev 0000:01:00.0 { ... } }` stops at `rte_eal_init failed:
   Cannot allocate memory`. The EAL's own lines, read with strace
   since VPP loses them: `alloc_pages_on_heap(): couldn't allocate
   memory due to IOVA exceeding limits of current DMA mask`, `Please
   try initializing EAL with --iova-mode=pa parameter`. The guest's
   virtual IOMMU reports `DMAR: Host address width 39`; the EAL
   selects IOVA mode VA and VPP's addresses are above 39 bits.
   testpmd's are not, which is why it attached. tests/22 passes on
   the same VM because its `no-pci` never scans the PCI bus.
3. **With `dpdk { iova-mode pa }` VPP attaches the port**: 100 Gbps,
   carrier up, two receive queues on two workers, "Mellanox
   ConnectX-4/5/6 Family", max frame 9022, 1024 queues offered.
4. **The netdev must be in VPP's network namespace.** The same
   container with `--network none`: `mlx5_net: Unable to recognize
   master/representors on the multiple IB devices`, `Failed to load
   driver mlx5_eth`, the device unusable. With the host's namespace
   it attaches.
5. **The pod needs NET_RAW beside the chart's four capabilities.**
   With every default capability dropped and NET_ADMIN, SYS_ADMIN,
   IPC_LOCK and SYS_NICE added (daemonset.yaml), and
   `/dev/infiniband/uverbs0` as the only device, the probe aborts:
   `mlx5_common: DevX create TIS failed errno=121`, `mlx5_net: TIS
   allocation failure`. With NET_RAW added it attaches. SYS_RAWIO
   in its place does not help.
6. **Frames of every shape arrive.** 64 frames each of untagged,
   0x8100 0x8100, 0x88a8 0x8100 and PPPoE under 0x8100 0x8100, sent
   to the port's MAC from the far port: 256 received, with no VLAN
   offload configured.
7. **The MAC filter works without promiscuous mode.** 64 frames to a
   unicast MAC the port does not hold: none received. After
   `set interface secondary-mac-address ... add`: 64. After `del`:
   none.
8. **Putting the far port down does not drop the carrier.** With
   enp2s0np1 admin down, enp1s0np0 keeps LOWER_UP in the kernel and
   VPP shows carrier up. On the X520 the same step drops it
   (test-hosts.md). A link event on this host needs another lever;
   which one is not found yet.
9. `rdma system show`: `netns shared`. The verbs devices of both
   ports are visible in every namespace.
10. The card has no SR-IOV (off in firmware), so one PF port is all
    a UP can have on this host; the other port is the far end.
11. **With the guest's IOMMU driver off, VPP starts as the driver
    renders it.** the mlx5 host was rebooted with `intel_iommu=off` in place
    of host-setup.sh's `intel_iommu=on iommu=pt`: no
    `/sys/class/iommu` entry, the EAL selects IOVA mode PA by itself,
    and VPP attaches the port with `uio-driver vfio-pci` in the
    stanza and no `iova-mode`.
12. VPP runs in the container's own network namespace; the
    `dataplane` namespace of up-entrypoint.sh is linux-cp's, for the
    kernel mirror. The port's netdev therefore belongs in the pod's
    namespace, where a Multus host-device attachment puts it.

Added from tests/44-hw-mlx5 on the same host, the pod shape:

13. The SR-IOV device plugin v3.11.0 with `"drivers": ["mlx5_core"],
    "pciAddresses": [...], "isRdma": true` advertises the port and
    hands the pod its address and `/dev/infiniband/uverbs0` alone.
    The host has no rdma_cm or umad device, so none is mounted.
14. The PMD probes with the netdev renamed to the role by the
    host-device attachment. The netdev arrives admin down and the PMD
    raises it.
15. Under containerd the pod's effective set is the runtime's
    default set and the chart's additions, and the default set holds
    NET_RAW: the chart's NET_RAW matters only where the defaults are
    dropped, which measurement 5 is.
16. A pod deleted gives the netdev back under its own name. A node
    container destroyed under a running pod, with no CNI delete,
    returns it named by the role, its old name an altname, at the
    DataplanePort's MTU; tests/lib/hw-mlx5.sh `reset` undoes that.
17. The carrier lever (option 7): the far port's admin state, a
    devlink reload, an unbind of the far port and mstlink do nothing
    (the firmware has KEEP_ETH_LINK_UP). With both ports advertising
    100G only, forcing the far port to 40G with autonegotiation off
    drops port 0's carrier within about 40 ms and holds it down;
    100G with autonegotiation on brings it back in about 4 s.
18. A dot1ad circuit on the af_packet member received nothing until
    osvbng-vpp patch 0007: af-packet-input rebuilt the stripped tag as
    0x8100. Found by the suite's switchover onto up2.

## Requirement ledger

The requirements are the sources' and ours; no protocol is involved.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| MLX-1 | An mlx5 port is never unbound from its kernel driver: the node binds nothing for it and VPP's bind pass must leave it on mlx5_core | linux-drivers.md 31 to 35, 373 to 380; DPP-8 | done | tests/44-hw-mlx5 "VPP Takes The Port Without A Bind Pass, Named By Role": the device on mlx5_core with no override, `dev 0000:01:00.0 { name access0` rendered, the interface a Mellanox ConnectX at 100 Gbps |
| MLX-2 | The node has mlx5_core, mlx5_ib and ib_uverbs loaded before the UP starts, and the node prerequisites say so | nic-mlx5.md "Bifurcated Driver"; measurement 1; design/qualified-hardware.md "Host prerequisites" | n/a | A documentation requirement, met by deploy/helm/README.md "Mellanox ConnectX ports" step 1 and tests/hw/host-setup.sh, which loads both modules at boot |
| MLX-3 | The port's kernel netdev is in the UP's network namespace when VPP starts; a UP whose namespace lacks it refuses the port's `DataplanePort` by name and carries on with its other ports | measurement 4; DPP-6, DPP-26 | done | tests/44-hw-mlx5 "The Host-Device Attachment Moves The Port's Netdev Into The Pod Under Its Role Name" and "The Netdev Is Back On The Node When The Pod Is Gone And The Next Pod Takes The Port"; the refusal of a port VPP does not hold is DPP-6's and unchanged, TestEstablishDPDK ("a new VPP life where the PCI device failed its setup") |
| MLX-4 | The UP reaches the verbs device (`/dev/infiniband/uverbsN`) of its port and no other device, unprivileged, through a device plugin resource and never a hostPath or `privileged` | sriov-network-device-plugin.md `isRdma`; sriov-network-device-plugin-rdma.md "Rdma Mounts"; DPP-7 | done | tests/44-hw-mlx5 "The Pod Is Unprivileged With The Chart's Five Capabilities And Its Port's Verbs Device Alone": no privileged flag, no hostPath, /dev/infiniband holds uverbs0 alone |
| MLX-5 | The UP learns the port's PCI address from the pod, one address per role's resource, as for a vfio port | DPP-10 | done | tests/44-hw-mlx5, the device plugin case: the node's allocatable veesix.net/access0 is 1 and the pod's PCIDEVICE_VEESIX_NET_ACCESS0 is 0000:01:00.0 |
| MLX-6 | A pod with an mlx5 port holds NET_RAW beside the chart's four capabilities (IPC_LOCK among them, for the verbs memory registration); a pod without one holds the four and no more | sriov-network-device-plugin-rdma.md "Privileges"; measurement 5 | done | scripts/check-helm.sh (NET_RAW in the mlx5 render and in no other) and tests/44-hw-mlx5 "The Pod Is Unprivileged With The Chart's Five Capabilities And Its Port's Verbs Device Alone". That NET_RAW is the capability the probe needs is measurement 5; containerd's default set already holds it, so the pod case does not show it |
| MLX-7 | The port is named or down, as every kind: attached at launch, admin down until its `DataplanePort` applies | DPP-26 | done | tests/44-hw-mlx5 "VPP Takes The Port Without A Bind Pass, Named By Role" and "Both Members Converge" |
| MLX-8 | A group's virtual MAC is a unicast filter entry of the port, added when the member turns active and removed when it turns backup, with promiscuous mode off | nic-mlx5.md 1094 to 1096; ADR 0034; measurement 7 | done | tests/44-hw-mlx5 "The Active Member's Port Receives The Virtual MAC And Drops A Stranger's", "The Backup Member's Port No Longer Receives The Virtual MAC", "The Filter Entry Returns With The Group": 500 and 0, 0 and 500, 500 and 0 of 500 probes, promiscuous off |
| MLX-9 | Every circuit shape (untagged, one tag, both QinQ stacks, inner-any, PPPoE under each) is received and sent on the port with no VLAN offload | DPP-23; measurement 6 | done | tests/44-hw-mlx5 "Every Circuit Shape Is Programmed On Both Members", "Subscribers Come Online Through The mlx5 Port On QinQ, Dot1ad And A Single Tag", "The Port Transmits From The Virtual MAC With Each Circuit's Tags", "An Inner-Any Circuit Receives Every Inner Tag Under Its Outer VID" |
| MLX-10 | A link loss on the port is reported within the 100 ms poll (R-117) | DPP-19; measurement 8 | done | tests/44-hw-mlx5 "A Carrier Loss Is The Port's Link Down Within The Poll": the down acted on 0.085 s after the lever, the lever's own call included |
| MLX-11 | The kernel netdev of a port VPP holds stops receiving unicast for the port's MAC; nothing of ours reads traffic from it or configures an address on it | nic-mlx5.md 108 to 119 | n/a | A documentation requirement, met by deploy/helm/README.md "Mellanox ConnectX ports" step 3; nothing of ours configures the netdev |
| MLX-12 | A node whose IOMMU address width is under VPP's virtual addresses (a guest with a 39 bit virtual IOMMU) is either refused with that named or served with IOVA mode PA; the UP never fails its start with "Cannot allocate memory" unexplained | measurement 2 and 3; linux-eal-parameters.md `--iova-mode` | n/a | Decided as a node fix with no code (ADR 0052 amendment of 2026-11-30, point 6): the README's step 5 names the limit and both fixes, and tests/hw/host-setup.sh leaves the IOMMU driver off on such a guest |
| MLX-13 | The UP image carries what the mlx5 PMD needs at run time and nothing is fetched at start | measurement 1 and 3 | done | tests/44-hw-mlx5: the pod of the shipped image attaches the port with no package added |
| MLX-14 | The mlx5 PF's row of design/qualified-hardware.md reads Qualified only when a hardware suite on hw-mlx5 proves MLX-8, MLX-9, MLX-10 and a switchover nightly | ADR 0068 point 1 | done | tests/44-hw-mlx5 in `HW_SUITES_MLX5` of .github/workflows/hw.yml: the filter, the shapes, the link event and the switchover in both directions |
| MLX-15 | A receive queue of the port holds 1024 packets: with scatter for VPP's 9000 octet default MTU the PMD reserves eight descriptors a packet, so the queue is given 8192, and a buffer pool the rings fill is refused by name | DPDK 26.03 mlx5_rxq.c (the SGEs of a full packet rounded to a power of two, elts_n / sges_n packets a queue); nic-mlx5.md "out_of_buffer statistics are not available"; measured on the mlx5 host on 2026-12-03 (128 of 500 with VPP stopped) | done | vbng #552: `TestMlx5PortGetsItsReceiveRing`, `TestPCIKernelDriver`; tests/44-hw-mlx5 "The Receive Ring Holds A Burst That Arrives While VPP Is Away" |

## Options the spec leaves open, and the choice

Put to Brandon through the question tool on 2026-11-30. He took the
recommendation on 1, 2 and 6. On 5 he chose (a), the host fixed, and
had it done from the guest: the mlx5 host's IOMMU driver off (measurement
11), since the session could not reach the hypervisor. 3 was not asked: 2
(a) settles it, a role with both a resource and a device is the
bifurcated kind, and the driver renders it as any PCI port. 4 and 7
are the implementation's to measure.

1. **The device path.**
   (a) DPDK's mlx5_pci through the dpdk plugin the UP already loads.
   One port code path in the driver (`renderDPDK`, `establishDPDK`),
   the PMD already in the image, measured attaching. The qualified
   row is already named mlx5_pci.
   (b) VPP's rdma plugin (`rdma_plugin.so` is in the image). A second
   driver path, a second create call, its own queue and MAC handling,
   none of it read or measured.
   Recommendation (a).
2. **How the pod gets the port.** An mlx5 port needs both things the
   chart already knows how to give, one each for the other kinds.
   (a) A port with a `resource` and a `device`: the device plugin
   resource with `isRdma: true` gives the PCI address and mounts the
   verbs device (as a vfio port's resource gives its address and
   group), and the Multus host-device attachment moves the netdev in
   (as an af_packet port's does). No new mechanism, two existing ones
   on one port.
   (b) The device plugin alone, with a CNI of its own (sriov-cni or
   rdma-cni) moving the netdev. A component the node does not have
   today.
   (c) The pod on the host's network namespace. Every netdev of the
   node inside the UP, which ADR 0050 rules out.
   Recommendation (a).
3. **What tells the driver a port is bifurcated.**
   (a) The driver reads the device's kernel driver from sysfs
   (`/sys/bus/pci/devices/<addr>/driver`): bound to mlx5_core means
   bifurcated, bound to vfio-pci means vfio. Nothing new in values
   or the contract; rule 5 holds, since the driver name never leaves
   the driver.
   (b) A `driver` or `kind` key on the port in the chart's values and
   the node's environment.
   Recommendation (a).
4. **`uio-driver vfio-pci` with an mlx5 port listed.** It attached
   with and without the line. The line stays as it is for a node
   with both kinds (DPP-8); the note's implementation reads VPP's
   bind pass at the pin first and records that it leaves a Mellanox
   device alone.
5. **The 39 bit virtual IOMMU (MLX-12).**
   (a) Fix the host: the mlx5 host's virtual IOMMU to 48 bits (the hypervisor's
   `aw-bits`), or no virtual IOMMU in the guest, since no suite on
   hw-mlx5 uses vfio. The product renders nothing new, and the node
   prerequisites name the limit.
   (b) The driver renders `iova-mode pa` when it finds the node's
   IOMMU width under 48 bits. Measured working, and needs SYS_ADMIN,
   which the pod has.
   (c) An operator setting for the IOVA mode.
   Recommendation (a) with the refusal of MLX-12 named in the
   prerequisites: (b) reads a hardware fact to choose a policy
   nobody asked for, and a bare metal node never meets it.
6. **Two members on a host with one usable PF port.** tests/23 puts
   both members on VFs of one PF; this card has no SR-IOV.
   (a) up1 on the ConnectX-5 PF, up2 on af_packet, both on one
   access segment: the far port joins the host bridge the other
   suites already use (`osvbng-acc`), with blaster and up2 on it. The
   switchover moves the group onto the mlx5 member and off it, which
   is what MLX-8 has to prove on this NIC.
   (b) SR-IOV turned on in the firmware (`mlxconfig`, a cold boot of
   the mlx5 host) and both members on VFs. It qualifies the VF, a row
   the list does not have, and leaves the PF's switchover unproven.
   Recommendation (a).
7. **The link event on a host where the far port's admin state does
   not move the carrier (measurement 8).** Open: the implementation
   finds the lever first (the candidates are the mstflint package's
   link tool and the far port's driver unbind) and the suite uses
   what is measured to drop the carrier. If none does, MLX-10 is
   proven by pulling nothing and the row cannot read Qualified; that
   comes back to Brandon.

## v0 behavior and audited defects

v0 never ran on an mlx5 port. Its port defects are in
research/dataplane-port.md (V0-DPP-1, a NIC claimed by class;
V0-DPP-7, one queue a port; V0-DPP-14, VLAN strip on). MLX-4 and
MLX-9 keep the first and the last from coming back on this kind.

## Oracles and real equipment

- testpmd from the VPP build's DPDK is the oracle for what the PMD
  does; VPP at the pin is the equipment.
- bngblaster on the far port, a kernel netdev in its namespace, as
  on the X520 (tests/lib/hw-x520.sh `access-in`): no receive VLAN
  strip or filter, promiscuous.
- A raw socket on the far port sends a tag stack as written with
  `txvlan off`.
- What the ConnectX-5 hashes is research/nic-qualification-matrix.md.

## No-lock-in and resilience answers

- A second access protocol or transport: a port kind is below the
  circuit model; nothing here names a protocol or a tag stack.
- A non-VPP UP: the kind lives in the VPP driver and the chart's
  values; the contract carries a role name and nothing else (rule 5).
- Hardcoded policy: none intended. Option 5 (b) would be one.
- Resilience: an mlx5 member projects and holds what any member
  does. What this kind adds is MLX-8, the virtual MAC as a filter
  entry moving with the group state, proven by a switchover in both
  directions between an mlx5 member and a second member (option 6).
  A CP failover changes nothing on the port.

## Exit

- Unit tests in internal/dataplane/vpp for the rendering and the
  establishment of a bifurcated port, and for the refusals of MLX-3
  and MLX-12.
- The chart's template tests for a port with a resource and a device.
- A hardware suite on hw-mlx5 in `HW_SUITES_MLX5` proving MLX-3,
  MLX-7, MLX-8, MLX-9, MLX-10 and the switchover, which closes osvbng
  #509 and turns the row to Qualified.
