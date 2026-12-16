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
