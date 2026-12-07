# UP node lifecycle: cattle nodes, logical UPs, ZTP

Living doc. Fixed with Brandon 2026-08-08 across the osvbng kickoff
discussions. Governs how user plane nodes are provisioned, enrolled,
configured and replaced. Builds on ADR 0086 (deployment shapes) and the
desired-state contract direction in
`../research/v1-lessons-and-tr459-direction.md`. The node flow below
names k3s because it was written for the Kubernetes packaging; the
cattle principle holds in every shape.

## Principle: nodes are cattle, personality lives in the CP

A UP node holds zero authoritative state; everything it runs is a
projection of CP desired state. Nodes are never backed up. If backing up a
UP node would ever be useful, state has leaked to the wrong side of the
SCi and that is a bug. The stateful pet is the CP and its session store
only.

### Node vs logical UP

Per-node uniqueness (uplink IPs, core-facing interfaces, BGP sessions,
SRG memberships, description, site) is NOT node configuration. It belongs
to a **logical UP**, a named inventory object in the CP (for example
`up-manchester-1`). A physical node is bound to a logical UP at
enrollment; the personality is poured in through the normal desired-state
pipe. Replacing hardware means binding the new node to the same logical
UP: uplinks, peerings and sessions reapply, the config outlives the box,
exactly the chassis-vs-config split router operators already trust.

The moment a UP needs per-node manual configuration outside the CP,
cattle degrades back into pets. The enrollment flow is always "node
joins, CP assigns", never "engineer hand-configures node".

### GitOps layering

- Infra layer (customer's choice of IaC/GitOps): node images, k3s
  bootstrap, agent version. Identical per node.
- Service layer: network personality and subscriber policy live in the
  CP, which is itself the reconciliation engine. Never per-node Git
  overlays or a second reconciler per node; that is two writers fighting
  over one dataplane.
- The CP's own config surface is declarative, exportable text (the v0
  config-tree instinct), so an operator CAN keep the whole estate in git
  and apply it to the CP API via CI. Runtime state (sessions, leases)
  never touches git.

## Day-zero flow (ZTP)

1. **Image, not install.** Nodes boot a prebuilt, versioned image
   (pragmatically for v2.0 a bootstrap script over stock Ubuntu,
   graduating to an image; Talos remains an idea if we ship an
   appliance). Contains OS with tuned kernel params, k3s, VPP, UP agent,
   pinned container images. Identical for every node, versioned like
   firmware.
2. **Seed** via cloud-init/USB, three or four values, the only config
   that ever exists outside the CP: management addressing (default DHCP
   on the management NIC), CP endpoint, one-time enrollment token,
   optional site/serial hint for auto-binding. Nothing about uplinks,
   VLANs or services.
3. **Boot and self-inventory.** k3s and the agent come up; the agent
   discovers NICs (PCI address, driver, link), cores, hugepage capacity.
4. **Enroll.** Agent dials the CP over management, presents the token,
   receives node identity credentials, reports capabilities and hardware
   inventory. Tokens are one-time; a leaked seed file does not hand over
   the estate. TPM-backed identity is a later hardening step.
5. **Bind and pour.** Operator or auto-match rule binds the node to a
   logical UP. The CP pushes dataplane NIC assignment, uplinks, FRR/BGP
   config, SRG membership, then attachment circuits and sessions.
   Amended by ADR 0052 point 1: the CP pushes the port roles the UP
   serves and their settings (`DataplanePort { name, mtu }`); which
   device serves a role is the node's binding in the UP chart's values
   (the infra layer), never a CP fact and never a PCI address on the
   wire.

### Dataplane base config: sourced from the CP, rendered by the driver

Fixed with Brandon 2026-08-09, extending ADR 0015: the facts behind
VPP's base configuration (which NICs, roles, workers, memory sizing)
are logical-UP personality and arrive over the SCi like everything
else; the seed NEVER carries a dataplane fact, or spares stop being
spares. The driver renders startup.conf from those facts and owns the
process (or hands the rendered conf to the kubelet's supervision under
k8s). Driver settings exist as the lab's bootstrap channel and as the
stand-in until bind-and-pour lands; they are not the end state.

Survivability corollary: the agent caches last-poured personality
node-locally so a reboot with the CP unreachable still brings the
dataplane up. That cache is a disposable projection of desired state,
never authoritative, so "nodes are never backed up" stands.

### Spares (N+2)

Spares sit imaged, enrolled and hardware-verified in the CP pool,
unbound. Replacing a failed UP is a binding change: minutes, no console.

## NIC roles: management is sacred

**The onboard ethernet is the node's lifeline and VPP never touches it.**

- Management NIC(s) stay kernel-native forever: k3s, UP agent, SCi/CPRi,
  SSH, telemetry. The management port is not ELIGIBLE for a dataplane
  role by policy; no configuration mistake can bind it away.
- Only NICs the CP assigns a dataplane role are bound to vfio/DPDK and
  handed to VPP, and only AFTER assignment. The image never pre-binds
  NICs (pre-binding is the classic way to eat the management interface
  and brick the ZTP loop). Everything starts kernel-side.
  ADR 0052 point 3 refines how: the node unit binds only the functions
  its configuration names (driver_override, never by class), the SR-IOV
  device plugin advertises only those, and a bound port stays admin
  down until the CP names its role.
- Failure domain payoff: VPP crashing, wedging or restarting mid-upgrade
  never costs reachability. The agent keeps its CP association on the
  kernel path and reports the crash instead of vanishing with it. v0's
  plugin ABI crashes proved the value. Enrollment must work on a box
  whose dataplane is completely unconfigured.

### Three traffic paths, do not conflate

1. Management plane: onboard NIC, kernel-native (SCi, CPRi, k3s, SSH).
   Survives a dead dataplane.
2. Datapath control protocols: BGP etc to the core rides the DPDK
   uplinks, reaching FRR in the kernel via lcp/tap mirror interfaces
   (v0 vrfmgr pattern). Dies with the dataplane, correctly.
3. Subscriber control traffic: punted over CPRi to the CP.

CPRi sizing: punt storms (PPPoE reconnect waves) traverse the management
link when the CP is remote. UP-side punt policing is a day-one
requirement; an entry node's 1G LOM is a documented sizing consideration.

### The agent is never in the steady-state packet path

The Go agent touches packets in exactly one case: proxying
CPRi-selected control frames (DHCP, PPPoE, L2TP), which are bounded,
policed, session-establishment traffic the CP needs to see. Everything
answered at steady state (gateway ARP, IPv6 NS/NA, RS/RA, gateway
ICMP(v6) echo, offloaded PPP LCP echoes) is generated by the VPP plugins
natively from programmed session and SRG state, never punted to the
agent, not even node-locally. Fixed with Brandon 2026-08-08. Three
reasons, in order of weight:

1. Agent restarts stay hitless: if the agent answered ARP/ND, an agent
   upgrade would silently break neighbor refresh and kill sessions
   minutes later. Dataplane-native responders keep answering through
   any agent lifecycle event.
2. Scale and DoS: steady-state responder load (50k subscribers' ARP
   refresh, or one RG flooding) is line-rate trivial in-plugin and a
   soft-path CPU attack via a punt socket.
3. Role clarity: the agent is reconciliation and control. The rule of
   thumb for any new protocol: the agent sees a packet only when the CP
   needs to see it.

## Known residue

Boot-time tuning (hugepage counts, isolated core lists) lives in the
kernel cmdline where the CP cannot hot-apply it. Entry answer: sizing
profiles baked into image variants. CP-orchestrated re-tune-and-reboot is
a later phase.
