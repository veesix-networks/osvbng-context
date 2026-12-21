# ADR 0127 - A user plane's ports are bound to its devices in its configuration

- Status: Accepted
- Date: 2026-12-21
- Deciders: Brandon
- Amends: ADR 0052 point 1, ADR 0111 (which devices carry a port),
  ADR 0098 point 9 (what `osvbng install` asks), and the wording of
  foundational rule 5

## Context

`osvbng install` asks which device carries each port role and writes
the answer into `/etc/osvbng/up.env` (`OSVBNG_DPDK_PORTS=access0:0000:01:00.0`),
as ADR 0052 point 1 decided: the binding of a role to hardware is the
node's, and no PCI address or interface name reaches the control
plane. That pins a box's ports at install time (osvbng #852):

- Changing or adding a port means editing a file by hand on the box
  and restarting the user plane. There is no commit, no validation and
  no history, and the control plane cannot show which device carries a
  role.
- The VM image (ADR 0126) is meant to be handed its NICs and then set
  up through osvbng's configuration alone. Asking for ports at install
  breaks that.
- `up.env` is a conffile an update keeps as it was (ADR 0126 point 6),
  so moving the binding later would mean migrating every box that 1.1.0
  installed.

A user plane cannot work out which of its devices is the access side
and which is the core: that is cabling, which only the operator knows.
So the binding has to be stated somewhere. Stating it on the box, by
hand, is what puts it outside the control plane that holds everything
else the user plane runs.

Rule 5 forbids a node-local handle (a PCI address, an interface name,
a VPP index) from crossing the SCi or being persisted, because v0 used
such handles as identities and they broke as soon as a subscriber
moved between user planes. That reason is about identity. A user
plane's own devices, configured under that user plane's own entry and
sent to it alone, identify nothing outside it: an SRG move does not
carry them anywhere, and the role name stays the only name any other
part of osvbng uses.

Under Kubernetes, a DPDK device reaches the unprivileged user plane
pod as an SR-IOV device plugin resource (ADR 0052), and the plugin
picks the function when the pod starts. There the binding has to stay
the deployment's.

## Decision

1. **A port's devices are set in the user plane's configuration.**
   `user-planes/user-plane[name]/ports/port[name]/config/device` is a
   list, in order, of the devices that carry the role: a PCI address
   (`0000:41:00.1`), run under DPDK, or a kernel interface name
   (`ens4`), run under af_packet. Several devices make the port an
   aggregate (ADR 0111), the list's order being the members' order.
   The role name stays the port's only identity.

2. **The binding goes to that user plane alone.** The control plane
   sends a user plane the devices of its own ports and nothing of any
   other's. Nothing that names a subscriber, a session or a resilience
   group reads them, and a projection to another member never carries
   them. Rule 5's wording becomes: a node-local handle never names
   anything outside the node it belongs to; a node's own hardware may
   be configured under that node's own entry and sent to it alone.

3. **Configuration binds where it names a device; otherwise the
   deployment does.** A port whose configuration lists devices takes
   them, whatever the node's environment says. A port with none takes
   its node's binding as before: the chart's values and device plugin
   resource under Kubernetes, `OSVBNG_DPDK_PORTS` and
   `OSVBNG_HOST_PORTS` under compose and in an existing `up.env`.
   Under Kubernetes the device stays unset. A box installed before this
   keeps working unchanged, and moves to configuration by setting the
   devices and removing the lines from `up.env`.

4. **The user plane checks what it is given and says what it has.**
   It refuses, by name and with the reason, a device it does not have,
   one on a driver it cannot run under DPDK, and one another role
   already holds. It reports the devices it could use in its state
   (`user-planes/user-plane[name]/state/devices`): each one's PCI
   address, kernel name, driver, MAC address, link and NUMA node, so
   the operator can tell which cable is which without logging in to
   the box.

5. **A change of devices is a dataplane restart.** DPDK devices are
   given to VPP at its start, and a kernel interface's af_packet port
   is created with it. The change is committed, held, and shown as
   `pending-dataplane-restart` until the operator restarts the user
   plane (ADR 0022 point 3). Binding an Intel device to vfio-pci, which
   the unit does today from `up.env`, is done by the user plane before
   it launches VPP, for the devices the configuration names.

6. **`osvbng install` stops asking for ports.** It asks the role, the
   node's identity and the CPUs and hugepages, and leaves the ports to
   the first configuration commit.

## Consequences

- The ports a box runs are in its configuration: committed,
  validated, versioned and rolled back like everything else, and
  visible from the control plane.
- An operator can hand a VM its NICs, read the devices the user plane
  reports, and bind roles to them through osvbng alone.
- The SCi carries a list of device names for a user plane's own ports,
  a contract addition with its capability.
- Two places can bind a port for as long as `up.env` and the compose
  variables exist; configuration wins when both do, which the user
  plane reports as a host finding.
- Kubernetes keeps its binding in the chart, as the device plugin
  requires.

## Alternatives considered

- **Keep the binding on the node, written by `osvbng` there instead of
  by the installer:** the binding stays outside the configuration,
  with no commit, no history and nothing the control plane can show.
- **Let the user plane guess the roles** (by link, by MAC, by which
  side DHCP arrives on): cabling is the operator's knowledge, and a
  guess that binds the wrong side is an outage.
- **Move the binding later:** every box installed by 1.1.0 would need
  its `up.env` migrated.
