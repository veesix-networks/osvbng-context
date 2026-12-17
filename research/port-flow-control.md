# Research note: Ethernet flow control on a user plane's ports

Written before implementation, per ADR 0024.

- Issue: osvbng #708
- Phase 1 step or work package: none; found by the load suite
- Feeds ADRs: 0115

## Question

A ConnectX port comes up sending and obeying pause frames. A user
plane past what it can forward then pauses its neighbours instead of
discarding: the OLT or the core router holds the frames in its own
buffers, and the user plane's overload becomes theirs. The load suite
met it as a measurement fault (the box's ports had sent 115 million
pause frames, design/load.md); on a network it is a BNG slowing the
devices around it. Who is blocked: an operator on ConnectX ports, who
is not told and has nothing to set.

## Sources read

- `research/specs/dpdk/pmd-flow-control-defaults.md` (DPDK 26.03):
  mlx5's flow control is the kernel interface's, read and written
  with `ETHTOOL_GPAUSEPARAM` and `ETHTOOL_SPAUSEPARAM` and touched
  only when the application calls `rte_eth_dev_flow_ctrl_set`; ixgbe
  sets `fc.requested_mode = ixgbe_fc_none` at init; i40e sets
  `I40E_FC_NONE` at init under the comment "Disable flow control".
- `research/specs/other/vpp-dpdk-plugin-multi-seg.md` and the rest of
  VPP v26.06's dpdk plugin: nothing in it calls
  `rte_eth_dev_flow_ctrl_set` and no option names flow control.
- IEEE 802.3 Annex 31B is not in the corpus and is not needed: nothing
  here builds or reads a pause frame.
- Measured: `ethtool -a` on both lab nodes' ConnectX-5 ports, `RX: on
  TX: on` as the kernel's mlx5 driver brings them up; the pause
  counters after the first load runs.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| PFC-1 | A port of a user plane neither sends nor obeys pause frames unless the operator asks for it | Brandon, 2026-12-16 | done | TestPortFlowControlIsOffUnlessSet, TestAPortsFlowControlIsSetOnItsKernelInterfaces; tests/49-box-compose "The ConnectX Port Sends And Obeys Pause Frames Before The UP Takes It", "The UP Turned Flow Control Off On The Port It Took, And A Leaf Turns It On" |
| PFC-2 | Flow control is a setting of the port, changed live | Brandon, 2026-12-16; pmd-flow-control-defaults (mlx5: the kernel interface's, set by ioctl at any time) | done | TestThePortEntityCarriesFlowControl, TestSetPause; tests/49-box-compose "The UP Turned Flow Control Off On The Port It Took, And A Leaf Turns It On" |
| PFC-3 | A port whose flow control this user plane cannot set is refused when it is asked for on, by name, and is left alone when it is not | rule 8a; pmd-flow-control-defaults (ixgbe, i40e: off, and VPP offers no call) | done | TestFlowControlThatCannotBeSet |
| PFC-4 | A kernel interface that has no pause parameters (a veth) is not a failure when flow control is off | measured (ethtool on a veth: Operation not supported) | done | TestFlowControlThatCannotBeSet, TestSetPause |
| PFC-5 | The load suite holds the box to it: a run on a box whose ports have flow control on is not valid | design/load.md | done | tests/66-load-mlx5 every case (merge.py refuses a run whose box ports have it on; the rig no longer turns the box's off): measured 2026-12-17 with pause set on both ports before the box started, off once the user plane took them, the run valid |

## Options the spec leaves open, and the choice

1. **The default** (put to Brandon, 2026-12-16): off, with a port
   setting to turn it on. He chose it over leaving the NIC's default
   and documenting it.
2. **Where it is set.** For an mlx5 port, on its kernel interface,
   which is exactly what DPDK's own call would do; the agent already
   sets ethtool features on kernel interfaces it takes
   (internal/kernelnet, osvbng #678). No VPP change. An af_packet
   port's kernel interface is set the same way.
3. **Intel ports under DPDK.** Their drivers turn flow control off at
   init and VPP offers no way to turn it on. Off, the default, is
   already so. On is refused (PFC-3) until VPP can be asked, which
   would be a patch in osvbng-vpp that nobody has asked for.
4. **Both directions together.** One boolean for sending and obeying.
   Asymmetric pause exists and nobody has asked for it.
5. **Autonegotiation of pause** is turned off with it: a port that
   negotiates could have it turned back on by its neighbour.

## v0 behavior and audited defects

v0 left every NIC as it came up.

## Oracles and real equipment

`ethtool -a` and `ethtool -S` on the port's kernel interface: the
pause settings and the pause counters. The load suite reads both
around every run.

## No-lock-in and resilience answers

- Access protocols and transports: untouched.
- A non-VPP user plane: the setting says what the port does on the
  wire; a hardware user plane applies it its own way or refuses it.
- Policy: the operator's, a leaf a port.
- Resilience: a member's port is its own. The members of a group
  should agree, as they do on MTU; nothing enforces it and nothing
  breaks if they differ.

## Exit

- Go tests of the ioctl's steps and of the port's apply for each kind
  of port.
- tests/49-box-compose: the ConnectX port and the kernel interface
  read off by `ethtool -a` once the user plane has them, and on again
  after the leaf is set.
- tests/66-load-mlx5 with the suite's own switch on the box's side
  removed.
