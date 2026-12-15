# Port aggregation: a port carried by several links

- Issue: osvbng #675
- Decisions: ADR 0111 (this), ADR 0052 (ports), ADR 0048 (launch
  settings), ADR 0038 point 9 (the tracked link)
- Research: research/port-aggregation.md (ledger AGG)
- Status: built in part, 2026-12-15; see "As built"

A role the node binds to several devices is one port. This document
says where each piece lives and which test proves each ledger row.

## The node's binding

`OSVBNG_DPDK_PORTS` (`dpdk-ports`) takes `role:dev+dev`, each `dev` a
PCI address or a device plugin resource that gives exactly one, as a
single one does today. `OSVBNG_HOST_PORTS` (`host-ports`) and the
lab's `dpdk-vdevs` take `if+if:role`. A device named twice, in one
role or two, fails the agent, as a malformed binding does.

The driver's `dpdkPort` and host port tables gain the member's
position; a role with one device has no position and no bond. The
order of the binding is the order of the members, and the first is
the one whose MAC the bond takes (AGG-4).

## In VPP

- **DPDK members** are rendered into startup.conf as
  `dev <pci> { name <role>-m<n> ... }`, queues and descriptors as a
  port's are today. A vdev member is renamed to `<role>-m<n>` by its
  kernel interface's MAC, as a vdev port is renamed to its role.
- **Kernel interface members** are af_packet interfaces created as a
  host port's is, then renamed `<role>-m<n>`.
- **The bond** is made after the launch, once per dataplane life, by
  `bond_create2` with the held type and hash and the first member's
  MAC as a custom MAC, renamed to the role, and each member added
  with `bond_add_member` and the held LACP flags. The members are set
  admin up by the driver and stay up; the bond's admin state is the
  port's, down until its DataplanePort names it (ADR 0052 point 5).
  The lacp plugin is enabled in startup.conf when any role is
  aggregated.
- **Adoption.** A running dataplane's bond is found by the role's
  name and device type, its members by `sw_member_interface_dump`;
  nothing is created or changed, so an agent restart flaps nothing
  (AGG-18). A bond whose members are not the binding's is a fault of
  the port, reported at its DataplanePort.
- **MTU.** `applyPort` sizes each member's device before the bond's
  interfaces on a grow and after them on a shrink, as it sizes a
  single device (AGG-9). A kernel interface member is sized in the
  kernel with room for two tags, as a host port is.
- **The virtual MAC** is added to the bond; VPP adds it to every
  member and the refusal of one is the refusal the group already
  reports (AGG-10). No driver change.

## Launch settings

`launchSettings` gains the aggregation of each aggregated role as one
canonical string (`access0=LACP/L34/FAST/ACTIVE;...`, roles sorted),
so the struct stays comparable and the record on disk says what the
life started with. `applyPort` on an aggregated role holds the
entity's aggregation as desired; `RestartPending` compares it with
what the life started with. A role with no aggregation held starts
with the defaults (ADR 0111 point 4).

Refused at `applyPort`, by name: an aggregation on a role bound to
one device; `STATIC` on kernel interface members (point 8);
`min-links` above the number of members bound.

## The link and minimum links

The port's link in `links.go` is derived for an aggregated role: the
number of members in the aggregate against `min-links`.

- A member's link comes from where a port's does: VPP's interface
  events for a DPDK member, the kernel's carrier for a kernel
  interface member.
- With `LACP` a member is in the aggregate when its link is up and
  its actor state has collecting and distributing set, read with
  `sw_interface_lacp_dump` on a one second tick that runs only while
  an LACP aggregate exists. A link loss is acted on at once from the
  event; the tick catches the case LACP alone sees (a partner that
  stops answering on a link that stays up), which LACP itself takes
  three seconds to declare.
- A change of the derived link goes through `portLinkChanged`, the
  path a single port's link takes, so the status report and the
  group's own reaction need nothing new (AGG-7, AGG-17).

## The contract (v0.24)

- `DataplanePort.aggregation`: `lag_type`, `hash`, `lacp_interval`,
  `lacp_mode`, `min_links`. Absent on a port that is not aggregated.
- `PortStatus.members`: for an aggregated port, one entry a member in
  binding order with `index`, `link_up`, `in_aggregate`,
  `partner_system_id` and `partner_key` (AGG-11). The index is the
  position; no device crosses.
