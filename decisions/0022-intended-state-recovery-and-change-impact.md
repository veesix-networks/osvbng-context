# ADR 0022 - Intended-state recovery: UP-local desired-state mirror, dataplane adoption, and change impact classes

- Status: Accepted (2026-10-16, Brandon); amended by ADR 0050 (under Kubernetes the entrypoint in the UP container supervises VPP, not the kubelet)
- Date: 2026-10-16
- Deciders: Brandon

## Context

Brandon's requirement, 2026-10-16: the operational and management
parts are settled before the protocol implementations, specifically
how a redeployed configuration reconciles the way Cilium's BGP agent
does, how the system recovers to its intended state when the control
daemon or VPP crashes, and the guarantee that the dataplane never
drops for a reason the operator did not accept. v0 solved part of
this with a SQLite operational database that restored sessions after
a daemon or VPP restart; that idea was right and it is carried, in
the place CUPS puts it.

What osvbng does today, verified in code and in the layer-3 lab
(design/intended-state-and-recovery.md has the file references):

- **CP restart is already hitless.** The journal replays desired
  state (ADR 0011), the UP keeps forwarding because the agent is not
  in the packet path, re-association is a full sync, and the driver
  treats a re-asserted unchanged entity as a no-op.
- **UP agent restart drops the dataplane.** In launch mode the
  driver's Run owns the VPP process and kills it on exit, and on
  every attach the driver empties its handle registry and recreates
  the host ports. There is no adoption of a live VPP. An agent
  restart is therefore a VPP restart and a full reprogram.
- **VPP crash recovery depends on the CP.** The driver detects the
  dead dataplane, ends the epoch, the agent forgets everything it
  applied, and the next full sync from the CP rebuilds VPP. The UP
  has no local copy of its desired state, so a VPP crash while the
  CP is unreachable leaves subscribers down until the CP returns,
  which breaks the ADR 0003 survivability requirement.
- **Configuration changes have no impact classification.** ADR 0019
  decides how a commit becomes running state, but nothing says which
  changes VPP can apply in place, which drop the entities they touch
  (a VRF rebind of an addressed interface, a transport change on a
  circuit), and which need a VPP restart (workers, DPDK devices,
  buffers, the plugin set). Applied blindly, a commit could restart
  the dataplane.

## Decision

**The UP owns its own intended state. It keeps a durable mirror of
the desired state the CP has given it, adopts a live dataplane instead
of recreating it, and the configuration datastore classifies every
change by impact and never applies a disruptive one without an
explicit acknowledgement.**

1. **UP-local desired-state mirror.** The agent persists every
   entity the CP asserts, with its generation and the association
   epoch, in a local embedded store before it acknowledges the
   apply, and removes it on deletion. On a dataplane epoch (VPP
   restarted) the agent reprograms VPP from the mirror first, then
   reconciles with the CP when it is reachable. The CP's journal
   remains the record; the mirror is the UP's cache of it, which is
   v0's opdb placed on the UP. Rule 5 holds: the mirror stores
   contract entities with portable ids, never a handle.
2. **The dataplane epoch is VPP's lifetime, not the agent's.** VPP is
   supervised independently of the agent (systemd or the kubelet in
   production; in labs the driver launches it detached and leaves it
   running when the agent exits). On attach the driver reads what the
   dataplane has (interfaces by name, sub-interfaces by parent and
   tags, loopbacks, the punt attachment) and rebuilds its
   name-to-handle map from that, then reconciles the mirror against
   the observed state entity by entity, the ADR 0019 pattern applied
   on the UP. A new epoch is declared only when the dataplane is
   genuinely new (punt region identity changed, no prior state).
   Agent restart becomes invisible to subscribers.
3. **Change impact classes.** Every reconciler classifies each diff it
   is asked to realize as hitless (applied in place), entity-
   disruptive (the named entities drop and re-establish) or
   dataplane-restart (a startup knob that needs a new VPP process).
   The datastore's Diff shows the class per change. A commit that
   carries a disruptive class is refused unless the principal
   acknowledges the impact explicitly in the commit, and a
   dataplane-restart change is staged, not applied: it takes effect
   through an operator action, ideally an SRG switchover that moves
   the group to the other member first (ADR 0021), so even a VPP
   restart is hitless at the service level. Nothing restarts the
   dataplane silently.
4. **Convergence is observable, on the UP too.** The UP's
   StatusReport carries its applied generation, its dataplane epoch
   and the mirror's generation; the CP's operational state shows
   per-UP drift, and the ADR 0010 digest audit is implemented so a
   drifted UP is found without an operator noticing symptoms first.
5. **The recovery matrix is a lab suite and an exit criterion** of
   phase 1 step 1: CP killed, agent killed, VPP killed, CP and VPP
   killed together, a hitless config redeploy, and a disruptive
   redeploy refused without acknowledgement, each asserted by
   bngblaster's verified session traffic never dropping (except where
   the disruption was acknowledged).

## Consequences

- The UP gains an embedded store (pebble, already a dependency) and a
  mirror keyed by entity id with generation and epoch. Small, and it
  is what makes survivability true rather than claimed.
- The driver gains adoption: a read of live dataplane state on attach
  and a reconcile against it. This replaces the reset-and-recreate
  path and is also what the k8s split (ADR 0015) needs, since the
  kubelet will restart the agent container independently of VPP.
- Launch mode changes from child process to detached supervision in
  the lab image; production supervision is the packaging story.
- Every reconciler declares an impact per diff. Entity-disruptive and
  dataplane-restart classes are enumerated per entity in the design
  doc as they are discovered, starting with the ones VPP imposes
  (addressed interface rebinding, sub-interface tag change,
  startup.conf knobs).
- The seed state file the CP takes at start (`-state`) is a stopgap
  that the config component replaces; until then it is applied as a
  new generation on every start, which is correct and idempotent.
- The journal still answers CP failover; this ADR changes nothing in
  ADR 0011 or ADR 0016.

## Alternatives considered

- **CP-only recovery (today):** rejected; a VPP crash during a CP
  outage must not take subscribers down, per ADR 0003.
- **Agent-owned VPP lifetime (today):** rejected; it makes every agent
  upgrade or crash a dataplane restart.
- **Apply every change unconditionally and let reconcile sort it out
  (v0's commit):** rejected; some changes cannot be reconciled in
  place and the operator must choose when to pay for them.
- **Mirror in Redis or on the CP:** rejected; the point of the mirror
  is to be reachable when nothing else is.
