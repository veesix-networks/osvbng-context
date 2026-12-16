# Single-segment receive

Design for osvbng #699, satisfying ADR 0114, from
research/single-segment-receive.md (ledger SSR). A user plane's
dataplane starts with VPP's `no-multi-seg` unless it carries jumbo
frames, so a DPDK port takes its driver's vectorized receive.

## The setting

`/user-planes/user-plane/dataplane/config/jumbo-frames`, a boolean
with no default (module osvbng-user-planes). It is carried to the
user plane in its DataplaneLaunch as `jumbo_frames` (contract v0.27),
beside the workers and the buffers, and like them it is what the
next dataplane start takes.

What the control plane sends (`internal/cp/userplanes`, the launch
projection):

| The leaf | Any port of the user plane with an MTU over 2,000 | `jumbo_frames` |
| --- | --- | --- |
| true | - | true |
| false | - | false |
| not given | yes | true |
| not given | no | false |

A user plane with none of the launch leaves set and no port over the
limit still gets no DataplaneLaunch, as before: the default of an
absent entity is single-segment.

## The user plane

`launchSettings.Jumbo` (the VPP driver) is part of what one VPP life
starts with and of the launch record, compared whole for the pending
restart (SSR-5). `renderDPDK` writes `no-multi-seg` into the dpdk
section when it is false.

A DataplanePort whose MTU is over `singleSegmentMTU` (2,000) on a
DPDK port, while the running dataplane was started single-segment,
is refused (SSR-4):

    dataplane_port <id>: mtu 9000 is over one receive buffer (2000)
    and this dataplane was started without jumbo frames: set
    dataplane/config/jumbo-frames on the user plane, or restart its
    dataplane if it is set

An af_packet port is not checked (SSR-6). A VPP adopted with a launch
record from before the setting reads as single-segment in the
comparison while it runs multi-segment, which is the wider of the
two: nothing it carries is refused, and its next start is the
default's.

The receive rings (MLX-15): an mlx5 queue is still given 8,192
descriptors, which single-segment are 8,192 packets, and the pool
sized beside the rings is the same number of buffers (SSR-7).

## Ledger mapping

| Id | Where | Proof |
| --- | --- | --- |
| SSR-1, SSR-2 | the driver's `settingsOf`, `renderDPDK` | `TestStartupConfIsSingleSegmentUnlessJumbo`; tests/44-hw-mlx5 on the default |
| SSR-3 | userplanes `Reconcile` | `TestLaunchFollowsThePortsWhenJumboIsNotGiven` |
| SSR-4, SSR-6 | the driver's `applyPort` | `TestAPortOverOneBufferIsRefusedOnASingleSegmentDataplane` |
| SSR-5 | `launchSettings` compared whole | `TestJumboIsARestartPending` |
| SSR-7 | `rxRingBuffers` unchanged | `TestTwoMlx5PortsOpenWithTheDefaultPool` |
| SSR-8 | docs/hardware/throughput.md | tests/66-load-mlx5 |