- `Capabilities.port_aggregation`: true when the bonding and lacp
  messages are in the running dataplane (AGG-12).

## The control plane

`osvbng-user-planes` gains `ports/port/aggregation/config` with the
five leaves and `aggregation/state` with the members. The verifier
refuses an aggregation on a user plane that is associated without the
capability. The reconciler renders the container into the
DataplanePort; the impact classifier classes a change of `lag-type`,
`hash`, `lacp-interval` or `lacp-mode` as `dataplane-restart` and
`min-links` as hitless. The state is filled from the status report.

## osvbng-vpp

- **bng_l2gw** (AGG-14): the feature enable on a port that is a bond
  walks the bond's members and enables `bng-l2gw-input` on each,
  ordered after `bond-input`; a member added to an armed bond is the
  driver's next re-assert of the same call. The node reads the
  receive interface, which is the bond's by then, so its tables are
  keyed as they are.
- **bng_qos** (AGG-15): `serves_port` on a bond asks each member's
  receive queues.
- Clocks per packet before and after on both plugins' rows, and the
  bond's own nodes measured on the terminated IPoE and PPPoE rows
  with a two-member bond of pg interfaces (AGG-16).

## Ledger mapping

| Id | Where | Proof |
| --- | --- | --- |
| AGG-1 | binding parse; nothing of a member in the contract | unit: the entity and the status carry positions only; `TestPortEntitiesPlacedPerUP` extended |
| AGG-2 | the bond's index as the role's `PortIndex` | suite: IPoE and PPPoE subscribers on an aggregated access port, an uplink on an aggregated core port |
| AGG-3 | rename of the bond and the members | unit: establish and adopt by name; suite: an agent restart |
| AGG-4 | custom MAC from the first member | unit; suite: the MAC equal across a dataplane restart |
| AGG-5 | YANG, reconciler | unit: the rendered entity per leaf |
| AGG-6 | launch settings, classifier | unit: pending after a change of type; suite: the change takes effect on restart-dataplane |
| AGG-7 | derived link | unit: the count against min-links; suite: one member down keeps sessions, below the minimum the group moves |
| AGG-8 | VPP | suite: with the partner's LACP stopped on one link, no frame leaves on it |
| AGG-9 | applyPort | unit: every member sized, grow and shrink order; suite: a full size frame both ways after an MTU change |
| AGG-10 | VPP | suite: the group's virtual MAC answers on both members |
| AGG-11 | status report, YANG state | unit; suite: the state names the partner |
| AGG-12 | capability, verifier | unit: the commit refused on a UP without it |
| AGG-13 | linux-cp on the bond | suite: BGP up over an aggregated core port |
| AGG-14 | bng_l2gw | tests/64-l2gw-lag: the static map and the lines forward both ways with access0 and handoff0 aggregated, on each member alone |
| AGG-15 | bng_qos | unit in the perf rig: the owner is a worker of a member's queue; suite 32's shaper case on an aggregated port |
| AGG-16 | perf rig | PERF.md rows |
| AGG-17 | derived link into the group | tests/63-lag-switchover: the operator's switchover both ways, and the control plane's promotion both ways when the active's port falls below min-links |
| AGG-18 | adoption | suite: agent restart, LACP and sessions untouched |
| AGG-19 | the Linux bond as partner | the container suite and the hardware leg |
| AGG-20 | deploy/helm/osvbng-up (`osvbng-up.links`, the bindings) | tests/65-k3s-lag; `make helm-check` |

## The suites

`tests/61-port-aggregation`: two user planes in one resilience group,
each with `access0` on two links to a switch container whose two
bonds are Linux `802.3ad` bonds in one bridge with the subscribers'
side, and `core0` on two links to the core router's kernel bond. The
members are kernel interfaces, so the suite runs anywhere.

The hardware leg, `tests/62-hw-lag`: one node's two 10G physical
functions as one role, the peer node's kernel bond as the partner
(tests/lib/peer.sh patches it). It proves what containers cannot: LACP
frames through a real NIC under DPDK, a carrier pulled, a member's
device sized.

## Open while building

- Whether BNG Blaster's own LAG support holds up as the subscriber
  side on two links; if it does, the switch container goes.

## Tried before building (2026-12-15)

