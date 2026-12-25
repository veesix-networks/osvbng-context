# Research note: the UP's launch settings (dataplane-restart class)

Written before implementation, per ADR 0024.

- Issue: vbng #237
- Phase 1 step or work package: step 7 follow-up (the staged case of
  ADR 0022's recovery matrix, UPS-17), management plane before
  protocol breadth (ADR 0018)
- Feeds ADRs: 0048

## Question

ADR 0022 point 3 defines a dataplane-restart impact class: a change
that only a new dataplane process can take, accepted into running,
staged, reported as pending and realized by an operator's restart.
The datastore stages such changes (CFG-45) and the user-planes state
has a `pending-dataplane-restart` leaf (UPS-17), but no module
classifies anything dataplane-restart: the UP's launch settings
(workers, buffers, heap) are flags on the agent's command line
(`-dataplane-config`, internal/dataplane/vpp/open.go) that the CP
cannot see or change, so the operator has no managed way to size a
UP's dataplane and the recovery matrix's staged case cannot run. The
leaf reads false everywhere. What must be settled: which settings are
leaves, how they reach the UP, how VPP takes them, how the pending
state is acknowledged, and what the restart that realizes them costs
the sessions on the member.

## Sources read

- ADR 0022 point 3 and Consequences (impact classes, staged
  dataplane-restart); design/intended-state-and-recovery.md "Change
  impact classes" (the row "Launch settings: workers, buffers, heap,
  DPDK devices, plugin set | dataplane-restart | startup.conf").
- research/up-intended-state.md UPS-17; design/operational-state.md
  "The user-plane state and the port's link" (the acknowledgement by
  dataplane epoch start time); internal/cp/userplanes/state.go
  `pendingRestart`; internal/cp/config/datastore.go `stagedOf`,
  `Staged`; internal/cp/server.go `DataplaneEpoch` and the
  `up_dataplane_epochs` journal metadata.
- design/up-contract.md "Modeling rules" 1 (desired state, not
  verbs), 2 (no handles), 5 (capability-gated), 7 (adding an entity is
  minor), 8 (dataplane-neutral vocabulary); "Reconciliation flows"
  (placement, ADR 0029).
- TR-459 issue 2 (research/specs/tr-459.md) 4.2.3.1, the Management
  Interface: the CP pushes configuration to its UPs, and "hardware
  resources and physical configurations are transparent to the
  DBNG-CP"; 6.1.1, Association Update "used to signal a change of node
  level information, e.g., due to reconfiguration or an upgrade".
- VPP at the osvbng-vpp pin (tree c3200b88 in the build volume):
  - src/vpp/vnet/main.c, the early parse of `memory { main-heap-size
    %U }` with `unformat_memory_size` before the heap exists.
  - src/vppinfra/std-formats.c `unformat_memory_size`: an integer
    with an optional K, M or G suffix (powers of two), no suffix is
    bytes.
  - src/vlib/threads.c `cpu_config` (`VLIB_EARLY_CONFIG_FUNCTION
    (cpu_config, "cpu")`): `main-core %u`, `corelist-<type> <list>`,
    `coremask-<type>`, `skip-cores`, and `<type> %u` for a thread
    count, where the worker registration is named `workers`
    (src/vlib/main.c `VLIB_REGISTER_THREAD (worker_thread_reg)`); a
    count and a corelist for the same type is refused ("already
    configured"); a corelist needs main-core. Placement of counted
    workers (threads.c, the avail_cpu walk): each worker takes the
    next CPU of the process affinity after the main core, and when the
    affinity runs out VPP refuses to start ("no available cpus to be
    used for the ... thread").
  - src/vlib/buffer.c `vlib_buffers_configure`: `buffers-per-numa
    %u`, `page-size`, `default data-size %u`, `numa <n> { buffers %u
    }`; anything else is a parse error. Default 16384 per NUMA node
    (8192 unprivileged).
  - src/vlib/unix/plugin.c: `plugins { path, plugin <name> { enable |
    disable } }`, `plugin default { disable }` turns every plugin off
    unless enabled by name.
- internal/dataplane/vpp/launch.go (renderStartupConf, ensureVPP,
  launchVPP) and driver.go `Run` (launch before attach; a dead VPP is
  relaunched by the next Run); cmd/osvbng-up/main.go (mirror opened
  first, agent built before the driver runs); docker/up-entrypoint.sh
  (OSVBNG_VPP_HEAP, OSVBNG_VPP_BUFFERS, OSVBNG_VPP_WORKERS);
  tests/19-reconnect-storm (1G heap, 65536 buffers).
- osvbng v0 at bbcf9e00: pkg/config/system/dataplane.go,
  pkg/config/cpu.go, pkg/config/external.go `GenerateExternalConfigs`,
  templates/dataplane.conf.tmpl.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| ULS-1 | The UP's launch settings are configuration the CP owns, classified dataplane-restart by the module that holds them | ADR 0022.3; design/intended-state-and-recovery.md Change impact classes | done | internal/cp/userplanes TestLaunchSettingsClassifiedDataplaneRestart |
| ULS-2 | A commit carrying a launch setting is accepted into running and staged; nothing restarts the dataplane silently and a running dataplane is never reconfigured | ADR 0022.3; CFG-45 | done | internal/cp/userplanes TestLaunchSettingsClassifiedDataplaneRestart; internal/dataplane/vpp TestLaunchEntityRecordedNotApplied; tests/02-recovery The Staged Commit Shows Pending Dataplane Restart Until Acknowledged (same VPP pid, no new epoch) |
| ULS-3 | `pending-dataplane-restart` reads true for the UP whose settings changed, and for no other, until a dataplane life launched with them runs | UPS-17; ADR 0022.4 | done | internal/cp/userplanes TestPendingDataplaneRestart; internal/dataplane/vpp TestRestartPendingFollowsTheLaunchedSettings; internal/agent TestRestartPendingRidesTheStatusReport; tests/02-recovery staged case |
| ULS-4 | The settings reach the UP as desired state over the SCi, placed on the UP they name, and survive in the UP's mirror, so a dataplane relaunched with the CP unreachable launches with them | up-contract.md rule 1; ADR 0029; ADR 0022.1; ADR 0003 | done | internal/cp/userplanes TestLaunchEntityPlacedPerUP; internal/agent TestMirroredLaunchSettingsReachTheFirstLaunch, TestSyncedAfterTheFirstSync |
| ULS-5 | Rendered into startup.conf by the grammar of the pinned VPP: `cpu { workers N }`, `buffers { buffers-per-numa N }`, `memory { main-heap-size N }` with N a VPP memory size | VPP threads.c cpu_config, buffer.c vlib_buffers_configure, vnet/main.c, std-formats.c unformat_memory_size | done | internal/dataplane/vpp TestRenderStartupConfLaunchSettings; tests/02-recovery staged case (startup.conf, show threads) and tests/19 (heap and buffers) |
| ULS-6 | The contract and the model name the intent, not VPP's mechanism; a non-VPP UP could implement them without reading VPP docs | up-contract.md rule 8; TR-459 4.2.3.1 | done | internal/contract TestEntityKeyCoversEveryKind: DataplaneLaunch names workers, packet buffers and heap size, no VPP term (up-contract.md rule 8) |
| ULS-7 | No node-local handle crosses the SCi: a worker count, never a core list or a PCI address | CLAUDE.md rule 5 | done | internal/dataplane/vpp TestRenderStartupConfLaunchSettings: a count on the wire, main-core stays the node's flag |
| ULS-8 | A UP that cannot take the settings refuses the entity by name (the mock; a VPP the driver does not launch) | up-contract.md rule 5; ADR 0032.5 stance | done | internal/dataplane/vpp TestLaunchEntityRefusedWithoutLaunch; internal/agent TestMockRefusesLaunchSettings; deploy/compose/check.sh |
| ULS-9 | A worker count beyond the CPUs the process may run on does not stop a relaunch: the dataplane runs with as many as there are, and says so (ADR 0136; refused at the apply until then) | VPP threads.c (start refused when the affinity runs out) | done | internal/dataplane/vpp TestLaunchRunsWithTheCPUsThereAre |
| ULS-10 | DPDK devices as a launch setting | design/intended-state-and-recovery.md row | n/a | not a launch setting: ADR 0052 point 1 makes the device binding the node's (the UP chart's ports), research/dataplane-port.md DPP-1 to DPP-28 carry the DPDK rows |

## Options the spec leaves open, and the choice

Each went to the grill (Brandon, 2026-11-02, through the question
tool); every recommendation below was taken and ADR 0048 records the
decisions, with the leaf types (counts and megabytes), the record of
the launched settings beside startup.conf for an adopted VPP, and a
restart action as its own issue after this one (vbng #324).

1. **Which settings.** VPP has dozens of startup knobs. The
   intended-state table names workers, buffers, heap, DPDK devices and
   the plugin set. Recommendation: the worker count, the packet
   buffers per NUMA node and the heap size, nothing else now. The
   plugin set is not a leaf: which plugins load follows from what the
   driver programs (launch.go's deny-by-default list), a plugin name is
   VPP vocabulary (rule 8, ULS-6), and an operator who disables
   bng_pppoe has only made the UP advertise less. DPDK devices wait for
   todo item 6 (ULS-10). Core placement (main-core, corelists) stays
   node-local: a core number names this box's hardware (rule 5, ULS-7)
   and TR-459 4.2.3.1 keeps hardware resources off the CP.
2. **How they reach the UP.** (a) A new SCi entity placed on the UP,
   mirrored like every entity; (b) in the Welcome. (b) is a second
   path for desired state beside Apply, unmirrored and unaudited.
   Recommendation (a): a `DataplaneLaunch`-style entity, one per UP,
   adding a type is a minor contract version (rule 7).
3. **The flags.** `-dataplane-config` carries heap, buffers and
   workers today. Recommendation: they leave the flags, the driver's
   built-in defaults apply where a leaf is unset, and the CP is the
   only source; main-core stays a flag (node-local, option 1). v0 had
   three sources (YAML, environment, an auto layout) with a precedence
   table, the defect below.
4. **The acknowledgement.** Today a staged change is pending while it
   was committed after the UP's current dataplane epoch began. That
   rule reads false when the dataplane life began before the UP had
   the settings: a UP whose config is in the CP's initial file and
   whose VPP starts first (every lab and every first deploy), or a VPP
   restarted while the CP was away with the old settings mirrored. It
   reads true forever on a UP that refuses the entity (the mock). The
   UP is the one party that knows what its running dataplane was
   launched with. Recommendation: the UP reports it, a
   `restart_pending` bit on the StatusReport (true while the settings
   it holds differ from those its running dataplane launched with),
   and the leaf reads that bit; the time rule and the epoch start time
   recorded for it go (ADR 0027).
5. **Validation.** VPP refuses to start when the worker count exceeds
   the CPUs of its affinity; a relaunch that fails leaves the member
   with no dataplane. Recommendation: the driver refuses such an
   entity at the apply (ULS-9) and keeps the settings it had; heap and
   buffers are bounded by the YANG range only, and a launch that still
   fails is what it is today, retried and logged, with no silent
   fallback to other settings (rule 8a).

## What a restart costs the sessions on the member

Measured on tests/02-recovery "VPP Kill With The CP Up" against the
images of osvbng main at 51b5535 (one dual-stack IPoE subscriber, one
UP): VPP killed at 15:23:11.998, the new dataplane epoch with the
session back in VPP from the mirror by 15:23:17.087, about 5 s,
which includes the driver's liveness poll (3 s) and the agent's
1 s retry; the CP audits clean 10 s later and fresh traffic verifies.
For that window the member forwards nothing.

- Sessions survive: the CP's contexts are untouched (the agent's
  association holds), the mirror reprograms them (UPS-9), the
  accounting fold rebases on the new epoch (ADR 0033 point 5).
- PPPoE: the echo offload lives in the dataplane and restarts with
  it; the subscriber's own echoes go unanswered for the outage. The
  lab's pppd (tests/09, `lcp-echo-interval 2`, `lcp-echo-failure 3`)
  gives up after about 6 s, so a restart in place is not hitless for
  an aggressive CPE.
- The routing stack is not restarted (ADR 0038 point 10) and the
  kernel mirror pairs return with the new life.
- So the restart in place is disruptive for the outage; the hitless
  path is ADR 0022's procedure on a two-member group: switch the group
  away, restart the drained member's dataplane, switch back (tests/03
  and tests/10 prove the switchover itself). The single-member lab
  case asserts the state machine, not hitlessness.

## v0 behavior and audited defects

osvbng v0 (bbcf9e00) kept the dataplane settings in the node's YAML
(`dataplane:` in pkg/config/system/dataplane.go: main-core, workers as
a core list, cp-cores, memory, statseg, dpdk), resolved the CPU layout
from YAML, then environment, then an auto layout by core count
(pkg/config/cpu.go `ResolveCPULayout`), and rendered
templates/dataplane.conf.tmpl once, in `GenerateExternalConfigs`
before VPP starts. Defects for this note:

1. Three sources for one setting with a precedence table, one of them
   an environment variable the container template sets.
2. No runtime path and no indication: an edited `dataplane:` section
   is read only at the next generation; nothing says the running VPP
   differs from the file.
3. Core lists and PCI addresses in the config: node-local hardware
   identity in what would be the CP's model (rule 5).
4. `buffers-per-numa 65536` hardcoded in the template, configuration
   the operator could not reach.
5. `plugin default { enable }`: every plugin loads, used or not.

## Oracles and real equipment

No protocol oracle applies; the dataplane is the oracle. The pinned
VPP's parsers above are the grammar, and the rendered startup.conf is
asserted by reading it back from the UP after the relaunch (the lab
case) and by the renderer's unit tests. `show threads` on the UP is
the independent check that the worker count took.

## No-lock-in and resilience answers

- A second access protocol: untouched; launch settings name no
  protocol.
- A second transport: untouched.
- A non-VPP UP: the entity names intent (forwarding workers, packet
  buffers, control memory); a dataplane that cannot take a setting
  refuses the entity by name (ULS-8), as the mock does.
- Hardcoded policy: the defaults are the driver's documented
  defaults, applied only where the operator set nothing; no fallback
  is invented (option 5).
- Resilience (rule 10): the entity is per UP, not per group; nothing
  changes on a group state change. It is mirrored, so a relaunch with
  the CP away takes the settings (ULS-4). Two members of a group may
  carry different settings, which is what the switchover procedure
  needs (restart one, then the other). A CP failover replays the
  placement from the journal like every placed entity.

## Exit

- Unit tests of the module's classifier and renderer, the driver's
  renderer, its refusal (ULS-9) and the mock's refusal (ULS-8), the
  pending bit on the agent and the state leaf on the CP.
- tests/02-recovery "The Staged Commit Shows Pending Dataplane
  Restart Until Acknowledged", read through tests/gnmi.robot: commit
  a worker count, the leaf true, VPP still the same process, Kill
  VPP, the leaf false, the setting in the new life's startup.conf
  and in `show threads`.
- The compose rig's mock refusing the entity.
