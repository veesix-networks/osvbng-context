# ADR 0148 - A port's rings are sized in its user plane's configuration

- Status: Accepted (the two places, the leaf names and the unchanged
  defaults are Brandon's, 2026-12-30 in session; points 3 to 5, the
  sizes a ring may have, the refusal on a port with no ring of its own
  and the cut to the card's largest, he accepted on 2026-12-31)
- Date: 2026-12-30
- Deciders: Brandon

## Context

The descriptors of a DPDK port's queues were fixed in the user plane:
VPP's 1024 to receive and to transmit, and 8192 to receive on a
ConnectX port (ADR 0052 point 7 as amended). An operator testing
1.2.1 on Intel cards lost frames under load with that ring, patched
the number and stopped losing them, and asked for a setting (osvbng
#1065). There was none: the number is in no flag, no environment
variable and no leaf.

VPP's startup configuration sizes rings in two places: `dev default`
for every device, and a device's own `dev` section, which wins.

What a card takes, read from the DPDK that VPP 26.06 builds and from
`show hardware-interfaces` on the lab's X520:

| Driver | Smallest | Largest | Step |
| --- | --- | --- | --- |
| ixgbe (X520, 82599) | 64 | 8192 | 8 |
| iavf (an Intel VF) | 64 | 4096 | 32 |
| ice (E810) | 64 | 8160 | 32 |
| mlx5 (ConnectX) | - | the card's largest work queue | a power of two |

A receive ring past a card's largest failed every queue's setup and
left the port in error; a transmit ring past it VPP cuts to the
largest with a warning.

## Decision

1. **Four leaves, in VPP's own two places.**
   `/user-planes/user-plane/dataplane/config/rx-descriptors` and
   `tx-descriptors` are every port's of that user plane;
   `ports/port/config/rx-descriptors` and `tx-descriptors` are one
   port's and win. The names are DPDK's and VPP's, which is what the
   operator reads in `show hardware-interfaces`.
2. **Nothing changes for a user plane that sets none.** Unset, a port
   keeps 1024 and 1024, and a ConnectX port its 8192 to receive. No
   default is moved here: a larger ring costs memory and cache on
   every box, and one lab's loss is not a measurement of every card.
   A ring left at VPP's own size is not written to startup.conf, so
   the rendered configuration of such a user plane is byte for byte
   what it was and no update reports a restart pending for it.
3. **They are settings of the dataplane's start (ADR 0048).** Both
   pairs ride `DataplaneLaunch` (contract v0.37): `rx_descriptors`
   and `tx_descriptors`, and `port_descriptors` by role name. A
   change is classed dataplane-restart, held by the user plane and
   reported pending until a dataplane started with it runs. The user
   plane resolves each port (its own, else the user plane's, else the
   driver's size for the card) and writes it on that port's `dev`
   line; `dev default` is left to the af_packet ports' queues. The
   members of an aggregate take their role's. A user plane says it
   does this with the capability `port_descriptors`.
4. **What is refused, and where.** A ring is a power of two from 64 to
   32768: the range is the schema's, the power of two the verifier's
   at commit and the user plane's again when it takes the entity. A
   port's own size is refused at commit where the operator named a
   kernel interface as the port's device, since af_packet has no ring
   of the dataplane's and a size that did nothing would read as
   taken. The user plane's size passes such a port by.
5. **A size past a card's largest is cut to it, never a dead port.**
   The control plane does not know the card: a port on vfio-pci shows
   it nothing but an address, and the limits are the poll-mode
   driver's, known inside VPP at start. osvbng-vpp patch 0034 cuts a
   receive ring to the device's largest with VPP's warning, as VPP
   does a transmit ring. The docs give the limits of the cards the
   lab holds.
6. **The buffer pool follows the rings** where `packet-buffers` is
   unset, as it has since osvbng #719 and #713: every receive
   descriptor of every queue owns a buffer, and a transmit ring can
   hold as many as it has descriptors. A `packet-buffers` the
   operator set is theirs, and is refused when the rings would fill
   it.

## Consequences

- A ConnectX port given an explicit receive size loses the 8192 it
  had by default. With jumbo frames on, the mlx5 driver spends
  several descriptors a packet, so a smaller number is a much smaller
  ring there; the docs say so.
- What a port was actually given is read in VPP
  (`show hardware-interfaces`), not in the control plane's state. A
  size that was cut is in VPP's log and nowhere of ours.
- Rule 9: the leaves say descriptors of a queue, which every
  poll-mode dataplane has; another driver maps them to its own start.
  Rule 10: a ring is a port's on one user plane and nothing of a
  group's; the members of a group may be sized differently.

## Alternatives considered

- **Raise the default.** Refused for now: no measurement here shows
  1024 losing on a card with a worker free to read it, and the load
  suites hold zero loss at it.
- **One leaf on the port only.** Simpler, and a box with eight ports
  would say the same number eight times.
- **Render the user plane's size as `dev default`.** It is where VPP
  puts it, but the ConnectX default differs from the others', and
  `dev default` would then be written for some user planes and not
  others; one resolved line a port reads plainly.
- **Refuse a size past the card's limit at commit.** The control
  plane cannot know the card under vfio-pci.