On a lab node, the user plane image's VPP with af_packet, lacp and
linux-cp alone, two veth links to a Linux `802.3ad` bond with fast
rate: both members reached collecting and distributing within
seconds, the kernel named the bond's custom MAC as its partner, a
ping crossed, `lcp create` made the pair on the bond, and with one
far end set down VPP had one active member four seconds later and
the ping still crossed. Changing a member's MAC to the bond's also
wrote it to the kernel interface, as an af_packet port's MAC is.

## As built (osvbng #675, 2026-12-15)

What landed: the binding syntax in the driver, the container
entrypoint, the package's bind script and `osvbng install`; the bond
made and adopted by name (`internal/dataplane/vpp/aggregate.go`);
contract v0.24; the YANG container with its classes and state;
bng_l2gw and bng_qos on a bond (osvbng-vpp #59); tests/61 in
containers against the kernel's bond, on both an access and a core
port; the docs.

Differences from the design above, each in ADR 0111's amendment: the
capability is the user plane's refusal, not a commit's; an aggregate
of vdevs is refused; a member's change is reported under a port that
stays up.

Open, with what stands in for it today:

- AGG-15 (the QoS owner on an aggregate): the change is in, its rows
  are unchanged, and nothing asserts the owner it picks.

## The hardware leg (2026-12-15)

tests/62-hw-lag closes AGG-8 and AGG-19. The box is deploy/box's
compose project with `nic-vfio.yml`, new with it: both physical
functions of the lab's X520 on vfio-pci, bound by the packages' own
script, are the two links of one port, and the UP that takes them is
unprivileged. That is also the first proof of a vfio-pci port under
Compose. The far end is the peer node's two X710 ports under the
kernel's 802.3ad bond (tests/lib/peer.sh `bond`).

Proven there and nowhere else: LACP PDUs through a NIC under DPDK in
both directions; a carrier that falls taking its member out at once;
a far port that leaves the peer's bond with its link up, which only
LACP can tell, taken out with no frame of the aggregate's leaving by
it afterwards; an agent restart across which the peer's kernel counts
no churn.

Learned: an X710 keeps its link up when set down unless its
`link-down-on-close` flag is on, so the first by-hand pull of a far
link was found by LACP and not by the carrier; the suite sets the
flag for the carrier case and uses the bond's membership for the LACP
one. Adoption's sweep warned of each member as an interface that was
not ours at every epoch; a member is now known for what it is.

Not proven: a ConnectX pair (one cable in the lab), a vendor switch
as the partner, and the i40e family as the DPDK end.

## The group on aggregated ports (2026-12-15)

tests/63-lag-switchover closes AGG-17. It is tests/03's two user
planes, core and subscribers with every port two links: the access
switch holds a kernel bond toward each user plane, bridged with the
subscribers, and the core router one toward each. The control plane's
configuration is tests/03's file unchanged, which is the point: a
group reads an aggregated port's derived link as any port's. Measured
on the lab node, an operator's switchover lost at most two packets of
a 10 pps flow in either direction. Nothing in the product changed for
it.

## The L2 gateway on aggregated ports (2026-12-15)

tests/64-l2gw-lag closes AGG-14. It is tests/53's lab with access0
and handoff0 of both user planes two links each, a switch with kernel
bonds at each side. It reads the device-input arc of every member
(bond-input, then bng-l2gw-input), brings the static map's two
subscribers and the four lines up through the aggregates, takes each
link of the active's access port and of its handoff port down in
turn, so each member carries every line by itself, and moves the
group both ways. The configuration is tests/53's file unchanged.

## Under Kubernetes (2026-12-15)

AGG-20, ADR 0111's second amendment. The user plane chart flattens
its ports into links, one per port or per member, and everything it
renders reads that list: the Multus attachments, the networks
annotation, the device plugin requests and the two bindings, where a
role's links are joined with "+". tests/65-k3s-lag is tests/21's
node with four devices given to two roles and a kernel bond at each
far end. DPDK members are rendered by `make helm-check` only.

Found while running it: tests/21 failed on main since osvbng #625,
which gave the subscribers it shares with tests/01 a full-size
double-tagged stream and widened tests/01's access link but not
tests/21's. The far end of a veth refuses a frame beyond its MTU, the
kernel leaves the refused frame at the head of the af_packet transmit
ring, and nothing leaves the port after it. A real NIC transmits the
frame; the suite's link is now sized as tests/01's.
