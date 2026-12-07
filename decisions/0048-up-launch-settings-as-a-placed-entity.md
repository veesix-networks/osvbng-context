# ADR 0048 - The UP's launch settings are a placed entity, and the UP reports a pending restart

- Status: Accepted
- Date: 2026-11-02
- Deciders: Brandon

## Context

ADR 0022 point 3 defines the dataplane-restart class: a change only a
new dataplane process can take, accepted into running, staged,
reported as pending and realized by the operator's restart. The
datastore stages such changes (CFG-45) and `osvbng-user-planes` has a
`pending-dataplane-restart` leaf (UPS-17), but nothing is classified
dataplane-restart. The UP's launch settings (heap, buffers, workers)
are keys of the agent's `-dataplane-config`, set from container
environment, invisible to the CP and changeable only by redeploying
the UP. The staged case of the recovery matrix cannot run.

The leaf today is computed by a time rule: a staged change is pending
while it was committed after the CP first saw the UP's current
dataplane epoch. That rule is wrong in both directions. It reads false
when the dataplane life began before the UP held the settings: a UP
configured in the CP's initial file whose VPP starts first, which is
every first deploy, or a VPP restarted with older settings while the
CP was away. It reads true forever on a UP that refuses the settings.

research/up-launch-settings.md (ULS-1 to ULS-10) reads the pinned
VPP's parsers for the keys, measures what a restart costs the
sessions (about 5 s without forwarding on the lab, sessions survive,
an aggressive PPPoE client may not), and audits v0, which rendered its
dataplane file once at boot from three sources (YAML, environment, an
auto layout) with no runtime path and no indication of drift.

## Decision

**The worker count, the packet buffers per NUMA node and the heap
size are leaves of `user-plane/dataplane/config`, classified
dataplane-restart, carried to the UP as a `DataplaneLaunch` entity
placed on that UP, and rendered into startup.conf only when the driver
launches VPP. The UP, not the CP's clock, says whether a restart is
pending.**

1. **The leaves** (ULS-1, ULS-6, ULS-7): `workers` (uint16, 0 means
   the main thread forwards), `packet-buffers` (uint32, per NUMA
   node), `heap-size` (uint32, units megabytes). An unset leaf takes
   the driver's documented default (0, 16384, 512). The plugin set is
   not a leaf: the driver loads the plugins of the mechanisms it
   programs, and a plugin name is VPP vocabulary. DPDK devices wait
   for the node-lifecycle work (todo item 6, ULS-10). Core placement
   (main-core, core lists) stays node-local: a core number names one
   box's hardware (rule 5) and TR-459 4.2.3.1 keeps hardware resources
   off the CP.
2. **Classification** (ULS-2): every change under
   `user-plane[name]/dataplane/config` is dataplane-restart, naming
   the UP. The commit is accepted and staged (CFG-45); the reconciler
   still renders the entity, because the UP must hold the settings to
   launch with them. Nothing restarts the dataplane.
3. **Transport** (ULS-4): a new SCi entity `DataplaneLaunch`, id the
   logical UP name, placed on that UP (ADR 0029), mirrored like every
   entity (ADR 0022 point 1), so a VPP relaunched with the CP away
   launches with it. Adding the type is a minor contract version. An
   empty container is no entity, and its deletion returns the UP to
   the defaults.
4. **The driver** (ULS-5): applying the entity records the settings
   and touches no running VPP. The next launch renders `cpu { workers
   N }`, `buffers { buffers-per-numa N }` and `memory {
   main-heap-size NM }` from them, and writes what it rendered beside
   startup.conf (the run directory, the same lifetime as the VPP). On
   adopting a VPP it did not launch in this life it reads that record
   back; no record while settings are held reads as pending, since
   nothing proves otherwise.
5. **The flags go** (decision 3 of the grill): `heap`, `buffers` and
   `workers` leave `-dataplane-config`; the CP is the one source.
   `main-core` stays a flag, node-local by point 1.
6. **Refusal** (ULS-8, ULS-9): the driver refuses the entity when
   it does not launch its dataplane (`launch=false`: something else
   owns startup.conf) and when the worker count exceeds the CPUs of
   its affinity less the main core, which VPP would refuse to start
   with; the refusal is an EntityStatus by name and the settings it
   held stay. The mock refuses the entity by name. Heap and buffers
   are bounded by their YANG ranges only; a launch that still fails is
   retried and logged as any launch is, with no fallback to other
   settings (rule 8a).
7. **The acknowledgement** (ULS-3, supersedes the time rule of
   design/operational-state.md): the StatusReport gains
   `dataplane_restart_pending`, true while the settings the UP holds
   differ from those its running dataplane launched with. The leaf
   reads that bit. The CP's record of when it first saw each
   dataplane epoch (`up_dataplane_epochs` journal metadata) and the
   state assembly's read of the staged changes go with the rule they
   served (ADR 0027).
8. **The restart** is the operator's (ADR 0022 point 3): on a group,
   switch it away, restart the drained member, switch back. An action
   that restarts a UP's dataplane is its own issue, queued after this
   one (vbng #324; Brandon, 2026-11-02).
9. **A first deploy starts with the CP's settings** (Brandon,
   2026-11-02, found while moving tests/19's sizing): a UP whose
   mirror has never been through a full sync starts its dataplane only
   after its first SyncEnd; a UP with a mirror (an applied generation)
   starts at once, CP or no CP, as before (ADR 0003). A never-synced UP
   has nothing to forward, so nothing is lost by the wait, and a CP
   that already holds the UP's settings hands them over in that first
   sync. A UP whose settings are committed after its first sync (a lab
   that pushes its configuration after deploying) takes them at its
   next restart like any other change.

## Consequences

- The leaf is true for exactly the UP whose dataplane differs from
  its settings, from the moment the UP holds them until a life
  launched with them reports, and never on a UP that refused them.
- Contract: `DataplaneLaunch` (entity 33) and
  `StatusReport.dataplane_restart_pending`, both minor.
- Lab topologies set the settings in the CP's config instead of the
  UP's environment: tests/19 commits its heap and buffers with the
  acknowledgement and restarts VPP before its first wave, the
  operator's procedure, since its configuration is pushed after the
  UP's first sync.
- The lab's configure keyword gains the impact acknowledgement (the
  mi SetOptions extension), the first suite use of it.
- The UP's dataplane is sized from the CP, so a UP replaced on new
  hardware may need its settings changed with it; core placement is
  the node's, as before.
- A VPP not launched by the driver cannot be sized from the CP; that
  deployment keeps its own startup.conf and says so by refusing.

## Alternatives considered

- **The settings in the Welcome:** a second desired-state path beside
  Apply, unmirrored and unaudited.
- **Flags as node defaults overridden by the CP:** two sources for one
  setting, v0's precedence table again.
- **Keep the time rule, or OR it with the UP's bit:** reads false on
  every first deploy, or true forever on the mock.
- **Query VPP for its running settings on adoption:** observed state,
  but three CLI parsers for what the driver already knew at launch.
- **Fall back to the last settings that launched:** policy chosen by
  the UP and machinery for a case the apply-time check removes for the
  one value VPP is known to refuse.
- **An operator plugin set and core placement on the CP:** VPP
  vocabulary and node-local identity on the model (rules 5 and 8).
