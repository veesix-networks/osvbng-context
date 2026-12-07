# Research note: DataplanePort, DPDK on physical ports and SR-IOV VFs (UP node stack)

Written before implementation, per ADR 0024.

- Issue: vbng #339
- Phase 1 step or work package: todo item 6 (entity programming
  leftovers: DataplanePort), ULS-10 (deferred in
  research/up-launch-settings.md), the M2 install experience on real
  NICs
- Feeds ADRs: 0052

## Question

Every UP today runs its dataplane ports on af_packet over kernel
interfaces: the lab's veths, and under Kubernetes the node's devices
moved into the pod by Multus host-device (ADR 0050 point 11). That is
a lab path. A production deployment forwards on DPDK, over a physical
port (a PF) or an SR-IOV virtual function (a VF), bound to vfio-pci
and polled by VPP's workers. Nothing in the tree can do that: the
driver renders no `dpdk { }` block and loads no dpdk plugin, the UP
image does not ship the plugin, the hugepage budget assumes a buffer
stride with no DPDK header, the port's MTU and link are read from a
kernel interface a DPDK port does not have, and the contract's draft
`DataplanePort` carries a `pci_address` that rule 5 forbids on the
wire. ULS-10 deferred DPDK devices to this note. What must be
settled: what the port entity is and what crosses the SCi, where the
binding of a role name to a device lives, how a vfio device reaches an
unprivileged UP pod, what the driver renders and what it refuses, what
an Intel VF can carry on an access port, and the lab that proves it.

## Sources read

- CLAUDE.md rule 5 (identity is never node-local), rules 9 and 10.
- design/up-contract.md "Modeling rules" 2, 5, 7, 8 and "Port names
  are the HA-portable identity"; api/proto/osvbng/up/v1/interfaces.proto
  (`DataplanePort { id, pci_address, name, rx_queues, tx_queues,
  description }`, never rendered by the CP) and reports.proto
  (`PortStatus { port, link_up, speed_mbps }`).
- design/up-node-lifecycle.md: "Day-zero flow" step 5 (bind and pour:
  "the CP pushes dataplane NIC assignment"), "Dataplane base config:
  sourced from the CP, rendered by the driver", "NIC roles:
  management is sacred" (only NICs assigned a dataplane role are
  bound, the image never pre-binds), "Known residue".
