# ADR 0111 - A port is carried by the devices its node binds to it, and aggregated by the user plane

- Status: Accepted; which devices carry a port may be set in the user
  plane's configuration since ADR 0127
- Date: 2026-12-15
- Deciders: Brandon

## Context

A port of a user plane is a role name the node binds to one device
(ADR 0052). An operator whose link to the access or the core switch
is a link aggregation group cannot connect it, and one link is a
single point of failure for every subscriber on the port (osvbng
#675). v0 had bonded ports: a VPP bond and its lacp plugin, the
members named by VPP interface name in the central configuration,
five modes, no minimum number of links and no suite.

research/port-aggregation.md reads VPP's bonding and lacp plugin at
the pinned tag. What decides the shape: a bond is an interface of its
own whose index every frame carries after `bond-input`, so everything
that names a port can name a bond unchanged; VPP fixes a bond's mode
and hash at its creation and a member's LACP flags at its add; VPP
has no minimum links; and two of our plugins read things of a port a
bond does not have.

Brandon decided four points on 2026-12-15 through the question tool:
the types offered, minimum links in the first build, the L2 gateway on
an aggregated port in the first build, and bonds of kernel interfaces
as well as DPDK devices.

## Decision

**A role the node binds to more than one device is one port, a link
aggregate the user plane makes of them. The members are the node's;
what the operator chooses is on the port in the configuration.**

1. **The binding names the members.** `access0:<device>+<device>` in
   the DPDK binding and `<interface>+<interface>:access0` in the
   kernel interface binding. A role with one device is the port it is
   today, with no bond. Nothing of a member (an address, a name, a
   count) crosses the SCi or is stored by the CP (rule 5, ADR 0052
   points 1 and 2); a member is named outside the user plane by its
   position in the binding.

2. **The configuration holds an `aggregation` container on the port**
   with five leaves: `lag-type` (`LACP` or `STATIC`, default `LACP`),
   `lacp-interval` (`FAST` or `SLOW`, default `FAST`), `lacp-mode`
   (`ACTIVE` or `PASSIVE`, default `ACTIVE`), `hash` (`L2`, `L23`,
   `L34`, default `L34`) and `min-links` (default 1). The names and
   values are OpenConfig's where it has them. Nothing is ignored
   silently: a user plane refuses an aggregation container on a port
   it holds as one device, and the CP refuses one on a user plane
   that cannot aggregate (capability `port_aggregation`).

3. **Two types.** `LACP` is VPP's LACP mode. `STATIC` is VPP's XOR
   mode: the hash over the members whose link is up, no negotiation.
   Active-backup waits for someone who needs it. Round robin and
   broadcast are not offered: they reorder or duplicate subscriber
   traffic.

4. **What VPP fixes at creation is a launch setting.** The type, the
   hash, the LACP interval and mode are held by the user plane for
   its next dataplane start and reported as a pending restart until a
   dataplane started with them runs, as ADR 0048's settings are. A
   bond is never deleted and re-created under its circuits (rule 12).
   A dataplane's first life, with nothing held, starts with the
   defaults. `min-links` is the driver's own and applies live.

5. **The port's link is the aggregate's.** The link the user plane
   reports and a resilience group tracks (ADR 0038 point 9) is up
   while at least `min-links` members are in the aggregate: a member
   whose link is up and, with LACP, that collects and distributes
   with the partner. The bond itself forwards on whatever members it
   has, so a port with no group loses nothing by a higher minimum but
   the report.

6. **The bond's identity is stable.** The driver names the bond by
   the role and the members `<role>-m<n>` by their position, and gives
   the bond the MAC of the first device in the binding, in every
   dataplane life. With LACP that MAC is the actor's system id.
   System and port priority are the lacp plugin's defaults; no leaf
   exists for what VPP's API cannot set.

7. **Members are physical ports.** LACP is between ports; a virtual
   function does not own its port's link. It is documented, not
   refused: the driver cannot tell a function that would work from
   one that would not.

8. **`STATIC` needs a member link VPP can see.** A kernel interface
   under af_packet is always up to VPP, which would leave a static
   aggregate hashing onto a dead link. A `STATIC` aggregate of kernel
   interfaces is refused; `LACP` there is what the lab uses. A kernel
   bond named as a one-device role still works as it always has, the
   kernel running LACP.

9. **The two plugins.** bng_l2gw's input feature on an aggregated
   port is enabled on each member, behind `bond-input`, by the plugin
   resolving the bond to its members in the one call it has today.
   bng_qos's owner rule reads the members' receive queues for a bond.
   Both in osvbng-vpp.

10. **Proof.** A container suite with LACP against the Linux kernel's
    bond: negotiation, subscribers over both members, a member lost
    and back, minimum links against a resilience group, the L2
    gateway. A hardware leg on the lab's two 10G links with the peer
    node's kernel bond. The cost of the bond's nodes measured on the
    terminated paths.

## Consequences

- Almost nothing above the driver changes: a circuit, an uplink, a
  group, QoS and the punt path name the port as before.
- The contract gains the aggregation message on DataplanePort, member
  states on PortStatus and one capability.
- Changing the type or the hash of a live aggregate costs a dataplane
  restart. That is VPP's limit; hiding it behind a delete and
  re-create would drop every session on the port instead.
- A first start with a non-default type needs one restart after the
  configuration arrives, as non-default worker counts do today.
- LACP priorities cannot be set. An operator who needs them needs a
  VPP patch; nobody has asked.
- Not proven by this work: a ConnectX pair (the card stays on its
  kernel driver and the lab has one cabled port), a vendor switch as
  the partner.

## Alternatives considered

- **Members in the configuration, as v0:** PCI addresses or interface
  names in the CP's model, node-local identity that breaks on the
  first resilience group across two boxes (rule 5).
- **The type and the hash in the node's binding:** keeps the launch
  class out of it, but hides from the configuration what both ends of
  the link must agree, and a second place to look when a LAG does not
  come up.
- **Re-create the bond on a change:** the bond's index is the port's;
  every sub-interface, session and filter on it would go with it.
- **Bond in the kernel only:** works for af_packet today, impossible
  for a DPDK device, which the kernel does not hold.
- **All five VPP modes:** two of them misorder or duplicate traffic,
  and each is a mode to prove.

## Amendment, 2026-12-15: what the build found

- **Point 2, the capability.** The control plane's verifiers read
  configuration, not a user plane's Hello, so there is no commit to
  refuse. The user plane advertises `port_aggregation` and refuses,
  by name, an aggregation on a role it holds as one device; the
  refusal reaches the operator as the entity's status, as a port with
  no device does (ADR 0052 point 2).
- **Point 2, an aggregate with nothing set.** The container has no
  presence of its own. A port with no leaf set is rendered with no
  aggregation, and a user plane whose node binds several devices to
  it aggregates them with the defaults.
- **Point 1, vdevs.** An aggregate of the lab's net_af_packet vdevs is
  refused: a vdev is found in VPP by its kernel interface's MAC, and
  the members of a bond all carry the bond's. The lab aggregates
  kernel interfaces through the host port binding.
- **Point 5, the report.** A member that leaves or joins under a port
  whose link does not change is still reported at once: the state
  names each member. The first suite run read a lost member as in
  the aggregate until something else was reported.
- **The Helm charts** bind one device to a role and are unchanged; an
  aggregate is for a host installed from the packages or under
  Compose until someone needs it under Kubernetes.

## Amendment, 2026-12-15: a port's members in the user plane chart

The last clause above left the Helm charts at one device to a role
until someone needed an aggregate under Kubernetes. Brandon asked for
it the same day, so a Kubernetes install is no longer the one shape
that cannot connect a LAG.

- **The values.** A port lists `members` in place of its own `device`
  and `resource`: two or more, in the order the driver aggregates
  them, each bound as a port is (a kernel device, a device plugin
  resource, or both for an mlx5 port) and all of one kind. The chart
  refuses a port with members and keys of its own, members of two
  kinds, and one member.
- **One resource per DPDK member.** A member's resource gives the pod
  exactly one device, as a port's does (ADR 0052 point 2). Asking one
  resource for two devices was the alternative: the kubelet names
  them in one variable in no stated order, and the binding's order is
  the members' positions in the state, so it was not taken.
- **A kernel member is `<role>-<n>` in the pod**, its own Multus
  attachment, which bounds a role with kernel members at 13
  characters; the chart refuses a longer one.
- **Nothing else changes.** The chart renders the same two settings,
  each role's members joined with "+", which the driver has read
  since point 1; the pod's capabilities and its unprivileged
  container are as they were.

tests/65-k3s-lag installs the charts on k3s with kernel members and
`make helm-check` asserts the DPDK render and the refusals. DPDK
members under Kubernetes are rendered and not run: the lab's k3s
suite has no vfio devices to give two resources.
