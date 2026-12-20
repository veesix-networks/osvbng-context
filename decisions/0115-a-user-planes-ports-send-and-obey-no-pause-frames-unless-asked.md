# ADR 0115 - A user plane's ports send and obey no pause frames unless asked

- Status: Accepted
- Date: 2026-12-16
- Deciders: Brandon

## Context

A ConnectX port comes up with Ethernet flow control on in both
directions, as the kernel's driver leaves it, and DPDK does not touch
it. A user plane past what it can forward then pauses its neighbours
instead of discarding, which moves its overload into an OLT's or a
core router's buffers. The load suite found it as 115 million pause
frames that hid the box's limit (research/port-flow-control.md,
osvbng #708). Put to Brandon on 2026-12-16: off by default with a
port setting, or the NIC's default documented. He chose off.

## Decision

1. **Off by default.** When a user plane takes a port it turns
   sending and obeying pause frames off, and pause autonegotiation
   with them.
2. **`flow-control` is a leaf of a port** (osvbng-user-planes),
   carried in DataplanePort (`flow_control`). True turns both
   directions on. It applies live.
3. **It is set on the port's kernel interface**: a ConnectX port's
   (its flow control is the kernel interface's even under DPDK) and
   an af_packet port's. Nothing in VPP changes.
4. **A port this user plane cannot set is refused when on is asked
   for.** An Intel port under DPDK has flow control off from its
   driver and no call to change it; off is already true there. A
   kernel interface with no pause parameters is the same.

## Consequences

- An overloaded user plane discards, and its counters say so; its
  neighbours are not slowed.
- An upgrade turns pause off on ConnectX ports that had it on by
  default. An operator who relied on it sets the leaf.
- The load suite no longer has to switch the box's side off, and
  checks that the product did.
- The contract gains a field (DataplanePort.flow_control).

## Alternatives considered

- **Leave the NIC's default and document it.** The operator learns of
  it from a neighbour's buffers.
- **A patch to VPP's dpdk plugin** calling `rte_eth_dev_flow_ctrl_set`
  from a device option. It would cover Intel ports' "on", which
  nobody has asked for, at the price of a patch to carry and a
  setting that only takes at a dataplane start.
- **Separate send and obey.** No request for it.

## Amendment (2026-12-20, osvbng #842): a port with flow control off keeps its whole receive buffer

Point 1 turned pause frames off and measured nothing else about the
port. A ConnectX card sizes a port's receive buffer by its pause
setting: 262,016 bytes on a ConnectX-5 while the port sends pause
frames, 20,352 bytes from the moment `ETHTOOL_SPAUSEPARAM` turns them
off (`dcb buffer show`, both lab nodes, firmware 16.31.1014). That is
about five microseconds of 30 Gb/s. The card waits on the host for
PCIe credits two to five per cent of the time under that load
(`outbound_pci_stalled_wr`), and with the short buffer a longer wait
is frames discarded at the port, counted in `rx_discards_phy` alone,
on a user plane whose workers and receive queues had room. It failed
the half-hour soak of tests/66-load-mlx5 with a few hundred frames
lost in one or two moments on both ports at once (osvbng #810), and
at 38 Gb/s each way a port set to 20,352 bytes lost millions of
frames in minutes where the same port set to 262,016 lost none
(research/port-flow-control.md has every measurement, and what was
ruled out first).

5. **Where the user plane turns a port's flow control off, or finds
   it off, it gives the port the whole of its receive buffer.** It is
   set where the pause parameters are, on the port's kernel interface,
   over DCB netlink (`DCB_ATTR_DCB_BUFFER`), at every apply of the
   port, and only a buffer that is short is written.
6. **A port an operator has laid out is left as it is**: priority
   flow control on any priority, priorities spread over more than one
   buffer, or a second buffer with a size. Those are DCB settings
   somebody made, and the user plane has no leaf for them.
7. **A buffer that cannot be read or set does not refuse the port.**
   An interface with no such setting (anything but mlx5 today) has
   nothing to keep. One that refuses the write is logged with what
   the port was left with, as a pause setting that cannot be turned
   off is.

A port whose `flow-control` leaf is true is not touched: the card
gives a port that sends pause frames its whole buffer itself. Once
written the size is the driver's to keep, and the card no longer
changes it when the pause setting moves.

