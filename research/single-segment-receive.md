# Research note: single-segment receive (a DPDK port's fast receive path, and jumbo frames as the exception)

Written before implementation, per ADR 0024.

- Issue: osvbng #699
- Phase 1 step or work package: none; found by the load suite
  (design/load.md, "Where the box's limit is")
- Feeds ADRs: 0114

## Question

A box with eight workers stops at about 36 Gb/s of IMIX each way with
its workers nearly idle: at that rate a worker's vectors hold 5 to 11
packets of a possible 256, and the ConnectX port itself discards what
arrives beyond it. VPP's dpdk plugin asks every port for scattered
receive, for frames longer than one buffer, and a port asked for that
cannot use its driver's vectorized receive. Who is blocked: every
operator on a DPDK port, who gets the slow receive path to carry
frames their ports never see. A BNG's access port carries 1500 octets
and its tags; most core ports the same.

## Sources read

- `research/specs/other/vpp-dpdk-plugin-multi-seg.md` (VPP v26.06,
  device/common.c `dpdk_device_setup`, device/init.c): unless
  `disable_multi_seg` is set the plugin asks for
  `RTE_ETH_RX_OFFLOAD_SCATTER` and `RTE_ETH_TX_OFFLOAD_MULTI_SEGS`;
  with it set, the largest frame a port may carry is the smaller of
  the device's and one buffer's data size, and `rte_eth_dev_set_mtu`
  beyond it fails. The section's `no-multi-seg` sets it for every
  port. `disable_rx_scatter` exists and is set from the driver table
  only; no option reaches it for one port.
- `research/specs/dpdk/nic-mlx5.md`: `rx_vec_en`, "enables Rx vector
  if the port is not configured in multi-segment otherwise this
  parameter is ignored"; the table of receive functions, where
  `rx_burst_vec` has Scatter "No" and Large MTU "No" and the scalar
  `rx_burst` has both; `mprq_en` and its parameters.
- `research/specs/dpdk/nic-i40e.md` "Vector RX Pre-conditions" and
  `nic-ixgbe.md` "Feature not Supported by RX Vector PMD", "Vector
  PMD for IXGBE": the Intel drivers choose their receive function by
  the port's offloads too.
- research/mlx5-dataplane-port.md MLX-15: with scatter for VPP's 9000
  octet default the mlx5 PMD reserves eight descriptors a packet, so
  a queue of 8,192 descriptors holds 1,024 packets.
- Our own measurements: design/load.md and "Measured" below.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| SSR-1 | A user plane none of whose ports needs more than one buffer starts its dataplane with single-segment receive, so a DPDK port takes its driver's vectorized receive | nic-mlx5 rx_vec_en and the receive function table; vpp-dpdk-plugin-multi-seg | done | TestStartupConfIsSingleSegmentUnlessJumbo; tests/49-box-compose "A Port Past One Buffer Waits For A Dataplane That Carries Jumbo Frames"; `show hardware-interfaces` on the load box: rx burst mode Vector SSE |
| SSR-2 | Jumbo frames are a launch setting of the user plane, carried in its DataplaneLaunch: set, the dataplane starts multi-segment and a port carries up to the device's MTU | vpp-dpdk-plugin-multi-seg (no-multi-seg is the section's, not a device's); ADR 0048 | done | TestStartupConfIsSingleSegmentUnlessJumbo, TestJumboIsARestartPending; tests/49-box-compose "A Port Past One Buffer Waits For A Dataplane That Carries Jumbo Frames" |
| SSR-3 | With the setting not given, a user plane one of whose ports has an MTU over one buffer starts multi-segment, so a configuration from before the setting keeps forwarding its jumbo frames across an upgrade and a restart | Brandon, 2026-12-16 (fast by default); upgrades in place (ADR 0098) | done | TestLaunchFollowsThePortsWhenJumboIsNotGiven; tests/49-box-compose "A Port Past One Buffer Waits For A Dataplane That Carries Jumbo Frames" |
| SSR-4 | A DPDK port's MTU over one buffer on a dataplane started single-segment is refused by the user plane with the setting and the restart named; it is never truncated or dropped in the transmit path | vpp-dpdk-plugin-multi-seg (max_supported_frame_size); rule 8a | done | TestAPortOverOneBufferIsRefusedOnASingleSegmentDataplane; tests/49-box-compose "A Port Past One Buffer Waits For A Dataplane That Carries Jumbo Frames" (the running port stays at its MTU until the restart) |
| SSR-5 | A change of the setting, or an MTU crossing one buffer with the setting not given, is a restart pending, as every launch setting is; nothing restarts the dataplane by itself | ADR 0048 point 7 | done | TestJumboIsARestartPending; tests/49-box-compose "A Port Past One Buffer Waits For A Dataplane That Carries Jumbo Frames" |
| SSR-6 | A port that is not DPDK's (af_packet) is not bounded by the setting | vpp-dpdk-plugin-multi-seg (the dpdk plugin's ports only) | done | TestAPortOverOneBufferIsRefusedOnASingleSegmentDataplane |
| SSR-7 | The buffer pool sized beside an mlx5 port's receive rings (MLX-15) is right for single-segment: a queue's descriptors are its packets | mlx5-dataplane-port MLX-15 | done | TestTwoMlx5PortsOpenWithTheDefaultPool; tests/66-load-mlx5 searches at 1, 2, 4 and 8 workers on the default, 2026-12-17, each valid |
| SSR-8 | The figures of docs/hardware/throughput.md are the shipped default's | Brandon, 2026-12-15 (figures from result files) | done | docs/hardware/throughput.md "By worker count", from the result files of 2026-12-17: none lost at 10.6, 21.1, 35.9 and 40.9 Gb/s each way with 1, 2, 4 and 8 workers |

