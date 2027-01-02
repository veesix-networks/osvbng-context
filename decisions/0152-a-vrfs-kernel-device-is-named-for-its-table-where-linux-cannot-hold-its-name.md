# ADR 0152 - A VRF's kernel device is named for its table where Linux cannot hold its name

- Status: Accepted (Brandon, 2027-01-02 in session, on osvbng #1097:
  the operator configures nothing for it, and the generated name is
  unique, never a shortening of the instance's name)
- Date: 2027-01-02
- Deciders: Brandon
- Amends: ADR 0038 (point 7: the VRF device's name)

## Context

ADR 0038 point 7 gives each Vrf entity a kernel VRF device on the
user plane, named by the VRF's id, so that the dataplane driver that
makes the device and the routing driver that names it to FRR agree
without sharing state. The id is the network instance's name, which
the schema takes up to 63 characters, and Linux holds a device's name
to 15 (IFNAMSIZ). A longer name committed and was then refused by
every user plane (osvbng #1079), and 1.3.1 refused it at the commit
instead. Operators name VRFs after customers and services, and a
name like `CUSTOMER-MPLS-MGMT-A` is ordinary.

Two ways round were considered and refused in the session. A leaf
for the operator to name the device puts configuration on everyone
with a long name, for something they do not care about. A name
shortened from the instance's (a prefix and a hash) is not unique:
two names can shorten to one, and the commit that met it would be
refused for a reason nobody could act on.

The VRF's id is identity and the device's name is not. Pools,
circuits, routing, RADIUS and every state read name the instance;
only the kernel and FRR on one user plane ever see the device. That
makes the device's name a node-local handle in the sense of rule 5,
as the table number already is.

## Decision

**A VRF's id is the instance's name whatever its length. Its kernel
device is named by the id where Linux can hold it, and otherwise for
the device's own table on that user plane.**

1. **The name.** An id of 15 bytes or fewer is the device's name, as
   before, so nothing changes for a VRF that already exists and an
   operator reading `ip vrf` or `show bgp vrf` sees the name they
   configured. A longer id gets `_vrf<table>`, the table being the
   one the driver allocated for the VRF on that user plane.
2. **Why it is unique.** No two VRFs of a user plane share a table,
   so no two share the name. An operator's name starts with a letter
   or a digit (osvbng-types, `name`), so no VRF id and no interface
   id, whose mirror is a device in the same namespace, is ever
   `_vrf` and a number. Nothing is checked at the commit because
   nothing can collide.
3. **It is the user plane's own.** The name does not cross the SCi,
   is not in the CP's state and differs between the members of a
   group. The contract is unchanged: every entity names the VRF by
   its id.
4. **The device carries the id as its alias**, set by the request
   after the one that makes it, since Linux takes no alias at a
   device's creation; a device found without one is given it when its
   VRF is next asserted. A device outlives VPP and the agent, and the alias
   is how both drivers find whose it is afterwards: the dataplane
   driver to give the VRF its table back (ADR 0038 point 7), the
   routing driver to name it to FRR. The listing of VRF devices is
   keyed by VRF id for that reason, and an alias is believed only on
   a device whose name is the one its table gives.
5. **FRR is addressed by the device's name** in the file, the shows
   and the removal of a VRF that left. A VRF of a long id whose
   device is not listed is left out as one whose device is absent:
   its name is never guessed. Everything the routing driver reports
   is by VRF id.
6. **The 15 byte refusal at the commit is removed.** An interface id
   is still held to 15 bytes, since its mirror is named by it.

## Consequences

- An operator with a long VRF name configures nothing, and meets the
  device's name only in the user plane's own tools, where `ip -d link
  show type vrf` prints the alias beside it.
- A user plane older than this refuses a Vrf entity of a long id, as
  it always did, and the commit no longer stops it. User planes are
  updated before such a name is committed; the docs say so.
- A VRF deleted and made again may get another table and so another
  device name. FRR's node of the old name leaves with the old device.
- A non-VPP user plane names its own handles as it likes: nothing in
  the contract assumes this scheme.

## Alternatives considered

- **A `kernel-name` leaf.** Built first and dropped: more to
  configure, a rename to refuse, and a contract field, for a name the
  operator has no use for.
- **A prefix of the name and a hash of it.** Readable, and not
  unique.
- **The table-derived name for every VRF.** One rule, but it renames
  the device of every VRF in service on an update and takes the
  configured name out of FRR for the many whose name fits.
- **A number allocated by the CP.** The same on every member, at the
  cost of allocation state the CP must persist and replicate, for a
  handle only one user plane reads.
