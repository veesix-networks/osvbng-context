# ADR 0150 - A port holds a group's virtual MAC in software where its device has no filter

- Status: Accepted (Brandon, 2026-12-31 on osvbng #1072: the virtual
  MAC is mandatory on every port and must work everywhere, and
  software is never the path where the card can filter)
- Date: 2026-12-31
- Deciders: Brandon
- Amends: ADR 0052 point 10

## Context

A resilience group's virtual MAC is a secondary address on each
circuit's port (ADR 0028). A DPDK port takes it as a hardware MAC
filter entry and skips the software destination check, and ADR 0052
point 10 had bng_srg refuse the group where the device refused the
entry: a PMD with no filter operation (net_af_packet, which keeps one
address) and an Intel virtual function whose filter pool is full.
Better a refused group than an active one whose frames the card
drops.

ADR 0149 puts every circuit in a group. A port that refuses a group
then carries no subscriber at all, and the refusal that was a detail
of two port types became "this port cannot be used". The first suite
to meet it was tests/22-dpdk-vdev, whose circuit had been left out of
any group for exactly this reason.

VPP has the other way already: an Ethernet interface set to accept
all (`ETHERNET_INTERFACE_FLAG_ACCEPT_ALL`) is promiscuous at the
device and loses its L3 status, and ethernet-input then checks every
unicast destination against the interface's primary and secondary
addresses (ethernet/node.c). It is how a kernel interface under VPP's
own af_packet has always held a virtual MAC.

## Decision

1. **The device's filter first, always.** bng_srg asks the device to
   add the virtual MAC, as before. On a card that can, nothing
   changes and the workers pay nothing.
2. **Where the device has none, the port holds the MAC in software.**
   bng_srg makes the port promiscuous and adds the MAC to the
   interface's secondary addresses itself; ethernet-input drops what
   is addressed to neither. The port leaves promiscuous mode with its
   last such MAC.
3. **It is said, never silent.** A notice in VPP's log the first time
   a port goes that way, with the device's own error, and `show bng
   srg ports` lists each port's virtual MACs as `device` or
   `software`. The cost is that port's hardware filtering and one
   compare a frame, on that port alone.
4. **Refused only where neither works.** A device that will not go
   promiscuous (a virtual function its host does not trust) refuses
   the group by name, as ADR 0052 point 10 had it. The dpdk plugin is
   patched to report that refusal (osvbng-vpp patch 0037): it set the
   flag and did not read the device's answer.
5. **A public cloud is outside this, by its network.** AWS, Azure and
   GCP deliver a frame only to an address they assigned and drop one
   sent from another, whatever the guest's port accepts. A group
   there rides a tunnel (a VXLAN terminator, an LNS tunnel group),
   whose inner frames the cloud does not read. Not measured on any of
   them: the lab has no account there.

## Consequences

- A kernel interface under DPDK, a virtio port whose host gives it no
  MAC table, and a virtual function with a full filter pool on a
  trusted VF hold a group. tests/22 has a subscriber on a grouped
  port.
- A port in software mode receives every frame on its wire and drops
  the foreign ones in VPP. On an access VLAN shared with other
  devices that is load the card would have shed; the notice and the
  show command are how an operator learns it and gives the card room
  (fewer MACs on the VF's host, a trusted VF, another card).
- A port that is admin down when its group activates was, as first
  built, made promiscuous when it started, where the device's answer
  is not read. Closed on 2026-12-31 (osvbng-vpp #98): the device is
  asked when the mode is set, whether the port is up or down, since
  ethdev keeps a stopped port's setting and replays it at its start.
  Measured on an 82599 virtual function, which has no unicast
  promiscuous mode: asked while down, it is not believed promiscuous.

## Alternatives considered

- **Keep the refusal and say such a port carries no subscribers.**
  It was the first proposal and Brandon refused it: the virtual MAC
  is mandatory and must work on every port that can be made to.
- **Software filtering on every port.** One path, and it costs every
  card its filter. Refused by Brandon in the same words: the card
  filters wherever it can.
- **A group with the port's own MAC as its virtual MAC on a single
  box.** No filter entry is needed, and the MAC changes when a second
  user plane joins, which is what ADR 0149 exists to prevent.