## Options the spec leaves open, and the choice

1. **Per port or per user plane.** VPP has the choice per user plane
   only: `no-multi-seg` belongs to the dpdk section, and the one
   field that is per device is not reachable from the configuration.
   A launch setting, then, beside workers and buffers.
2. **The default** (put to Brandon, 2026-12-16): fast, with jumbo
   frames asked for. He chose it over jumbo by default with the fast
   path asked for.
3. **Not given, set, or unset.** The leaf is a boolean with no
   default. Not given, the user plane follows its ports: multi-segment
   exactly when one of them has an MTU over one buffer (SSR-3). That
   is what makes an upgrade safe, since an update leaves VPP running
   and only its next start takes the new default; a box whose core
   MTU is 9000 would otherwise lose that port at its next reboot.
   Given, it is the operator's word either way.
4. **One buffer, as an MTU.** A buffer holds 2,048 octets of frame.
   Less the Ethernet header, two tags and the FCS that is an L3 MTU
   of 2,022; the limit is 2,000, a round number with room for a third
   tag.
5. **The mlx5 multi-packet receive queue** (`mprq_en=1`) with scatter
   left on, which would have kept jumbo frames everywhere: measured,
   and it changed nothing (below). Its receive function is the scalar
   one unless scatter is off as well.

## Measured

tests/66-load-mlx5 on a lab node (ConnectX-5 Ex at 100G in a PCIe 3.0
slot, 1,000 IPoE subscribers, the mix both ways, flow control off,
the ports' discards counted), each way with no loss and within half a
percent:

| Workers | Scattered, as shipped | `no-multi-seg` |
| --- | --- | --- |
| 1 | 9.96 and 12.30 Gb/s | 11.25 and 13.36 |
| 2 | 19.85 and 22.85 | 20.46 and 24.38 |
| 4 | 29.53 and 31.64 | 35.47 and 41.25 |
| 8 | 35.86 and 37.97 | 42.3 to 45 and 45 |

`show hardware-interfaces` reads `rx burst mode: Scalar` as shipped
and `Vector SSE` with the option. With eight workers and the option
the box levels at 27.6 million packets a second through the card with
vectors of 40 to 56: the slot, not the CPU. With `mprq_en=1` and
scatter on, eight workers held 35.47 and 37.97, the receive mode
still Scalar. The single-segment runs had 4,096 descriptors a queue;
the default is measured again as built.

## v0 behavior and audited defects

v0 started VPP with its defaults: multi-segment, the scalar receive.

## Oracles and real equipment

TRex on the peer node, whose own ports receive single-segment (MTU
2000) since the same measurement: at 9000 its own port discarded
frames from 45 Gb/s up.

## No-lock-in and resilience answers

- A second access protocol, a second transport: untouched. A
  transport that adds a header (VXLAN, L2TP, MPLS) raises what a core
  port's MTU must be, which is the operator's number as before; over
  2,000 it is jumbo.
- A non-VPP user plane: the setting says "this user plane carries
  frames over one buffer", which a dataplane without the distinction
  ignores.
- Policy: the leaf is the operator's; not given, the ports' MTUs
  decide, which are the operator's too.
- Resilience: a launch setting is a member's own. A group's members
  carry the same MTU on the group's ports already (ADR 0052 point 4),
  so they agree on whether they need it.

## Exit

- Go tests of the launch settings, the rendered startup file, the
  refusal of a port over one buffer and the control plane's
  projection.
- tests/44-hw-mlx5, tests/49-box-compose and tests/62-hw-lag on the
  default, and a case that a port at 9000 is carried when jumbo
  frames are set.
- tests/66-load-mlx5's search at 1, 2, 4 and 8 workers on the
  default.
