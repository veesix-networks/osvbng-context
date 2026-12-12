# ADR 0107 - The test lab is generic nodes deployed by Ansible, and the dev box runs no CI

- Status: Accepted
- Date: 2026-12-12
- Deciders: Brandon

## Context

M2's acceptance (design/m2-acceptance.md) needs two installed boxes
whose ports are real NICs under DPDK, as production runs them, and a
box failure that is a real one. The lab cannot give that today:

- The two hardware hosts (design/test-hosts.md) are unlike each other
  and were set up by hand: the mlx5 host is a guest on a Proxmox node,
  the X520 host bare-metal Ubuntu 24.04, both from
  `tests/hw/host-setup.sh` and `runner-setup.sh` run over ssh. Each
  host's NIC is cabled port to port to itself, so nothing connects
  them, and each carries one NIC family, so its runner is labelled by
  host (`hw-x520`, `hw-mlx5`) and `hw.yml` keys its suite lists that way.
- The dev box carries the PR gate of all three repositories, the
  release cycle's 56 containerlab suites, `release.yml`'s build and
  every session's development at once. Under the cycle's load a state
  read took 20 to 57 s and failed cases that pass elsewhere, a unit
  test's waits ran out in a PR gate, and its disk keeps filling.
- Adding a host has meant repeating the hand setup, and #297's aim, a
  framework others can bring their own hardware to, has nothing to
  start from.

## Decision

**Every lab machine is a generic node: Debian 13 installed by hand,
then everything else by Ansible from a new public repository,
veesix-networks/osvbng-dut.** The person does only what software
cannot: install Debian 13 from USB, give it an address, a sudo user
and an SSH key, turn on VT-d and SR-IOV in the firmware, and cable it
to the cabling plan. The playbooks do the rest, idempotently: the
IOMMU and hugepages kernel arguments, vfio, NIC firmware settings
(SR-IOV on a ConnectX), virtual functions per port, Docker,
containerlab, libvirt with KVM, `gh`, the host claim, and the GitHub
runner. A node's inventory entry says what it carries (its NICs and
their ports, the cabling) and what it is for; adding a node is an
install, an inventory entry and one playbook run.