- ADR 0003 (vanilla Kubernetes plus "the standard dataplane add-ons:
  Multus, SR-IOV device plugin, hugepage and CPU manager"), ADR 0015
  (the driver renders startup.conf; "when DataplanePort binding lands,
  the DPDK device list and worker counts arrive over the SCi"), ADR
  0022 point 3 (impact classes), ADR 0028 (logical ports, the virtual
  MAC), ADR 0038 point 9 (a port's link is a driver fact, the kernel
  carrier under af_packet), ADR 0048 (launch settings; core placement
  and PCI addresses node-local), ADR 0050 points 8 to 11, ADR 0051.
- design/intended-state-and-recovery.md "Change impact classes" (the
  row "DPDK devices | dataplane-restart, not modeled yet").
- research/up-launch-settings.md (ULS-10), research/helm-chart.md
  (HLM-14 to HLM-17, the PR #44 problems P2 and P8),
  research/vpp-dataplane-performance.md "Deployment documentation and
  hardware qualification" and rule 4 (flow-to-worker affinity).
- TR-459 issue 2 (research/specs/tr-459.md): 2.3 "Logical Port" (an
  opaque name for an entity Ethernet traffic is received on: physical
  links, LAG, pseudowires, VLANs over physical links); 4.2.3.1
  (hardware resources and physical configurations are transparent to
  the DBNG-CP); 4.4.7, 4.4.8, 4.4.9 (logical ports and their
  resilience groups); 6.7.5.2 (the Logical Port Report is "of a
  logical port configured on the DBNG-UP"); 6.9.2 (logical-port-id,
  an opaque byte string without tags); R-35, R-117.
- VPP at the osvbng-vpp pin (v26.06, tree c3200b88, DPDK 26.03):
  - src/plugins/dpdk/device/init.c `dpdk_config` (the `dpdk { }`
    grammar, 1155-1574), `dpdk_device_config` (per `dev`, 957-1089),
    `dpdk_lib_init` (port setup, queue defaults 311-321 and 485-488,
    naming 387-471, rx placement 578-595), `dpdk_bind_devices_to_uio`
    (689-855), the EAL arguments (1397-1557), `dpdk_process` and
    `dpdk_update_link_state` (1578-1719).
  - src/vlib/linux/pci.c `vlib_pci_bind_to_uio` (434-614).
  - src/plugins/dpdk/buffer.c (`VLIB_BUFFER_SET_EXT_HDR_SIZE` 437,
    `dpdk_buffer_pool_init` 28-165, the vfio DMA map 130-161);
    src/vlib/buffer.c `vlib_buffer_alloc_size` (440-450),
    `vlib_buffer_main_init` (the normal-page fallback, 704-722).
  - src/plugins/dpdk/device/device.c (`dpdk_add_del_mac_address`
    35-56, `dpdk_subif_add_del_function` 549-610, admin up 498-516),
    common.c (rx offloads 155-189, MTU 225-233, MAC filter capability
    316, promisc and allmulti 463-468), driver.c (the driver table
    22-138).
  - src/vnet/ethernet/node.c 196-215 (no software DMAC check on an
    L3 port whose hardware filters), src/vnet/interface.c 596-603
    (a refused sub-interface aborts its creation).
  - src/plugins/linux-cp/lcp_interface.c 614-640, 848-854.
  - DPDK 26.03 headers from the same build: `sizeof(struct rte_mbuf)`
    128, `sizeof(struct rte_mempool_objhdr)` 24 (compiled and
    printed against install-vpp-native/external/include; no
    RTE_LIBRTE_MEMPOOL_DEBUG in rte_build_config.h).
  - build/external/mlx_rdma_dpdk_matrix.txt (rdma 62.0 with dpdk
    26.03 listed, so the mlx5 PMD builds).
- Kubernetes and device stack (research/specs/kubernetes/):
  sriov-network-device-plugin.md ("Assumptions": it never binds
  drivers or creates VFs; selectors; "Pod device information": the
  `PCIDEVICE_<RESOURCE>` and `_INFO` variables; vfio no-IOMMU),
  sriov-network-device-plugin-dpdk.md ("Privileges": a vfio-pci
  device in a non-privileged pod with IPC_LOCK),
  sriov-network-device-plugin-config-file.md,
  sriov-network-device-plugin-vf-setup.md, device-info-spec.md (1.2.0,
  sections 3.1, 4.1, 4.2, 6.1), multus-network-status.md (multi-net
  spec 1.3, 5.3.2.1, 5.3.8), sriov-cni.md (configuration reference;
  DPDK mode), network-resources-injector.md, cni-host-device.md
  (`pciBusID` for a DPDK-bound device), topology-manager.md,
  hugepages.md.
- Linux (research/specs/linux/): vfio.md ("Groups, Devices, and
  IOMMUs", "VFIO NOIOMMU mode"), vfio-kconfig.md, pci-iov-howto.md,
  ip-link-vf.md (`vf ... trust`, `spoofchk`, `vlan ... proto`),
  kernel-intel-iavf.md ("Adaptive Virtual Function": 16 MAC filters
  per VF), kernel-intel-i40e.md and kernel-intel-ice.md ("Trusted VFs
  and VF Promiscuous Mode", "IEEE 802.1ad (QinQ) Support").
- DPDK 26.03 (research/specs/dpdk/): linux-drivers.md ("VFIO", "VFIO
  no-IOMMU mode", "Creating Virtual Functions using vfio-pci",
  "Bifurcated Driver", "VFIO Memory Mapping Limits"),
  linux-eal-parameters.md, sys-reqs.md ("Using Hugepages with the
  DPDK"), eal-prog-guide.md ("IOVA Mode Detection", "Hugepage
  Mapping"), enable-func.md ("Resource Limits"), nic-iavf.md
  (intel_vf.rst: "Limitations or Knowing issues"), nic-i40e.md ("Vlan
  filter", "QinQ Configuration", "Generic flow API"), nic-ice.md,
  nic-mlx5.md, nic-features.md (the iavf, ice, i40e, mlx5, ixgbe,
  virtio feature matrices).
- internal/dataplane/vpp: launch.go (`renderStartupConf`,
  `bufferStride`, `bufferPoolBytes`, `checkLaunch`), open.go (the
  `host-ports` setting), adopt.go (`createHostPort`: MTU from the
  kernel), links.go (the kernel carrier, "A port VPP owns outright (a
  DPDK device) takes its link from VPP's interface events the day such
  a port exists"), handover.go (`subifSpec`: QinQ, dot1ad and
  inner-any sub-interfaces for circuits); vpp/plugins/bng_srg
  (`vnet_hw_interface_add_del_mac_address` for the virtual MAC);
  internal/cp/userplanes (the `ports/port` list, inventory only) and
  internal/cp/access (a circuit's port must be a port of every member
  it is placed on); deploy/helm/osvbng-up (values `ports`, networks.yaml,
  daemonset.yaml); docker/Dockerfile.up (no vpp-plugin-dpdk deb).
- osvbng v0 at bbcf9e00 (read for study): pkg/config/system/
  dataplane.go, pkg/config/external.go, pkg/config/system/nic/,
  templates/dataplane.conf.tmpl, pkg/southbound/vpp/interfaces.go
  (kbu9999's #301 promisc functions identified and not read for
  reuse), docs/reference/index.md and the NIC pages, issues #399,
  #417, #419, osvbng PR #44's thread (Christopher Adigun, unmerged;
  findings only, no code taken).
- The build host's hardware, read through sysfs: an Intel X710
  (i40e, 10:00.0 and 10:00.1, no `sriov_totalvfs` exposed), an Intel
  X520 (ixgbe, 11:00.0 with 64 VFs possible, 11:00.1 with 63), a
  Mellanox ConnectX-5 Ex (mlx5_core), each function in its own IOMMU
  group (AMD IOMMU on, 40 groups), vfio-pci loaded, 1 GiB default
  hugepages (8 on the cmdline, 32 total); no SFP module or carrier on
  any of them (`ethtool -m` refuses, carrier 0 after a link up).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| DPP-1 | The port's identity on the SCi, the CPRi, in the CP's model, the journal and the mirror is its role name; no PCI address, VPP interface name, kernel interface name or sw_if_index crosses the SCi or is persisted | CLAUDE.md rule 5; up-contract.md modeling rule 2 and "Port names are the HA-portable identity"; TR-459 2.3, 6.9.2 | done | vbng #346: `TestPortEntitiesPlacedPerUP` (id and name the role, nothing node-local), `TestPortRefusals` (a role with no binding refused by name), tests/01 "A Port The Node Has No Device For Is Refused By Name" |
| DPP-2 | Hardware resources and physical configuration stay off the CP: the binding of a role to a device is the node's, and the CP's model holds nothing a non-VPP UP could not implement | TR-459 4.2.3.1, 6.7.5.2; up-contract.md modeling rule 8 | open | - |
| DPP-3 | The draft `DataplanePort.pci_address`, `rx_queues` and `tx_queues` leave the contract with their numbers reserved; the entity carries the role name and what the operator sets per logical port | rule 5; up-contract.md modeling rules 2, 7 | done | vbng #346: interfaces.proto `DataplanePort { id, name, mtu }` with 2, 4, 5, 6 reserved by number and name; `TestPortEntitiesPlacedPerUP` |
| DPP-4 | A DPDK device is configured only at dataplane start (no runtime attach or detach in the plugin), so adding, removing or rebinding a device is dataplane-restart and never touches a running VPP | VPP dpdk init.c `dpdk_lib_init` from `dpdk_process`, no API file, no hotplug; ADR 0022.3 | done | vbng #342: the ports exist only as startup.conf renders them (`TestRenderDPDK`) and are found by role in every VPP life (`TestEstablishDPDK`); tests/22 "Two Workers Each Poll A Queue Of Every Port" (a dataplane restart through ADR 0049's action attaches the vdevs again under their roles) |
| DPP-5 | Each DPDK port is named in VPP by its role (`dev <pci> { name <role> }`), so no box-dependent default name (TenGigabitEthernet16/0/0, VirtualFunctionEthernet...) exists anywhere | VPP dpdk init.c `dpdk_device_config` (`name %v`), `dpdk_lib_init` 387-444; rule 5 | done | vbng #342: `TestRenderDPDK` (`dev <pci> { name <role> }`), `TestEstablishDPDK` (a vdev renamed to its role by its kernel interface's MAC, ADR 0052 amendment of 2026-11-07), `TestClaimVdevRefusals`; tests/22 "The Ports Are Named By Role And Down Until Named" |
| DPP-6 | A name collision or a port that fails setup is refused by name, never left half up: VPP keeps running after a collision with the later ports missing, and a port whose setup failed answers admin up with "Interface not initialized" | VPP dpdk init.c 446-471, 638-640, common.c 342-344, device.c 498 | done | vbng #342: `TestEstablishDPDK` (a device VPP did not attach is refused at its DataplanePort with the device named, the other ports carry on; a port whose setup failed answers admin up with VPP's error, refusing the entity through `TestPortRefusals`' path) |
| DPP-7 | The vfio device reaches an unprivileged UP pod through a device plugin resource (the SR-IOV network device plugin), never `privileged` and never a hostPath of /dev/vfio | ADR 0050.10; ADR 0051; sriov-network-device-plugin-dpdk.md "Privileges" | done | vbng #352: scripts/check-helm.sh (a DPDK port renders one device of its resource as request and limit, `OSVBNG_DPDK_PORTS` role to resource, no CNI attachment); tests/21-k3s-install "The SR-IOV Device Plugin Advertises Only What Its Selectors Name" (prerequisites/sriov-device-plugin.yaml as shipped) and "The UP Pod Holds Four Capabilities And Its Devices Without Privilege"; vbng #344: tests/23-hw-x520 "The Device Plugin Hands The Unprivileged Pod One VF" and "The Node Rebinds The Whole PF And The Device Plugin Hands It Over" (a real VF and PF, the vfio group in the pod, no hostPath) |
| DPP-8 | The device is bound to vfio-pci (and its VFs created) before the UP pod starts, by the node; neither the device plugin nor the UP binds drivers, and VPP's own bind pass is kept from running by `uio-driver vfio-pci` on an already bound device | sriov-network-device-plugin.md "Assumptions"; VPP vlib/linux/pci.c `vlib_pci_bind_to_uio` 451-500 (auto mode writes noiommu, unbind and bind with unchecked writes) | done | vbng #342 renders `uio-driver vfio-pci` with a PCI port and `no-pci` without one (`TestRenderDPDK`, tests/22); vbng #344: tests/23-hw-x520 "The Node Unit Makes Trusted VFs Without Spoof Checking On vfio-pci", "VPP Takes Each Bound VF Without A Bind Pass, Named By Role", "VPP Drives The PF As access0" (the node binds, VPP leaves the binding and its override as they were) |
| DPP-9 | The management NIC can never become a dataplane port: only devices a node-local selector names are advertised, and nothing discovers or claims devices by class | up-node-lifecycle.md "NIC roles: management is sacred"; v0 defect V0-DPP-1 | done | vbng #352: tests/21-k3s-install "The SR-IOV Device Plugin Advertises Only What Its Selectors Name" (selectors by PF and address on vfio-pci advertise no device of the host); prerequisites/dpdk-ports.sh touches only named functions and refuses one whose interface has an address or a route (dry run on the build host refused enp6s0); ADR 0052 fourth amendment point 1 |
| DPP-10 | The UP learns the PCI address of the device a role was given from the pod, inside the pod: the device plugin's `PCIDEVICE_<RESOURCE>` variable, exactly one address per role's resource, refused otherwise | sriov-network-device-plugin.md "Pod device information" | done | vbng #342: `TestParseDPDKPorts` (the variable's name from the resource, one address taken, none, two or a non-PCI value refused with the reason), `TestEstablishDPDK` (the unbound role refused at its entity); vbng #344: tests/23-hw-x520 reads the VF's and the PF's address from the plugin's variable in the pod |
| DPP-11 | vfio needs an IOMMU (or the unsafe no-IOMMU mode, which needs CAP_SYS_RAWIO and taints the kernel); every device of an IOMMU group must be bound together; the node prerequisites say so and the UP does not enable no-IOMMU itself | vfio.md "Groups, Devices, and IOMMUs", "VFIO NOIOMMU mode"; vfio-kconfig.md; linux-drivers.md "VFIO no-IOMMU mode"; VPP pci.c 476 | done | vbng #352: prerequisites/dpdk-ports.sh refuses no IOMMU groups, no-IOMMU mode on, and a function sharing its group with an unnamed device; deploy/helm/README.md "DPDK ports" 1 and 2; ADR 0052 fourth amendment point 6; vbng #344: tests/23-hw-x520 runs the unit on the X520 with the IOMMU on, no-IOMMU mode off and each VF alone in its group |
| DPP-12 | With any DPDK port the buffer pool is on hugepages: VPP's dpdk plugin accepts a normal-page pool silently and DMA-maps it page by page, so the driver refuses a DPDK launch without a hugepage size and budget instead | ADR 0050.9; VPP vlib/buffer.c 704-722, dpdk buffer.c 130-161; linux-drivers.md "VFIO Memory Mapping Limits" | done | vbng #342: `TestOpenDPDK` (a DPDK port without `hugepage-size` and `hugepages` fails the agent), `TestRenderDPDK` (`buffers { page-size }` with DPDK, so VPP fails its start rather than falling back); tests/22 "The Buffer Pool And The EAL Are On Hugepages" |
| DPP-13 | The hugepage budget check uses the stride of the plugin set it renders: 2368 bytes without dpdk, 2496 with it (the 192 byte rounded mbuf and objhdr), plus the EAL's preallocation of at least 16 MiB of default-size pages per socket under `--in-memory` | VPP dpdk buffer.c 437, vlib/buffer.c 440-450, dpdk init.c 1409-1422; DPDK 26.03 headers | done | vbng #342: `TestBufferPoolBytes` (2496 rows), `TestEALBytes` (16 MiB rounded to whole pages per node with CPUs), `TestOpenDPDK` (the budget refusal names both); tests/22 (20 pages of 2 MiB for 16384 buffers) |
| DPP-14 | The memory DPDK pins for DMA is locked memory: the container keeps IPC_LOCK, and a failed lock is a refused launch, not VPP's fallback to normal pages | VPP vppinfra/pmalloc.c 334-339; enable-func.md "Resource Limits"; linux-drivers.md "VFIO Memory Mapping Limits" | done | vbng #342: the UP container keeps IPC_LOCK (tests/22, the chart since ADR 0050 point 10) and with DPDK the pool's page size is rendered, so pmalloc's refused lock fails VPP's start instead of the normal-page fallback (`TestRenderDPDK`); tests/22 counts no fallback; vbng #344: tests/23-hw-x520 "The Buffer Pools Are On Locked Hugepages" (vfio DMA on real VFs, IPC_LOCK, no fallback) |
| DPP-15 | A DPDK port gets one receive queue per forwarding worker (at least one); VPP's default is one queue whatever the worker count, and a `num-rx-queues` of 1 or beyond the device's maximum is silently one | VPP dpdk init.c 311-321, 487-488; v0 defect V0-DPP-7; vpp-dataplane-performance.md rule 4 | done | vbng #342: `TestRenderDPDK` (`num-rx-queues` the workers, at least one; a vdev's `qpairs` the same); tests/22 "Two Workers Each Poll A Queue Of Every Port" (`show interface rx-placement`) |
| DPP-16 | A DPDK port's MTU is set from the logical port's configuration: there is no kernel interface to read, and VPP's default is 9000 | VPP dpdk common.c 225-233, init.c 64-102; ethernet/init.c 61; ADR 0038.9 consequences (vbng #187) | done | vbng #346, the entity's MTU on every port kind, and #342 the DPDK device's (`TestDPDKPortMTU`, tests/22 "The Named Ports Are Up At The CP's MTU"): `TestPortNamedOrDown`, `TestPortSizesItsKernelInterface`, `TestPortMTUReachesItsInterfaces`, `TestPortEntitiesPlacedPerUP` (unset 1500), tests/01 "A Port MTU Change Applies Live To The Port And Its Mirror", tests/08 (access0 1600 from the CP) |
| DPP-17 | The members of a group carry the same MTU on the ports the group's circuits ride | rule 10; up-contract.md "Port names are the HA-portable identity" (SRG admission) | done | vbng #346: the access verifier group-port-mtu, `TestGroupPortMTUVerifier` |
| DPP-18 | A DPDK port's link is VPP's hardware link (`dpdk_update_link_state`), reported by role as soon as it changes and acted on by Track Logical Port as the kernel carrier is for af_packet | TR-459 R-35, R-117, 4.4.7; ADR 0038.9; VPP dpdk init.c 1578-1719 | done | vbng #342: `TestDPDKLinkEvents` (VPP's interface events, each answered with the interface's flags as dumped, since an event carries only the coalesced changes), `TestEstablishDPDK` (the seed); tests/22 "The Port Links Come From VPP", "A Link Loss Is Acted On Within The Poll"; vbng #344: tests/23-hw-x520 "A Carrier Loss Is Each VF's Link Down Within The Poll" (the DAC's carrier, acted on in about 150 ms), "A PF Reset Under The VFs Restarts Both Ports And The Traffic Resumes" (osvbng-vpp patch 0004), "A Carrier Loss Is The PF's Link Down" |
| DPP-19 | The link poll interval is short enough for R-117: VPP polls every 3 s by default and registers no LSC callback | TR-459 R-117; VPP dpdk.h 227-233, init.c 1144-1152, common.c 210 | done | vbng #342: `TestRenderDPDK` (`link-state-poll-interval 0.1`); tests/22 "A Link Loss Is Acted On Within The Poll" (the far end's loss and return logged and reported in under 100 ms) |
| DPP-20 | The group's virtual MAC on a DPDK port is a hardware MAC filter entry (`rte_eth_dev_mac_addr_add`), and VPP then skips its software DMAC check, so a refused add must surface as a refused group, never a silent gap | VPP dpdk device.c 35-56, common.c 316, ethernet/node.c 196-215; ADR 0028; bng_srg.c | done | vbng-vpp #26 (bng_srg 1.4: an activation or an active group's change a port refuses the MAC for fails UNSUPPORTED, the group unchanged), vbng #342: `TestVmacRefusedNamesThePorts`; tests/22 "A Group On A Port That Refuses Its Virtual MAC Is Refused By Name" (net_af_packet keeps one address); vbng #344: tests/23-hw-x520 "The Backup's VF Never Receives The Virtual MAC's Frames", "The Virtual MAC Follows The Group To up2's VF", "A Full Filter Pool Refuses The Activation On up2 By Name" (ixgbe's pool is the PF's, shared by its VFs: ADR 0052 amendment of 2026-11-10 point 4); iavf's 16 per VF wait for an X710 with SR-IOV |
| DPP-21 | A VF on an access port transmits from the virtual MAC and the subscribers' tags: spoof checking off, trust on, no port VLAN on the PF side | ip-link-vf.md (`spoofchk`, `trust`, `vlan`); kernel-intel-ice.md "IEEE 802.1ad (QinQ) Support" (88A8 only with no port VLAN and spoofchk off), "Trusted VFs and VF Promiscuous Mode" | done | vbng #352: prerequisites/dpdk-ports.sh sets every VF `trust on spoofchk off vlan 0` before binding it; vbng #344: tests/23-hw-x520 "The VF Transmits From The Virtual MAC With Each Circuit's Tags" (QinQ, dot1ad and single tag on the wire from the virtual MAC) |
| DPP-22 | A circuit whose tag shape the port cannot carry is refused at the circuit by name: on net_iavf, net_i40e_vf and net_ixgbe_vf VPP refuses every sub-interface but a single exact-match tag ("unsupported VLAN setup"), which rules out QinQ, dot1ad and inner-any (osvbng PR #44's iavf finding) | VPP dpdk device.c 567-579, driver.c 49-67; interface.c 596-603; handover.go `subifSpec` | done | vbng #342 reports a refused sub-interface as the circuit's status naming the port (`TestCircuitApplyFailures`, the create_subif case); VPP's API answers UNSPECIFIED and logs "unsupported VLAN setup". vbng #344 (ADR 0052 amendment of 2026-11-10, osvbng-vpp patch 0003): net_ixgbe_vf takes every shape by its outer VLAN, tests/23-hw-x520 "Every Circuit Shape Is Programmed On Both VFs", "An Inner-Any Circuit Receives Every Inner Tag Under Its Outer VID", "The VF's Filter Passes A Programmed Outer VID And Drops Any Other", "An 802.1ad Outer Tag Passes The VF As Untagged", "A Circuit Leaving Keeps Its Sibling's Outer VID And The Last Releases It"; net_iavf and net_i40e_vf keep the refusal until qualified |
| DPP-23 | VPP never strips VLAN tags on receive (the session plugins parse tags in band); nothing in the port configuration may turn hardware VLAN strip on | VPP dpdk common.c 155-189; v0 defect V0-DPP-14 | done | vbng #342: `TestRenderDPDK` (no strip, RSS or descriptor option rendered); tests/22 (QinQ PPPoE frames forward with their tags in band) |
| DPP-24 | A second VPP on the node does not share DPDK runtime files: the driver renders a `file-prefix` unique to the UP (VPP defaults it to the fixed `vpp`) | VPP dpdk init.c 1432-1439; linux-eal-parameters.md `--file-prefix` | done | vbng #342: `TestRenderDPDK`, `TestOpenDPDK` (`osvbng-<hostname>`); tests/22 |
| DPP-25 | The UP image ships the dpdk plugin, and the driver loads it only when a DPDK port is bound (deny by default) | ADR 0015; Dockerfile.up | done | vbng #342: Dockerfile.up installs vpp-plugin-dpdk; `TestRenderDPDK` (the plugin only with a DPDK port); tests/22 "The Driver Renders The DPDK Block For The Vdevs" |
| DPP-26 | af_packet ports stay for labs and kernel NICs, with the same role naming, the same port entity and the same refusals; the two kinds never mix on one role | ADR 0050.11; HLM-16 | done | vbng #346 for af_packet, #342 for DPDK (`TestOpenDPDK`: a role bound twice is refused; `TestEstablishDPDK`; tests/22): `TestPortNamedOrDown`, `TestRidersWaitForThePort`, `TestAdoptedPortKeepsItsState`, `TestAdoptionCreatesMissingPortsOrFails`, tests/01 "The Named Ports Forward And An Unnamed Bound Port Stays Down" |
| DPP-27 | The NUMA node of a DPDK port, its CPUs and its hugepages align (the topology manager and the device plugin's topology hints); the UP does not place across nodes on its own | topology-manager.md; sriov-network-device-plugin.md `excludeTopology`; vpp-dataplane-performance.md | done | vbng #352: deploy/helm/README.md "DPDK ports" 6 (single-numa-node, pod scope, the static memory manager with reserved-memory per memory-manager.md, the plugin's NUMA hint on); ADR 0052 fourth amendment point 3 |
| DPP-28 | RSS, symmetric hashing and RETA are qualification facts of a NIC (the M2 matrix), not leaves: VPP exposes no symmetric hash or RETA size from startup.conf, and no Intel part documents RSS on QinQ inner headers | VPP dpdk init.c 487-504, device.c 612-718, flow.c 149-172, 287-294; nic-features.md; vpp-dataplane-performance.md "Deployment documentation and hardware qualification" | n/a | No leaf to test: the facts are recorded in research/nic-qualification-matrix.md and design/qualified-hardware.md (vbng #506, ADR 0068) |

## Options the spec leaves open, and the choice

Each went to the grill (Brandon, 2026-11-05, through the question
tool, twelve questions in two rounds); every recommendation below was
taken, and ADR 0052 records the decisions. Two refinements came out of
the rounds: an unset `mtu` is 1500 on both port kinds, an af_packet
port refusing an MTU above its kernel interface's (Q12, replaced by
ADR 0052's amendment of 2026-11-06: the driver sizes the kernel
interface, since VPP's linux-cp resizes it on a paired port), and the
refusal of a circuit a VF cannot carry is VPP's own create_subif error
surfaced as the circuit's EntityStatus by name, so the driver needs no
table of NIC drivers (option 10).

1. **Where the role-to-device binding lives.** (a) Node-local: the UP
   chart's values name, per role, the device plugin resource (DPDK) or
   the kernel device (af_packet); the CP knows the role only. (b) The
   CP assigns a PCI address per role over the SCi, as the draft
   `DataplanePort.pci_address` and up-node-lifecycle's bind and pour
   say. (b) puts a node-local handle on the wire (rule 5: a PCI address
   names one box's slot, the same class as `TenGigabitEthernet0/1/0`),
   makes hardware the CP's (TR-459 4.2.3.1) and still needs a node
   agent with privilege to bind drivers. TR-459 6.7.5.2 calls a
   logical port "configured on the DBNG-UP". v0 issue #399 proved the
   model: identical role names over different PCI addresses per member
   is the correct model, the PCI address local. Recommendation (a);
   the draft fields are reserved (DPP-3); up-node-lifecycle's "the CP
   pushes dataplane NIC assignment" and ADR 0015's "the DPDK device
   list ... arrive over the SCi" are amended: the CP pushes which roles
   the UP serves and their settings, the node binds roles to hardware.
   A spare stays a spare: the node's binding is the infra layer
   (GitOps, the same chart values per hardware profile), never a CP
   fact and never a pet.
2. **How a vfio device reaches the pod and how the UP learns it.**
   (a) One SR-IOV network device plugin resource per role (for
   example `veesix.net/access0`, the selector on the node naming the PF
   by `pciAddresses` or the VFs by `pfNames` with a range); the UP
   requests one of it; the driver reads the PCI address from
   `PCIDEVICE_<RESOURCE>`, which must hold exactly one address
   (DPP-10). (b) An SR-IOV CNI or host-device (`pciBusID`) attachment
   per role and the address from the `network-status` annotation's
   `device-info` through a downward API volume: two more moving parts
   (a CNI per port, a volume, a JSON parse) for the same address. (c)
   A hostPath of /dev/vfio with the PCI address in values: refused by
   the device cgroup exactly as vhost-net was (ADR 0051), or
   privileged. Recommendation (a). The device plugin is already the
   ADR 0003 add-on; it never binds (DPP-8) and advertises PFs as well
   as VFs.
3. **Who creates VFs, binds vfio-pci and sets the VF's PF-side
   options.** (a) The node: a documented, scripted prerequisite (a
   systemd unit that sets `sriov_numvfs`, `ip link set <pf> vf N trust
   on spoofchk off`, and binds the chosen functions to vfio-pci by
   `driver_override`), re-run at boot. (b) The SR-IOV CNI per VF
   attachment for trust and spoofchk, the node still creating and
   binding. (c) The SR-IOV network operator. (b) adds a CNI and a NAD
   per port for two flags the node script sets anyway; (c) is an
   operator with its own CRDs, the ADR 0003 line. Recommendation (a),
   deploy/helm/prerequisites gains the script beside the device
   plugin's manifest.
4. **What the SCi entity carries.** (a) `DataplanePort { id, name,
   mtu }` placed on each UP from `user-planes/user-plane/ports/port`,
   with a new `mtu` leaf (DPP-16); the queue counts follow the workers
   (option 7) and leave the contract. (b) No entity: ports stay CP
   inventory only and the MTU comes from node values. (b) leaves the
   MTU to the node, so two members of a group can disagree (DPP-17),
   and keeps the max-payload and sub-interface MTU gaps of the handoff
   open. Recommendation (a), with a verifier refusing a group whose
   members' ports differ in MTU, and the mtu change classified live
   (`rte_eth_dev_set_mtu`; a PMD that cannot change it while started
   refuses the entity, which the UP reports).
5. **What a port the node binds but the CP does not name does.** (a)
   The driver attaches every bound port at launch (a DPDK port can only
   be attached then, DPP-4) and holds it admin down until its
   `DataplanePort` applies; a `DataplanePort` for a role the node has
   no binding for is refused by name ("no device bound to access0 on
   this node"). (b) Every bound port up from launch, the entity only
   setting the MTU. (a) makes the entity the desired state the
   proto comment promised ("only after this entity applies"), and the
   refusal is how the CP learns a member cannot serve a role (the SRG
   admission of up-contract.md). Recommendation (a), af_packet ports
   included (DPP-26).
6. **Which device kinds.** (a) PFs and VFs on vfio-pci (Intel's
   ixgbe, i40e, ice families and their VFs, virtio-net in a VM) plus
   af_packet; mlx5 (bifurcated, no vfio, needs rdma-core, the netdev
   in the pod and the device plugin's `isRdma`) deferred until a
   qualification row needs it. (b) mlx5 now as well: the build host
   has a ConnectX-5, and the mlx5 PMD builds at the pin, but the pod
   shape (the kernel netdev moved in, /dev/infiniband) is a second
   device path to design and test. Recommendation (a).
7. **Receive queues and RSS.** (a) The driver renders `num-rx-queues`
   equal to the worker count (at least one) for every DPDK port and
   nothing else; no queue, RSS, hash or RETA leaf until the M2
   matrix qualifies hardware (DPP-28). (b) Leaves now. (b) is
   speculative flexibility (rule 1) and VPP has no symmetric hash or
   RETA size to render. Recommendation (a).
8. **Hugepages under DPDK.** (a) The driver refuses a launch with a
   DPDK port and no `hugepage-size` and `hugepages` budget, and the
   budget check takes stride 2496 and the EAL's 16 MiB per socket
   (DPP-12, DPP-13); the chart's schema requires hugepages when a port
   is DPDK. (b) Let VPP fall back. (b) runs DMA from normal pages,
   one vfio mapping per 4 KiB page against the 64K `dma_entry_limit`,
   a silent change of what the operator sized. Recommendation (a).
9. **Link poll interval.** VPP polls DPDK link state every 3 s by
   default with no interrupt (DPP-19); R-117 wants the report "as soon
   as the status changes". (a) Render `link-state-poll-interval 0.1`
   (one `rte_eth_link_get_nowait` per port every 100 ms on the main
   thread). (b) Keep 3 s. (c) A osvbng-vpp patch registering the LSC
   callback. Recommendation (a): bounded cost, no patch, a port
   failure acted on within 100 ms (ADR 0038 point 9).
10. **Intel VFs on an access port (the PR #44 finding).** VPP refuses
    every sub-interface but a single exact-match tag on net_iavf,
    net_i40e_vf and net_ixgbe_vf (DPP-22), and every BNG circuit
    shape we build (QinQ, dot1ad, inner-any) is refused. (a) A osvbng-vpp
    patch to the dpdk plugin (ADR 0012 queue): on a `program_vlans`
    driver, a sub-interface the VF's filter cannot express turns the
    port's hardware VLAN filter off and the port into accept-all, the
    VF trusted with spoofchk off (DPP-21, option 3); proven on a real
    VF. (b) Access roles on PFs only for now: a VF carries core roles
    and single-tag circuits, and the UP refuses any other circuit on a
    VF port by name. (c) The PF tags the S-VLAN (a port VLAN, 802.1ad):
    the VF sees one tag. (c) moves the circuit's outer tag out of the
    CP's model into node configuration and limits a VF to one S-VLAN.
    Recommendation: (b) now, with the refusal (DPP-22), and (a) as its
    own issue gated on a VF lab, so nothing ships half working.
11. **The lab.** (a) A containerlab suite on DPDK's `net_af_packet`
    virtual device: the dpdk plugin, the rendered block, the stride,
    hugepages, the naming, the link from VPP and the MTU are exercised
    on every run without hardware; plus a hardware suite on the build
    host's NICs once cabled (no SFP or cable is present today), the
    k3s node with the device plugin handing a real VF and PF. (b)
    Hardware only. (c) A QEMU VM with virtio-net behind a vIOMMU:
    the vfio path in software, minutes per boot. Recommendation (a).

## v0 behavior and audited defects

osvbng v0 (bbcf9e00) kept DPDK in the node's YAML: `dataplane.dpdk`
(pkg/config/system/dataplane.go 84-110: `uio_driver`, `devices[]`
of `{pci, name, options}`, `dev_defaults`, `socket_mem`, offload
flags), rendered into `dpdk { dev <pci> { name ... } }` by
templates/dataplane.conf.tmpl 82-112 with `dpdk_plugin.so` enabled
only under DPDK. It always rendered a `name`, so VPP's default names
never appeared, and its HA sync moved interfaces to names after issue
#399 (api/proto/ha/ha.proto 117-123), where two members over VirtIO
vfio-pci with different PCI addresses and the same role names were
confirmed as the correct model and sw_if_index as local. It bound NICs
itself (pkg/config/system/nic/bind.go) in a privileged container.
Defects for this note:

- V0-DPP-1: auto-discovery claims every non-virtio Ethernet PCI device,
  the management NIC included (dataplane.go 112-146, external.go
  78-107; tests/41's README: osvbngd bound the VM's only NIC).
- V0-DPP-2: discovered ports named `ethN` in lspci order, a role from
  enumeration order (external.go 85-87).
- V0-DPP-3: vfio binding by writing vendor and device to `new_id`,
  which captures every device of that model (bind.go 77-82).
- V0-DPP-4: every bind write's error ignored, "Bound" logged anyway
  (bind.go 24-86).
- V0-DPP-5: the `uio_driver` setting never reached the binder.
- V0-DPP-6: the DPDK path inferred from "the name already exists in
  VPP", not declared (pkg/southbound/vpp/interfaces.go 878-907).
- V0-DPP-7: one receive queue per DPDK port whatever the workers;
  queues derived from workers for af_packet only (interfaces.go
  1458-1465).
- V0-DPP-8: no MTU at DPDK port creation, VPP's 9000 until a later
  set (interfaces.go 929-936 against 878-907).
- V0-DPP-9: Intel VFs refuse inner-any (PR #44's finding, never
  fixed; every S-VLAN became inner-any with #264).
- V0-DPP-10: no SR-IOV model at all: no VF trust, spoof check, MAC or
  VLAN handling.
- V0-DPP-11: sw_if_index through the southbound and the session proto
  (pkg/southbound/*.go, api/proto/bng.proto 64).
- V0-DPP-12: GARP frames under DPDK's 64 byte minimum dropped on
  transmit (#417); ADR 0037's announcement is a padded ARP Request,
  which a DPDK lab must observe on the wire.
- V0-DPP-13: the host script hardcoded `amd_iommu=on`
  (scripts/qemu/deploy-vm.sh 339).
- V0-DPP-14: the plugins assume tags in band with an 0x8100 inner tag;
  any receive VLAN strip would break them (bng_ipoe and bng_pppoe keep
  that assumption, DPP-23).
- From kbu9999's #301 (not ported): parent-port promiscuous
  mode depended on finding a Linux link for the parent. Nothing of it
  is carried; option 10's accept-all, if chosen, is set through the
  driver on VPP's interface with no Linux link involved.

osvbng PR #44 (Christopher Adigun, the thread read for its
findings): on v0.1.1 an inner-any sub-interface on an iavf VF failed
with `VPPApiError: Unspecified Error (-1)` while `dot1q 100
exact-match` worked by hand; the thread ends without an answer. The
cause is in VPP's dpdk plugin (DPP-22). The same thread reported "No
free 1048576 kB hugepages reported on node 0", the default-size trap
ADR 0050 point 9 closed.

## Oracles and real equipment

- The pinned VPP's dpdk plugin is the oracle for the grammar and the
  refusals; `show hardware-interfaces` and `show interface rx-placement`
  on the UP are the independent check of the queue count and placement,
  `show dpdk buffer` of the pool.
- DPDK's `net_af_packet` virtual device (`vdev net_af_packet0,iface=
  <ifname>`, passed through by `dpdk_priv.h`) runs the dpdk plugin over
  a veth with no hardware and no vfio: it proves the rendered block,
  the stride, hugepages, the port's link from VPP and the MTU, not the
  vfio path or a VF's filters. A vdev takes no `dev ... { name }`, so
  the lab names it after creation (`sw_interface_set_interface_name`)
  or through the same path the PCI port takes; the lab issue settles
  which.
- The build host's X520 can make up to 64 ixgbe VFs and its X710 two
  i40e PFs (SR-IOV is not exposed on the X710 functions today; the
  BIOS or NVM setting is a hardware fact to check before the VF lab),
  every function in its own IOMMU group. No module or cable is in any
  port, so a hardware lab waits on a loop cable.
- Intel VF limits (kernel-intel-iavf.md): 16 MAC filters per VF, one
  reserved, so a VF access port carries at most 15 groups' virtual
  MACs; an untrusted VF's promiscuous request is ignored by the PF.

## No-lock-in and resilience answers

- A second access protocol: untouched; a port names no protocol.
- A second transport: a logical port is "an opaque name" over a
  physical link, a LAG or a pseudowire (TR-459 2.3); the entity is the
  role name and its MTU, so a LAG or a pseudowire headend port is a
  second binding kind on the node, not a contract change.
- A non-VPP UP: the entity names a role and an MTU; how the role
  reaches hardware is the UP's business, and a UP without a binding
  for a role refuses it by name (option 5).
- Hardcoded policy: none on the CP side; the node's binding is the
  operator's chart values. The driver's renderings (queues equal to
  workers, the poll interval, file-prefix) are mechanism with the
  reason in the ADR, not operator policy; the refusals replace guesses
  (rule 8a).
- Resilience (rule 10): the port entity is per UP, the same role names
  on every member (up-contract.md), the MTU equal across a group's
  members (DPP-17). Nothing changes on a group state change. A DPDK
  port's link drives Track Logical Port and the CP's promotion exactly
  as the kernel carrier does (DPP-18). The entity is mirrored, so a
  VPP relaunched with the CP away brings its ports up with their MTU.
  A CP failover replays the placement from the journal. A DPDK device
  change is a dataplane restart of one member, done by the switchover
  procedure (ADR 0049).

## Exit

- ADR 0052 and the implementation issues it opens (its Consequences
  name them in order).
- Unit tests: the renderer's `dpdk { }` block, the stride per plugin
  set, the refusals (no binding for a role, a resource with no or two
  addresses, DPDK without hugepages, a circuit shape the VF cannot
  carry), the entity's MTU on both kinds, the CP's placement and MTU
  verifier.
- A lab suite over a DPDK virtual device, and a hardware suite on the
  build host's NICs once cabled.
