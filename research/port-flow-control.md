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
- Linux v6.12 `drivers/net/ethernet/mellanox/mlx5/core/en/port_buffer.c`
  and `en_dcbnl.c` (read 2026-12-20 for PFC-6): a port's receive
  buffers are the PBMC register's, read and set through
  `dcbnl_getbuffer` and `dcbnl_setbuffer` (`DCB_ATTR_DCB_BUFFER`,
  `struct dcbnl_buffer`: the buffer of each priority, eight sizes and
  the total). The driver's pause path (`mlx5e_ethtool_set_pauseparam`)
  writes the pause setting and no buffer: the resize on a pause
  change is the card's own. `dcbnl_setbuffer` marks the buffer manual
  and the card leaves a manual size alone afterwards.
- Measured 2026-12-20 for PFC-6 (osvbng #842; ConnectX-5 Ex, firmware
  16.31.1014, kernel 6.12.117, both lab nodes, the box of
  tests/66-load-mlx5 with eight workers and 8,192 descriptors a
  queue):
  - `dcb buffer show dev <port>`: `buffer-size 0:262016b` of
    `total-size 262016b` with pause on, `0:20352b` as soon as
    `ethtool -A <port> rx off tx off` returns, `0:262016b` again with
    pause back on. After `dcb buffer set dev <port> buffer-size
    0:262016` the size stays through pause off and on.
  - The soak (30 Gb/s of IMIX each way for half an hour) on ports the
    user plane had taken: lost in six runs of ten, a few hundred
    frames a port in one or two moments, both ports in the same two
    seconds, in `rx_discards_phy` and nowhere else; VPP's rx-miss 0.
  - Not a worker or the barrier: one worker taken off its CPU for 50
    ms, and all eight for 8 ms, lost frames in rx-miss (the receive
    queue's count) and none in `rx_discards_phy`; eight held for 6.5
    ms lost nothing, which is the 8,192 descriptor queue's depth at
    this rate.
  - Not the main thread's queries of the card: 970,000 link queries
    (the PMD's `SIOCGIFFLAGS` and `ETHTOOL_GLINKSETTINGS` twice) from
    a process outside VPP under load lost nothing, and VPP polling
    the link every 5 ms in place of every 100 ms lost nothing in
    five minutes. A run with the poll at 3 s that lost nothing was
    chance, as were two with the control processes moved off the
    main thread's CPU.
  - Not the PCIe link: a loss with the card's
    `tx_pci_signal_integrity` and the root port's correctable error
    status unchanged across it.
  - Not the generator: TRex stopped for milliseconds on purpose, and
    a 190 microsecond stall of all its cores by the kernel's machine
    check timer, lost nothing at the box.
  - `outbound_pci_stalled_wr` reads 2 to 5 under 30 to 38 Gb/s each
    way and 0 idle: the share of a second the card had frames for the
    host and no PCIe credit to write them.
  - The same box, minutes apart, pause off throughout, 38 Gb/s each
    way for 150 s: buffer 0 at 20,352 bytes lost 8.9 and 5.9 million
    frames a port in two runs, at 262,016 bytes none in two runs. A
    buffer set to 20,352 by hand loses more than one the card left at
    20,352 (10 million in four minutes at 30 Gb/s against a few
    hundred in half an hour); what the card does differently between
    the two was not found, and the product needs neither.
  - With the buffer whole the soak lost nothing in one run and 195
    frames in another: one discard on the access port alone, the core
    port none, rx-miss 0, four minutes in. Before, an event was 300
    to 570 frames on both ports at once. The short buffer is a cause
    and not the only one. What was left was the load rig's generator
    sending its cores' batches in step (design/load.md, osvbng #810,
    found 2026-12-21), which a forwarder with no osvbng in it,
    testpmd, discarded the same way.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| PFC-1 | A port of a user plane neither sends nor obeys pause frames unless the operator asks for it | Brandon, 2026-12-16 | done | TestPortFlowControlIsOffUnlessSet, TestAPortsFlowControlIsSetOnItsKernelInterfaces; tests/49-box-compose "The ConnectX Port Sends And Obeys Pause Frames Before The UP Takes It", "The UP Turned Flow Control Off On The Port It Took, And A Leaf Turns It On" |
| PFC-2 | Flow control is a setting of the port, changed live | Brandon, 2026-12-16; pmd-flow-control-defaults (mlx5: the kernel interface's, set by ioctl at any time) | done | TestThePortEntityCarriesFlowControl, TestSetPause; tests/49-box-compose "The UP Turned Flow Control Off On The Port It Took, And A Leaf Turns It On" |
| PFC-3 | A port whose flow control this user plane cannot set is refused when it is asked for on, by name, and is left alone when it is not | rule 8a; pmd-flow-control-defaults (ixgbe, i40e: off, and VPP offers no call) | done | TestFlowControlThatCannotBeSet |
| PFC-4 | A kernel interface that has no pause parameters (a veth) is not a failure when flow control is off | measured (ethtool on a veth: Operation not supported) | done | TestFlowControlThatCannotBeSet, TestSetPause |
| PFC-5 | The load suite holds the box to it: a run on a box whose ports have flow control on is not valid | design/load.md | done | tests/66-load-mlx5 every case (merge.py refuses a run whose box ports have it on; the rig no longer turns the box's off): measured 2026-12-17 with pause set on both ports before the box started, off once the user plane took them, the run valid |
| PFC-6 | A port whose flow control is off holds the whole of its receive buffer, unless an operator has laid its buffers out | measured 2026-12-20 (osvbng #842): a ConnectX-5 cuts the buffer from 262,016 to 20,352 bytes when pause is turned off, and discards under load with it | done | TestKeepWholeReceiveBuffer, TestReceiveBufferThatCannotBeKept, TestAPortWithFlowControlOffKeepsItsWholeReceiveBuffer; tests/49-box-compose "A ConnectX Port Left A Short Receive Buffer Is Given The Whole Of It"; tests/66-load-mlx5 every case (merge.py refuses a run on a port that holds less than its whole buffer) |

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
6. **The receive buffer with pause off** (PFC-6, ADR 0115's
   amendment). The whole of the port's buffer to the one buffer its
   priorities use, set over DCB netlink where the pause parameters
   are set. Turning pause back on to get the card's own sizing was
   not an option (point 1). A leaf for the size was not either: there
   is one right value on a port nobody has laid out, and a port
   somebody has is left alone.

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
- PFC-6: Go tests of the DCB request, of each layout that is left
  alone and of the port's apply; tests/49-box-compose starts the box
  on a ConnectX port set to a short buffer and reads the whole back;
  tests/66-load-mlx5 refuses a run on a port that holds less.