**osvbng-dut is public; the lab's own inventory is private.** Roles,
playbooks and an example inventory are published, so a contributor
can deploy the same lab on their hardware. Our inventory (addresses,
PCI addresses, cabling, the runner registration and deploy keys,
which are read from the operator's environment and never committed)
lives in the maintainers' osvbng-internal.

**Runners are labelled by what a node carries, not by its name**
(`nic-x520`, `nic-cx5`, `nic-x710`, `numa2`), so a suite asks for a
NIC and any node with it may run it. `hw.yml`'s suite lists and
`scripts/release-gate.sh`'s legs follow the labels.

**The dev box is a development machine only.** The PR gate of every
repository, the release cycle and `release.yml` run on the lab
nodes; no runner stays on the dev box.

**A DUT box is the release's qcow2 image under KVM** on a node, its
NIC ports passed through to DPDK (a physical function or a virtual
function), which is the production route for a KVM deployment. The
acceptance pair is one such guest per node. The rig's own machinery
(bngblaster, the core router, RADIUS, Kea, the IPFIX collector, the
CP pair's witness) runs on node A only, so node B can be powered off
whole as a real box failure; box A's failure is its guest destroyed.
The pair's HA runs over the core at layer 3, as
it is designed (the CP pair's lease and witness, ADR 0090; SCi and
CPRi): nothing needs layer 2 between the boxes. A subscriber's line
reaches both boxes through the access network, as an OLT dual-homed
to two BNGs does; in the rig the traffic generator's node is that
access network, one port cabled to each box.

The first two nodes are the two existing hosts, rebuilt: node A, the
X520 host, gains a ConnectX-5; node B, the mlx5 host's machine, an
X710; both reinstalled with Debian 13 in place of Ubuntu and Proxmox.
Each card's ports cable to the like card in the other node, never to
itself, so every link crosses the two machines:

```
        node A (X520 + ConnectX-5)            node B (ConnectX-5 + X710)
  +--------------------------------+    +--------------------------------+
  | CX5  port 0  100G  ------------+-L1-+------------  CX5  port 0  100G |  access
  | CX5  port 1  100G  ------------+-L2-+------------  CX5  port 1  100G |  spare
  | X520 port 0   10G  ------------+-L3-+------------  X710 port 0   10G |  core
  | X520 port 1   10G  ------------+-L4-+------------  X710 port 1   10G |  spare
  | onboard           -- mgmt switch    mgmt switch --          onboard |  management
  +--------------------------------+    +--------------------------------+
```

- L1 is the access network. On node A, a virtual function of CX5
  port 0 is bngblaster's and another is box A's access port; the
  card's own switch joins them, and the wire takes the same segment to
  box B, whose access port is a virtual function of node B's CX5 port
  0. This is the OLT dual-homed to two BNGs.
- L3 is the core. The core router's port is a virtual function of
  node A's X520 port 0, beside box A's uplink; box B's uplink is a
  virtual function of node B's X710 port 0.
- L2 and L4 are spare: a second access circuit, a LAG, and the single
  NIC hardware suites, which now cross a real wire between two
  machines instead of looping a card to itself.
- Management, the CP pair's traffic to its witness included, is the
  onboard port on the management network.

## Consequences

- Both hardware runners and the dev box's runners are removed and
  registered again on the nodes. Until the nodes are up, the release
  gate cannot go green: `release-gate.sh` waits for legs that no
  longer exist. The rebuild is done before the next release.
- `tests/hw/host-setup.sh` and `runner-setup.sh` are replaced by the
  playbooks and deleted when the nodes are up.
- design/test-hosts.md and the maintainers' test-hosts.md are
  rewritten for the nodes; the qualified hardware list (ADR 0068)
  gains the X710 (i40e and iavf) and the ConnectX-5 on a host install.
- The PR gate moves off the box sessions develop on, so it no longer
  competes with them, but it now shares nodes with lab runs; the host
  claim keeps labs apart and the PR gate takes no claim.
- A second NIC per node is what lets one node run a DUT box and be
  the traffic generator or core for the other; the cabling plan is
  part of the inventory.
- The hardware suites that assume a card looped to itself (tests/22,
  23, 44) are adapted to a wire between the two nodes.
- Intel cards check the optic's coding: the X710 and X520 take
  Intel-coded optics or DACs (the X520 can be told to accept others
  with ixgbe's `allow_unsupported_sfp`; the X710 cannot be relied on to).

## Alternatives considered

- **Keep Proxmox and the hand setup:** every host stays a one-off,
  and Proxmox is not what an operator installs; rejected.
- **Hosts as Kubernetes nodes:** the charts are one packaging (ADR
  0086), but the acceptance proves the KVM image route; a node may
  still run k3s for the chart suites.
- **One private repository with the inventory inside:** simpler, but
  #297's contributors could not use it.
- **A switch shared by both boxes' access ports:** not needed; the
  HA is layer 3 and the access network is the traffic generator's
  node, as an OLT would be.

## Amendment (2026-12-12): the lab's inventory is public

The Decision kept our inventory private. Nothing in it needs to be:
NIC models, PCI addresses, cabling and roles are facts about
hardware, and a real lab's inventory is a better example for a
contributor than a made-up one. What was private is the management
addresses and logins (ADR 0095) and the secrets, and neither has to
be in an inventory at all.

**The lab's whole inventory is in osvbng-dut, and a node is named by
an SSH alias** (`node-a`, `node-b`). The operator's own
`~/.ssh/config` maps each alias to its address and user, so the
repository holds no address and no login. Secrets (the runner
registration token, deploy keys) are read from the operator's
environment when a playbook runs and are never committed. osvbng-internal
keeps only the management addresses, as test-hosts.md does now.

## Amendment (2026-12-12): the acceptance boxes' management network is L4

The Decision put management, the CP pair's traffic to its witness
included, on each node's onboard port. That port is the lab's own
LAN: a guest on it needs an address of the lab's, and a box on node B
could reach the witness on node A only through routes and firewall
rules changed on both nodes for every run (tests/60-acceptance's
layout, osvbng #621).

**While tests/60-acceptance stands, L4 is the boxes' management
network** (Brandon, through the question tool): on each node the 10G
port 1's physical function is in a bridge with the box's virtio
management NIC, and on node A the witness and RADIUS join it. It
carries the CPs' votes and journal shipping, each UP's SCi and CPRi to
the other box's CP, and RADIUS: a network only the pair and its
servers are on, which deploy/box asks of a pair. It is a real wire
between the two machines, so node B powered off takes its box off it
as a real failure would. The nodes' onboard ports stay the lab's
management, and the suite's own SSH to each guest goes over the
node's loopback.

L4 stays the hardware suites' return path whenever the rig is down;
the rig holds both nodes while it stands, so the two never meet.
Measured 2026-12-12: a bridge on each node with its 10G port 1 passes
ARP at once and IP once DOCKER-USER accepts the bridge's own traffic
(Docker's FORWARD policy is drop and br_netfilter is on), 200 pings
of 1400 bytes without loss.
