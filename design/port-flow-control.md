# Port flow control

Design for osvbng #708, satisfying ADR 0115, from
research/port-flow-control.md (ledger PFC). A user plane turns
Ethernet pause off on the ports it takes, and a port's leaf turns it
on.

## The setting

`/user-planes/user-plane/ports/port/config/flow-control`, a boolean,
default false (module osvbng-user-planes). It is carried in the
port's DataplanePort as `flow_control` (contract v0.28) and applies
live: a change is hitless at commit.

## The user plane

`internal/kernelnet.SetPause(ifname, on)` reads the interface's pause
parameters (`ETHTOOL_GPAUSEPARAM`) and writes them
(`ETHTOOL_SPAUSEPARAM`) only when they differ: both directions on or
both off, pause autonegotiation off either way. An interface without
the parameters, to read or to set, is `ErrNoPause`.

The VPP driver calls it at every apply of a DataplanePort
(`applyFlowControl`), on the port's kernel interfaces:

| The port | Its kernel interface | Off (the default) | On |
| --- | --- | --- | --- |
| A ConnectX device under DPDK | the device's own, `/sys/bus/pci/devices/<addr>/net/*` | set | set |
| A kernel interface DPDK reads through a vdev, or an af_packet port | that interface | set | set |
| An Intel device on vfio-pci | none | nothing to do: its DPDK driver keeps it off | refused |
| An interface with no pause parameters (a veth) | - | nothing to do | refused |

An aggregated port is every member's device. A kernel that refuses to
turn it off (a missing capability) does not refuse the port: the
warning `flow control left on` names it, and forwarding goes on. A
refusal to turn it on refuses the port, since that was asked for.

The user plane needs CAP_NET_ADMIN in the network namespace the
interface is in, which every way of running it already gives it
(deploy/box's capability list, the charts', the unit's root).

## The load suite

`tests/lib/load/run.sh` no longer turns flow control off on the box;
it still does on the generator. merge.py's check that neither end has
it on, and that neither sent a pause frame, is then a check of the
product (PFC-5).

## Ledger mapping

| Id | Where | Proof |
| --- | --- | --- |
| PFC-1, PFC-2 | kernelnet `SetPause`; the driver's `applyFlowControl`; userplanes `portEntity` | `TestSetPause`, `TestAPortsFlowControlIsSetOnItsKernelInterfaces`, `TestThePortEntityCarriesFlowControl`, `TestPortFlowControlIsOffUnlessSet`; tests/49-box-compose "The UP Turned Flow Control Off On The Port It Took, And A Leaf Turns It On" |
| PFC-3, PFC-4 | the driver's `applyFlowControl` | `TestFlowControlThatCannotBeSet` |
| PFC-5 | tests/lib/load/run.sh, merge.py | tests/66-load-mlx5 |
