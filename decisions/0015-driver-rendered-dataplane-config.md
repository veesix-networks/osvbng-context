# ADR 0015 - Dataplane base configuration is rendered by the driver

- Status: Accepted; amended by ADR 0050 (under Kubernetes the entrypoint in the UP container supervises VPP, not the kubelet) and ADR 0052 point 1 (the DPDK device list is the node's binding in the UP chart's values, never sent over the SCi; the CP sends the roles and their settings)
- Date: 2026-08-09
- Deciders: Brandon

## Context

VPP does not start useful: startup.conf decides heap, buffers, cores,
plugin load set and the bng_punt paths, and something must create the
dataplane ports before any circuit can exist. v0 answered this by
generating VPP's configuration and owning the process, and it
worked. The first osvbng lab image answered it with a shell entrypoint:
a hand-written conf template, vppctl commands, awk-parsed interface
indices. Brandon rejected that on sight (2026-08-09): knobs were
hardcoded, every upstream plugin loaded by default, and the agent was
not driving its own dataplane.

The deeper reason the shell answer is wrong: base configuration
content DERIVES from driver knowledge and, increasingly, from
CP-owned entities. The plugin load set is exactly the set the driver
programs; the punt paths must agree with what the driver attaches to;
and when DataplanePort binding lands, the DPDK device list and worker
counts arrive over the SCi. A static file is a second source of truth
for facts the driver already owns.

## Decision

**The VPP driver renders VPP's base configuration from its own
settings, and every knob is a setting.** No hand-maintained
startup.conf exists for an osvbng UP; the template lives in driver code
(internal/dataplane/vpp/launch.go) and grows only knobs the driver
actually understands.

- **Plugins are disabled by default**, and the driver enables exactly
  what it programs: af_packet for lab host interfaces, bng_punt,
  later dpdk with the DUT settings. Deny by default is the same
  stance the rest of the system takes; an appliance loads what it
  uses.
- **Dataplane ports are created by the driver over binapi**
  (af_packet host interfaces today, DPDK devices with the
  bind-and-pour work), which also makes the driver the sole owner of
  the name-to-handle map: the ports=index:name stand-in dies here.
- **Process supervision is a mode, not part of the decision.** With
  launch mode on (bare metal, labs), one driver Run launches and
  supervises one VPP: the process lifetime IS the dataplane epoch of
  the resync design, and a crashed VPP is detected, relaunched and
  resynced by machinery that already exists. Under Kubernetes the
  kubelet supervises the VPP container instead; the agent still
  renders the conf to shared storage and attaches the same way. Same
  ownership, different babysitter.

## Consequences

- Container entrypoints shrink to environment-to-settings plumbing;
  no vppctl, no conf files, no index guessing anywhere outside the
  driver.
- The renderer is unit-testable and its output is versioned with the
  driver that depends on it, so a plugin the driver starts programming
  cannot be forgotten in the load set.
- Operators tune the dataplane through driver settings (and later
  through CP entities), never by editing a file the driver will
  overwrite.
- The k8s split (agent renders, kubelet supervises) needs a small
  amount of glue when the Helm work lands: an init or sidecar
  arrangement sharing /run/vpp and /dev/shm. Deliberately not designed
  here; ADR 0003 owns the packaging story.

## Alternatives considered

- **Hand-written startup.conf per deployment (the shell entrypoint):**
  rejected by Brandon on sight; two sources of truth and unreachable
  knobs.
- **ConfigMap/Helm-owned startup.conf:** moves the second source of
  truth into the chart and couples chart releases to driver
  internals; the chart should set driver settings instead.
- **VPP exec'd with everything default and configured purely via
  binapi:** startup.conf facts (heap, plugin set, cores) are not
  settable at runtime; a base file is unavoidable, so the only
  question is who writes it.
