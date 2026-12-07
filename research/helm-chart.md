# Research note: the Helm charts and the configuration store (phase 1 install path)

Written before implementation, per ADR 0024.

- Issue: vbng #328
- Phase 1 step or work package: the phase 1 exit ("a greenfield ISP
  could run IPoE subscribers on one node from a Helm install",
  design/phase1-ipoe-plan.md), todo item 3, migration item 5 of
  design/cp-config-and-reconcile.md
- Feeds ADRs: 0050

## Question

There is no way to install osvbng on Kubernetes. deploy/ holds the
compose rig only; the CP keeps its configuration generations as files
under its data directory (`config.File`, persist_file.go), which a pod
loses with its volume; the UP's node-local settings (ports, main core,
the routing stack, the CP address) are environment variables of a
containerlab node; nothing says what the UP pod needs from the node
(capabilities, hugepages, exclusive CPUs, the dataplane NICs) or how
the kubelet's restarts square with ADR 0022 (an agent restart keeps
VPP) and ADR 0049 (only the operator restarts the dataplane). The
phase 1 exit cannot be claimed until a chart installs the CP and a UP
on one k3s node and tests/01's shape passes through it. This note
settles the charts' units, where configuration persists in the
cluster and how it is seeded, the UP pod's shape, the restart
semantics the charts must keep, and the lab that proves it.

## Sources read

- ADR 0003 (one conformant node first; vanilla APIs plus Multus,
  SR-IOV, hugepages and the CPU manager; k3s reference, RKE2 sibling;
  the cattle amendment), ADR 0008 (Helm charts, CP and UP, from an
  OCI registry; pinned images, IfNotPresent; runtime never
  depends on the registry; air-gapped bundle), ADR 0015 (the driver
  renders startup.conf; "the chart should set driver settings
  instead"; the k8s split "deliberately not designed here"), ADR 0016
  (components on a bus; shared runtime state in Redis), ADR 0019
  (Persistence: "a Kubernetes custom resource holding the running
  tree and a retained history"; "the CP chart gains a custom resource
  definition"), ADR 0022 (points 1 to 3: the mirror, the dataplane
  epoch is VPP's lifetime, nothing restarts the dataplane silently),
  ADR 0038 point 2 (FRR in the UP image under watchfrr, started by the
  entrypoint, never by the agent; "the chart decides containers at
  M4"), ADR 0048 (points 1, 5, 6, 9: main-core stays a node-local
  flag; the worker count refused against the affinity; a never-synced
  UP starts VPP after its first SyncEnd), ADR 0049 (the restart action;
  `Capabilities.dataplane_restart` true only with launch on).
- design/cp-config-and-reconcile.md "Persistence" (one custom
  resource per instance; bootstrap: "chart values seed generation 1
  through the same commit path"; open item: history retention),
  design/intended-state-and-recovery.md, design/up-node-lifecycle.md
  (node versus logical UP; personality lives in the CP).
- The code at origin/main 71624f4: cmd/osvbng-cp/main.go (flags;
  `config.NewFile(filepath.Join(*dataDir, "config"), 50)`; gNMI
  refuses plaintext off loopback), internal/cp/config/persist.go (the
  `Persistence` interface: Save, Confirm, Load; `Record` holds the
  whole tree per generation), cmd/osvbng-up/main.go, docker/Dockerfile,
  docker/Dockerfile.up (tini as subreaper, FRR 10.7.1),
  docker/up-entrypoint.sh (the respawn loop as supervisor, the
  dataplane netns, FRR started once), internal/dataplane/vpp/launch.go
  (`renderStartupConf`: `cpu { main-core N [workers W] }`, `buffers {
  buffers-per-numa N }`, no page size, no `relative`; `availableCPUs`
  counts the affinity; VPP launched with Setsid), tests/01-ipoe-punt
  (the lab caps NET_ADMIN, SYS_ADMIN, IPC_LOCK, SYS_NICE).
- VPP at the osvbng-vpp pin (build volume tree): src/vlib/threads.c
  `cpu_config` (`relative` sets `cpu_translate`; main-core and
  corelists become indices into the process affinity) and
  `vlib_thread_init` (without `relative` the available set is
  `os_get_online_cpu_core_bitmap`, so an absolute main-core outside the
  cpuset fails; workers without a corelist take the next available CPU
  of that set, skipping CPU 0); src/vppinfra/unix-misc.c
  `os_get_cpu_affinity_bitmap` (`sched_getaffinity`); src/vlib/buffer.c
  `vlib_buffer_main_init_numa_node` (no `page-size`: try the default
  hugepage size, on failure log "falling back to non-hugepage backed
  buffer pool" and use normal pages); src/vppinfra/pmalloc.c
  `clib_pmalloc_init` (the arena page size is the default hugepage
  size) and `clib_pmalloc_create_shared_arena` ("unsupported page size"
  for any other huge size; mmap, then mlock, then memset);
  src/vpp/vnet/main.c (`memory { default-hugepage-size }` sets the
  default VPP uses).
- research/specs/kubernetes/ (fetched 2026-11-03 for this note):
  custom-resource-definitions.md, custom-resources.md, etcd-limits.md
  ("Request size limit": 1.5 MiB by default), encrypt-data.md
  (custom resources encryptable since v1.26), k3s-secrets-encryption.md
  and rke2-secrets-encryption.md (the generated configuration names
  `secrets` only; RKE2 generates it automatically, k3s with
  `--secrets-encryption`), helm-charts.md ("Limitations on CRDs":
  never upgraded, never deleted, not templated), helm-crd-best-
  practices.md, helm-registries.md, cpu-management-policies.md ("Static
  policy"), topology-manager.md, hugepages.md ("API": requests equal
  limits, memory or CPU also requested, container scope, emptyDir
  medium HugePages), pod-security-standards.md (Baseline forbids
  NET_ADMIN, SYS_ADMIN, IPC_LOCK, hostPath), security-context-
  capabilities.md, probes.md ("Probe results": a liveness failure
  kills the container), pod-lifecycle.md, share-process-namespace.md,
  linux-pid-namespaces.md (pid_namespaces(7): when a namespace's init
  terminates, the kernel SIGKILLs every process in it), multus-cni.md
  (the networks annotation with `interface`), cni-host-device.md (moves
  the device into the pod netns and back on DEL), sriov-network-device-
  plugin.md, k3s.md (Running K3s in Docker, `--kubelet-arg`,
  packaged components, local-path storage, Multus through the
  rke2-multus HelmChart), rke2-multus.md, access-api-from-pod.md,
  rbac.md ("Referring to resources": create cannot be restricted by
  resourceNames).
- osvbng PR #44 (Christopher Adigun, opened 2026-01-26, closed
  unmerged 2026-05-27): the description, the two commits' chart
  (statefulset, NADs, entrypoint ConfigMap), and the thread. Read for
  its problems only; nothing from it enters this tree.
- osvbng v0 at bbcf9e00: pkg/config/cpu.go `ResolveCPULayout`,
  `DetectAvailableCores` (Brandon's code).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| HLM-1 | The CP and the UP are separate deployables installed by separate charts; SCi and CPRi cross the gRPC boundary even on one node | ADR 0003; ADR 0008 | done | tests/21-k3s-install "The Two Charts Install As Separate Releases" (two releases, two namespaces, the UP dialling the CP release's Service) (vbng #332) |
| HLM-2 | The charts use vanilla Kubernetes APIs only, plus Multus, the hugepage resources and the CPU manager; nothing distro-specific; k3s is the tested reference | ADR 0003 | done | deploy/helm (core, apps and rbac APIs plus the NetworkAttachmentDefinition and the device plugin's extended resources, ADR 0051); the distribution-specific steps are deploy/helm/README.md's prerequisites; tests/21-k3s-install "The Two Charts Install As Separate Releases" on k3s v1.36 (vbng #332) |
| HLM-3 | Images are pinned by tag, pulled IfNotPresent, from a registry the values name, so an air-gapped mirror needs no chart change; the charts publish as OCI artifacts | ADR 0008; helm-registries.md | done | tests/21-k3s-install "The Two Charts Install As Separate Releases" (IfNotPresent, the images imported into the node's store), "The Charts Publish As OCI Artifacts" (make helm-push to a registry, pulled back and rendered); scripts/check-helm.sh in make ci (vbng #332) |
| HLM-4 | The UP chart sets driver settings and never writes startup.conf | ADR 0015 | done | tests/21-k3s-install "The Ports Arrive By Role And The Node Id Is The Node's" (no startup.conf mounted; the driver renders it from the env the chart sets) (vbng #332) |
| HLM-5 | Configuration generations persist in the cluster API, written by the CP alone, each stored object below the API's request size limit, and the CP refuses a commit whose generation would not fit | ADR 0019; etcd-limits.md "Request size limit" | done | internal/cp/config TestKubernetesStoreSurvivesReopen, TestKubernetesStoreLoadOrderAndScope, TestKubernetesStoreRefusesOversizeGeneration, TestKubernetesStoreFailures, TestKubernetesClientRereadsToken (vbng #330); in a cluster, tests/21-k3s-install "The Seed Commits Generation 1 As A Secret", "A Replaced CP Pod Replays Its Journal Over The Stored Configuration" (vbng #332) |
| HLM-6 | The retained history is pruned to a configured number of generations | design/cp-config-and-reconcile.md open items | done | internal/cp/config TestKubernetesStoreSurvivesReopen, TestKubernetesStoreFailures (a failed prune keeps the generation and is retried) (vbng #330) |
| HLM-7 | On an empty store, chart values seed generation 1 through the commit path, validated like any commit; with a generation present the seed is ignored | design/cp-config-and-reconcile.md "Bootstrap order" | done | internal/cp/config TestSeedCommitsOnceOnAnEmptyStore, TestSeedRefusals; scripts/cmd-runs.sh seeds tests/01's tree and restarts over it (vbng #330) |
| HLM-8 | Sensitive leaves (RADIUS secrets) are stored where the distribution's encryption at rest covers them | CLAUDE.md security; encrypt-data.md; k3s and rke2 secrets-encryption.md | done | internal/cp/config TestKubernetesStoreSurvivesReopen (each generation a Secret of type veesix.net/config-generation) (vbng #330); deploy/helm/README.md "Cluster prerequisites" (k3s secrets-encryption), on in tests/21-k3s-install's node (vbng #332) |
| HLM-9 | The CP's service account holds the least privilege the store needs, in its own namespace only | CLAUDE.md security; rbac.md | done | internal/cp/config TestKubernetesStoreConfirm (every call create, get, list, patch or delete on secrets in the pod's namespace) (vbng #330); tests/21-k3s-install "The Seed Commits Generation 1 As A Secret" (the Role holds exactly those verbs, no ClusterRoleBinding names the CP's namespace) (vbng #332) |
| HLM-10 | The CP's journal lives on a persistent volume, so a CP pod replaced on the node replays it (CP restart hitless) | ADR 0011; ADR 0022 context | done | tests/21-k3s-install "A Replaced CP Pod Replays Its Journal Over The Stored Configuration" (the session listed again, the seed ignored, the generations unchanged, forwarding throughout) (vbng #332) |
| HLM-11 | Redis is deployed by the CP chart as rebuildable runtime state, without persistence | ADR 0016; ADR 0031 point 5 | done | tests/21-k3s-install "The CP And Its Redis Run Under The Restricted Standard" (no snapshot, no append-only file, no claim) (vbng #332) |
| HLM-12 | The UP pod is Guaranteed QoS with an integer CPU request so the static CPU manager gives it exclusive CPUs | cpu-management-policies.md "Static policy" | done | tests/21-k3s-install "The UP Pod Is Guaranteed On An Exclusive Cpuset" (three CPUs, none of the reserved 0 and 1); values.schema.json refuses a fractional count (scripts/check-helm.sh) (vbng #332) |
| HLM-13 | VPP's main thread and workers land inside the pod's cpuset whatever CPU numbers the kubelet assigned | ADR 0048 point 1; threads.c `cpu_config`; PR #44 problem 1 | done | internal/dataplane/vpp TestRenderStartupConfPlacementAndPageSize, TestLaunchWorkersCountedInTheCpuset, TestStartOverWidensTheChildAndRestores, TestOpenRefusesBadSettings; tests/01 "VPP Runs Inside The Cpuset With The Agent And FRR On Its Main Core" (cpu-set 2,12,14, main on 2), tests/02 "The Staged Commit Shows Pending Dataplane Restart Until Acknowledged" (the worker on 12) (vbng #336) |
| HLM-14 | Hugepages are requested as a resource with request equal to limit, mounted as an emptyDir of medium HugePages, and VPP's buffer pool uses the requested page size | hugepages.md "API"; pmalloc.c `clib_pmalloc_init` | done | internal/dataplane/vpp TestRenderStartupConfPlacementAndPageSize, TestOpenReadsPlacementAndHugepages; tests/01 "The Buffer Pool Is On The Requested Hugepages" (19 pages of 2M on a 1G default host) (vbng #336); tests/21-k3s-install "The Buffer Pool Is On The Pod's Hugepages" (the chart's request equal to the limit, the emptyDir and the downward API budget) (vbng #332) |
| HLM-15 | A launch setting whose buffer pool exceeds the pod's hugepages is refused by name, never left to VPP's silent fallback to normal pages | ADR 0048 point 6 (the same rule for workers); buffer.c fallback; rule 8a | done | internal/dataplane/vpp TestBufferPoolBytes, TestLaunchEntityRefusedBeyondTheHugepages, TestOpenRefusesBadSettings (the default pool beyond the budget fails Open) (vbng #336) |
| HLM-16 | Dataplane ports reach the pod through Multus host-device, the pod-side interface named by the port's role name, until DataplanePort (todo item 6) | ADR 0003; cni-host-device.md; multus-cni.md; rule 5 | done | tests/21-k3s-install "The Ports Arrive By Role And The Node Id Is The Node's" (the node's eth1 and eth2 in VPP as host-access0 and host-core0, host-ports role to role) (vbng #332) |
| HLM-17 | The UP container holds exactly the capabilities the lab proved (NET_ADMIN, SYS_ADMIN, IPC_LOCK, SYS_NICE), runs AppArmor unconfined, in a namespace labelled for the Privileged standard; the CP and Redis pods meet Restricted | pod-security-standards.md; the spike; ADR 0051 | done | tests/21-k3s-install "The UP Pod Holds Four Capabilities And Its Devices Without Privilege" (no privileged flag; tun and vhost-net from the device plugin, ADR 0051), "The CP And Its Redis Run Under The Restricted Standard" (admitted by a namespace enforcing Restricted) (vbng #332) |
| HLM-18 | An agent crash or restart leaves VPP and FRR running: the agent, VPP and FRR share one container whose entrypoint supervises the agent | ADR 0022 point 2; ADR 0038 point 2; linux-pid-namespaces.md | done | tests/21-k3s-install "An Agent Kill Keeps VPP And The Traffic" (the same VPP pid, no container restart, no violated flow) (vbng #332) |
| HLM-19 | Nothing in the charts restarts the dataplane behind the operator: no liveness probe on the UP, and a chart upgrade does not replace a running UP pod until the operator deletes it | ADR 0022 point 3; ADR 0049; probes.md "Probe results" | done | tests/21-k3s-install "A Helm Upgrade Leaves The UP Pod Running Until It Is Deleted" (the same pod and VPP, no pod updated), "A Replaced UP Pod Forwards From Its Mirror Without The CP" (the deleted pod's successor on the new template) (vbng #332) |
| HLM-20 | The restart-dataplane action works inside the pod (launch on, the capability advertised) | ADR 0049 points 4, 5 | done | tests/21-k3s-install "The Restart-Dataplane Action Restarts VPP Inside The Pod" (a new VPP and epoch, no container restart, the session forwarding again) (vbng #332) |
| HLM-21 | A first deploy starts VPP only after the UP's first SyncEnd, unchanged by the chart | ADR 0048 point 9 | done | tests/21-k3s-install "The First VPP Started After The First Sync" (vbng #332) |
| HLM-22 | The UP's desired-state mirror survives the pod's replacement on the node, so a UP restarted while the CP is unreachable forwards from it | ADR 0022 point 1; ADR 0003 survivability | done | tests/21-k3s-install "A Replaced UP Pod Forwards From Its Mirror Without The CP" (CP scaled to zero, the pod deleted, the new pod reprogrammed from the hostPath mirror, the pool back at the core, both directions arriving) (vbng #332) |
| HLM-23 | The UP's node identity comes from the node it runs on, its logical UP from the release values; no node-local handle reaches the CP | design/up-node-lifecycle.md; rule 5 | done | tests/21-k3s-install "The Ports Arrive By Role And The Node Id Is The Node's" (node k3s from spec.nodeName, logical UP up-lab-1, ports by role) (vbng #332) |
| HLM-24 | gNMI keeps TLS mandatory off loopback; without a certificate the listener stays on loopback | gNMI 3.1; cmd/osvbng-cp gnmi.Setup | done | tests/21-k3s-install "The CLI In The CP Pod Lists The Session" (loopback, plaintext, no Service, kubectl exec osvbng), "gNMI Behind The Service Requires TLS And Credentials" (TLS and a password through the Service, plaintext refused); scripts/check-helm.sh refuses TLS without credentials (vbng #332) |
| HLM-25 | The agent and FRR do not run on the cores VPP's workers poll | rule 4; research/vpp-dataplane-performance.md | done | tests/01 "VPP Runs Inside The Cpuset With The Agent And FRR On Its Main Core" (osvbng-up, zebra, bgpd, ospfd, watchfrr allowed on 2 alone), tests/02 "The Staged Commit Shows Pending Dataplane Restart Until Acknowledged" (the agent on 2 beside a worker on 12); docker/up-entrypoint.sh (vbng #336) |
| HLM-26 | A k3s single node in the lab installs both charts and passes tests/01's shape: the subscriber online, traffic both ways, the pool advertised to the core | issue #328; ADR 0003 consequences | done | tests/21-k3s-install "The One-Member Group Advertises The Pool", "Subscriber Comes Online End To End", "Session Traffic Forwards Both Ways" (all six flows) (vbng #332) |
| HLM-27 | A UP under the chart advertises `mpls` and takes an `mpls-enabled` interface: the container sizes the label table of the dataplane namespace it made (platform_labels, a per-namespace sysctl with no netlink equivalent) | ADR 0057 points 4 and 7; mpls-sysctl.md; capability-checks.md net_ctl_permissions | done | tests/21-k3s-install "The UP Pod Advertises MPLS And Takes The Enabled Core Interface Without Privilege" (capabilities/mpls true, the audit clean on the seed's mpls-enabled core0, platform_labels 1048575 in the pod's dataplane namespace, /proc/sys still ro and /run/osvbng/proc a procfs, show mpls interface naming host-core0); internal/kernelnet TestOwnProcfsMountedOnceOrRefused (the mount skipped when present, each refusal named) (vbng #413) |
| HLM-28 | The UP pod holds no privilege for MPLS beyond ADR 0050 point 10's, and whatever it holds is admitted by the Privileged label alone, under k3s as shipped and hardened and under RKE2 with and without profile cis | pod-security-standards.md; pod-security-admission-config.md "Defaults applied when a mode label is not set"; k3s-hardening-guide.md; rke2-pod-security-standards.md | done | deploy/helm/osvbng-up unchanged (no value, no privileged flag); tests/21-k3s-install "The UP Pod Advertises MPLS And Takes The Enabled Core Interface Without Privilege" (securityContext without privileged) beside "The UP Pod Holds Four Capabilities And Its Devices Without Privilege" (the four capabilities, the Privileged label); the admission under k3s hardened and RKE2 cis follows from the label alone, the appendix's reading of the admission configuration (vbng #413) |
| HLM-29 | The devices of ADR 0051 and ADR 0052 (tun, vhost-net, a DPDK port's vfio group) keep arriving beside the MPLS path, and IPC_LOCK keeps its meaning for VPP's locking and vfio's pinning | ADR 0051; ADR 0052 point 2; capability-checks.md mlock.c and vfio_iommu_type1.c | done | tests/21-k3s-install "The UP Pod Advertises MPLS And Takes The Enabled Core Interface Without Privilege" (devic.es/vhost-net still requested, the taps and the mirror up with MPLS on), "The Buffer Pool Is On The Pod's Hugepages" (IPC_LOCK's meaning unchanged: no user namespace, hostUsers untouched); tests/22-dpdk-vdev and 23-hw-x520 unchanged for the vfio path (vbng #413) |

## Options the spec leaves open, and the choice

Every recommendation below was taken in the grill (Brandon,
2026-11-03, three rounds of eleven questions); ADR 0050 records the
answers.

1. **Chart units** (HLM-1, HLM-11). (a) Two charts, `osvbng-cp` (CP,
   Redis, the store's RBAC) and `osvbng-up` (one UP per release), FRR
   inside the UP container as today. (b) One chart with `cp.enabled`
   and `up.enabled`. (c) An umbrella over two subcharts. Recommended:
   (a). ADR 0008 already names two charts, a central CP and remote UP
   sites install them in different clusters, and an umbrella is a
   third artifact to version for the one-node case only. A one-node
   install is two `helm install` lines.
2. **Where generations persist** (HLM-5, HLM-6, HLM-8, HLM-9). One
   object holding the running tree and history (ADR 0019's wording)
   does not fit: a lab tree is 16 KB (tests/03), a production tree with
   hundreds of circuits reaches hundreds of KB, and 50 retained
   generations of whole trees exceed the 1.5 MiB request limit long
   before that (etcd-limits.md). So one object per generation, named
   by instance and number, labelled by instance, pruned on save: the
   `Persistence` interface maps onto create, patch (Confirm), list
   and delete one to one. The open choice is the kind:
   (a) a Secret per generation (type `veesix.net/config-generation`,
   the tree gzipped). The tree carries `osvbng:sensitive` leaves (RADIUS
   shared secrets); Secrets are what the distributions encrypt at rest
   (RKE2 by default, k3s with `--secrets-encryption`; both generated
   configurations name `secrets` only), and the charts ship no CRD,
   which removes Helm's CRD limits (never upgraded, never deleted).
   Cost: RBAC on Secrets cannot be narrowed by name for create, so the
   CP may read every Secret in its namespace; a dedicated namespace
   holds only its own. (b) A `ConfigGeneration` custom resource: a
   typed object (`kubectl get` columns for number, principal, time) and
   RBAC on that resource alone, but plaintext in etcd unless the
   operator writes an EncryptionConfiguration naming it, which on k3s
   means replacing the distribution's own; and the CRD needs its own
   install path. (c) The tree in a custom resource with the sensitive
   values moved to one Secret: both costs plus a split write.
   Recommended: (a), superseding ADR 0019's persistence point on the
   kind and the one-object shape. Size: a gzipped generation over
   1 MiB (the Secret limit) fails the commit naming the size.
3. **The Kubernetes client** (HLM-5). (a) A minimal client in the
   store's package: the in-cluster token (re-read per request, since
   projected tokens rotate), the CA and namespace files, five REST
   calls over net/http (access-api-from-pod.md), tested against
   httptest. (b) client-go: the reference client and about forty
   modules into the CP's build for five calls. Recommended: (a).
4. **Seed semantics** (HLM-7). (a) Seed once: the values carry an
   initial tree as JSON_IETF in a Secret mounted read-only; the CP
   commits it as generation 1 (principal `bootstrap`) only when the
   store is empty, and ignores it after. (b) Values as desired state on
   every upgrade: a second writer beside gNMI, and an upgrade that
   reconfigures the network. Recommended: (a); the estate's GitOps
   goes through gNMI (design/up-node-lifecycle.md "GitOps layering").
   A file store keeps working outside Kubernetes (`-config-store
   file|kubernetes`), so the compose rig and the containerlab suites
   are untouched.
5. **The UP workload** (HLM-19, HLM-22, HLM-23). (a) A DaemonSet per
   release, scheduled by a node label naming the logical UP
   (`osvbng.veesix.net/user-plane: <name>`), `updateStrategy: OnDelete`:
   `helm upgrade` changes the template and the running pod keeps
   forwarding until the operator deletes it, after switching its
   groups away (ADR 0049's procedure). (b) A StatefulSet of one with
   OnDelete: the same, with a stable pod name and a scheduler that
   honours cordons. (c) A Deployment: RollingUpdate or Recreate only,
   so an upgrade restarts the dataplane at once. Recommended: (a); a
   UP owns one node's NICs, which is what a DaemonSet is for, and the
   label is where the operator says which node carries which UP.
   Node id from the downward API (`spec.nodeName`).
6. **The UP container shape** (HLM-18, HLM-20, HLM-21). (a) One
   container, as the lab image is: tini, the entrypoint's respawn loop
   supervising the agent, VPP launched by the driver, FRR under
   watchfrr. An agent crash is respawned inside the container; VPP
   and FRR keep running; ADR 0048 point 9 and ADR 0049 work unchanged.
   A container restart (OOM kill, node reboot) restarts all three,
   because the kernel kills a PID namespace with its init. (b) VPP in
   its own container, the agent rendering startup.conf to a shared
   volume (ADR 0015's sketch): the kubelet then starts VPP before the
   first SyncEnd (breaks ADR 0048 point 9), the restart action needs a
   shared PID namespace and a container restart to take new settings,
   and the capability goes false. Recommended: (a), superseding ADR
   0015's "the kubelet supervises the VPP container" and ADR 0022's
   "the kubelet in production" with "the entrypoint in the UP
   container, under Kubernetes as in the lab".
7. **Probes** (HLM-19). The UP: none. A liveness failure kills the
   container and with it VPP (probes.md), which is the silent restart
   ADR 0022 forbids; readiness gates nothing, since no Service sends
   to a UP. The CP: a TCP readiness probe on the SCi port; no liveness
   probe, because a crashed CP is restarted by its restart policy and
   a hung one is a defect to see, not to mask. Recommended as stated.
8. **CPU placement** (HLM-12, HLM-13, HLM-25). The driver always
   renders `cpu { relative main-core N ... }`: N becomes an index into
   the affinity, so the default 0 is the first CPU the kubelet gave,
   on bare metal and in containerlab exactly as before (the affinity
   is every CPU there). Proven on the spike: a cpuset of 2,12,14 put
   main on 2 and workers on 12 and 14; absolute `main-core 0` aborted.
   Housekeeping: VPP's workers poll at 100 percent, and the agent (the
   punt relay) and FRR scheduled onto a worker core steal its cycles.
   (a) The entrypoint starts FRR and the agent pinned to the main
   core; the driver launches VPP over the pod's whole cpuset, which it
   reads before narrowing (`taskset` within the cpuset is allowed).
   (b) Leave it to CFS. Recommended: (a); v0 kept its CP cores off the
   workers for the same reason.
9. **Hugepages** (HLM-14, HLM-15). VPP's physmem arena takes the
   node's default hugepage size (pmalloc.c) and refuses another huge
   size; this build host defaults to 1 GiB, so a pod that requests
   `hugepages-2Mi` gets a buffer pool on normal pages, silently (the
   spike, `failed to mmap 1 pages ... falling back`). (a) A node-local
   driver setting `hugepage-size` (from the same values key as the
   resource request) rendered as `memory { default-hugepage-size }`,
   and a budget (`hugepages`, from the downward API's
   `limits.hugepages-<size>`) against which the driver refuses a
   DataplaneLaunch whose buffer pool (buffers-per-numa times 2304 bytes,
   rounded to pages) does not fit, as it refuses workers beyond the
   affinity. Corrected at vbng #331 from buffer.c at the pin: the
   stride is vlib_buffer_alloc_size, 2304 rounded to the cache line and
   given one more line for an even count, 2368 bytes; the pages are
   `(buffers - 1) / (pagesize / 2368) + 1`, 19 two MiB pages for the
   default 16384 (the spike's charge); and VPP builds one pool per
   NUMA node online with memory, so the budget is that times the
   nodes. Also from threads.c: in relative mode a worker never takes
   CPU 0, so a set holding CPU 0 with main elsewhere has one worker
   CPU fewer. The budget comes from the downward API because the
   container's own hugetlb files read `max`; the kubelet enforces the
   limit on the pod cgroup (the spike). (b) Render the size only and
   accept the fallback. Recommended: (a). Hugepages are optional while
   ports are af_packet: no request, no setting, normal pages as today.
10. **Privileges** (HLM-17). (a) The four capabilities the lab
    proved, `appArmorProfile: Unconfined` (the runtime's default
    profile denies the mount `ip netns add` needs: `mount
    --make-shared /run/netns failed: Permission denied` under
    docker-default, ok unconfined), the namespace labelled
    `pod-security.kubernetes.io/enforce: privileged`. (b)
    `privileged: true`: every device and capability, nothing gained
    for af_packet. Recommended: (a). DPDK with vfio (todo item 6) adds
    the vfio devices through the SR-IOV device plugin, not privilege.
11. **The mirror's volume** (HLM-22). (a) hostPath
    `/var/lib/osvbng-up/<logical-up>`: survives the pod, dies with the
    node, which matches cattle. (b) emptyDir: a pod replaced while the
    CP is unreachable comes back with nothing to forward. Recommended:
    (a).
12. **gNMI exposure** (HLM-24). Default: loopback only, plaintext, as
    the lab runs it, reachable by `kubectl exec ... osvbng` (the CLI is in
    the image). With `gnmi.tls.secretName` and `gnmi.usersSecretName`
    set, the listener moves to the pod address with TLS behind a
    Service. Secure without setup, open on purpose.
13. **The lab** (HLM-26). (a) k3s v1.36 as a containerlab node
    (`rancher/k3s`, privileged, `--kubelet-arg` for the static CPU
    manager), links to the subscribers and core nodes as in tests/01,
    images imported with `ctr images import`, Multus by the
    rke2-multus HelmChart, the charts installed from the tree, a Robot
    suite asserting what tests/01 asserts. (b) kind: not the reference
    distribution. (c) A VM: closer to a customer node, minutes to boot
    and no containerlab links. Recommended: (a); the spike booted it in
    under a minute.

## v0 behavior and audited defects

v0 never shipped a Kubernetes install. Its CPU layout
(pkg/config/cpu.go `ResolveCPULayout`, Brandon's code) counts the
available CPUs (`cpu.max` quota, else `runtime.NumCPU`) and numbers
cores 0 to N-1 absolutely: under the static CPU manager there is no
quota (cpu-management-policies.md: "CFS quota is not used"), so it
counts every host CPU and places VPP on cores outside the cpuset.
Defect V0-HLM-1: core numbers from a count, not from the affinity.
v0 did keep its CP cores apart from the workers (the auto layout's
CP column), which option 8 keeps.

osvbng PR #44 (study only) hit these problems, each answered above:

- P1: `nproc` reported host cores; it parsed `Cpus_allowed_list` and
  substituted absolute core numbers into a templated conf. Answered by
  `relative` (option 8), which needs no parsing and no template.
- P2: hugepages mounted and sysctl'd by the entrypoint fought the
  kubelet; it moved to resource requests, and DPDK still logged "No
  free 1048576 kB hugepages reported on node 0" and "No more space for
  user mem maps": the default-size trap of option 9.
- P3: ConfigMaps mounted over /etc/frr are read-only, so its
  entrypoint copied and symlinked them. Here the agent renders frr.conf
  (ADR 0038 point 6); no ConfigMap mounts over a path anything writes.
- P4: startup.conf, osvbng.yaml and frr.conf as ConfigMap templates
  with `sed` placeholders: the second source of truth ADR 0015
  rejected.
- P5: generations kept in an emptyDir (`config-versions`): lost on
  every pod replacement. Option 2.
- P6: one NAD per host device, attached by name, VPP then saw `net1`
  and `net2`. HLM-16: the annotation's `interface` field names them by role.
- P7: no probes and no update strategy beyond the StatefulSet default
  (RollingUpdate): an upgrade restarts the dataplane. Options 5, 7.
- P8: a sub-interface with an inner `any` failed on an iavf VF with
  `VPPApiError -1`: NIC-specific, out of scope here, a DataplanePort
  qualification concern (todo item 6, the NIC matrix).

## Oracles and real equipment

A spike on the build host, 2026-11-03, torn down after:

- k3s v1.36.5+k3s1 (`rancher/k3s:v1.36.5-k3s1`) as a containerlab
  node with `--disable=traefik,servicelb,metrics-server
  --kubelet-arg=cpu-manager-policy=static --kubelet-arg=reserved-cpus=0-1
  --kubelet-arg=kube-reserved=cpu=1`; Ready in under a minute;
  allocatable showed `hugepages-1Gi: 32Gi, hugepages-2Mi: 1Gi` from the
  host's pools.
- k3s's bundled CNI binary carries no host-device; the rke2-multus
  chart v4.3.118 (Multus 4.3.1, `rancher/hardened-cni-plugins:v1.9.1`)
  installs host-device and macvlan into `/var/lib/rancher/k3s/data/cni`
  but **not** the NetworkAttachmentDefinition CRD: pods failed with
  "cannot find a network-attachment-definition" until the CRD from
  multus-cni v4.2.2's deployment manifest was applied. The lab and the
  install docs apply it; the UP chart cannot ship NADs before it exists.
- A pod with `cpu: 3`, requests equal limits: QoS Guaranteed,
  `Cpus_allowed_list: 2,12,14`. host-device moved the node's eth1 and
  eth2 in as `access0` and `core0` (the annotation's `interface`).
- Pod cgroup `hugetlb.2MB.max` and `.rsvd.max` 268435456 (the request),
  `hugetlb.1GB.max` 0; the container's own files read `max`.
- VPP at the pin, in that pod: `cpu { main-core 0 }` aborted
  (`pthread_setaffinity_np() on cpu 0 failed`); `cpu { relative
  main-core 0 workers 2 }` ran main on 2, workers on 12 and 14. Without
  a page size the buffer pool tried 1 GiB pages, got ENOMEM from the
  reservation limit, and fell back to normal pages; `buffers {
  page-size 2M }` failed ("unsupported page size (2048KB)"); `memory {
  default-hugepage-size 2M }` put 16808 buffers (2304 bytes each) on
  2 MiB pages, 39845888 bytes charged to the pod; 200000 buffers over
  the 256 MiB limit fell back to normal pages with a warning, no
  SIGBUS.
- `ip netns add` with the lab's capabilities: ok in the pod (k3s in
  docker runs pods unconfined), refused under docker-default AppArmor
  on the host, ok with AppArmor unconfined.
- Corrected at vbng #332 (ADR 0051): the four capabilities are not
  enough. containerlab runs every node privileged, which hid that
  linux-cp's taps open `/dev/net/tun` and `/dev/vhost-net`; in the pod
  the device cgroup refuses vhost-net even when mounted, so both come
  from a device plugin. Also from the suite: a UP pod created before
  Multus's DaemonSet has written its CNI configuration gets no
  attachments, so the install waits for Multus first; and the
  kubelet's default eviction and image GC thresholds evict every pod
  on a build host whose disk is above 85 percent, so the lab node sets
  its own.

## No-lock-in and resilience answers

- Second access protocol: nothing here names one; the charts carry no
  protocol knob.
- Second transport: ports are role names over host-device; DPDK, VFs
  and other attachments arrive with DataplanePort (todo item 6) as
  driver settings, not chart structure.
- Non-VPP UP: the UP chart sets the agent's `-dataplane` and its
  settings; hugepages and CPU pinning are values a non-VPP driver
  ignores or refuses.
- Hardcoded policy: none; every node-local value is a values key, and
  the CP's settings stay in the CP (ADR 0048).
- Resilience (rule 10): a UP pod is one member; nothing in the charts
  knows groups. A chart upgrade never replaces a running UP pod
  (OnDelete), so the ADR 0049 procedure (switch away, delete the pod,
  switch back) is the upgrade procedure; the mirror on hostPath keeps
  a restarted member forwarding without the CP; the CP's journal on a
  persistent volume keeps a CP pod restart hitless; configuration in
  the cluster API is what a second CP replica will read (ADR 0019).

## Exit

The note closes with ADR 0050 accepted and the implementation issues
it opens, each naming its rows:

- vbng #330: the cluster configuration store and the seed (HLM-5 to
  HLM-9),
- vbng #331: the driver's CPU and hugepage settings (HLM-13 to
  HLM-15, HLM-25),
- vbng #332: the charts and the k3s lab suite (HLM-1 to HLM-4, HLM-10
  to HLM-12, HLM-16 to HLM-24, HLM-26).

## Appendix: the UP pod's MPLS privilege

Written 2026-11-15 for vbng #404. The question, one sentence: how
does a UP container under the chart get to write
`/proc/sys/net/mpls/platform_labels` in the dataplane namespace its
entrypoint adds, so that it advertises `mpls` (ADR 0057 point 7) and
takes an `mpls-enabled` interface, without giving up what ADR 0050
point 10 and ADR 0051 won (no privileged flag, no device beyond the
ones asked for)? Ledger rows HLM-27 to HLM-29 are appended to the
Requirement ledger above (the ledger check reads that table alone),
every one `open` until the suite lands; this appendix is their
reasoning.

### Sources read

- ADR 0057 points 4 (the driver writes platform_labels to the kernel's
  maximum on the first `mpls_enabled` interface, a failed write refuses
  the interface by name, the entrypoint writes nothing), 7 (the
  capability is a writable platform_labels in the dataplane
  namespace) and 9 (the chart's two options, out of that issue); ADR
  0050 point 10 and ADR 0051 (four capabilities, AppArmor unconfined,
  never privileged, the namespace labelled for the Privileged
  standard, tun and vhost-net from a device plugin); ADR 0052 point 2
  (a DPDK port's vfio group from the SR-IOV device plugin, opened
  under IPC_LOCK).
- The code: internal/kernelnet `SetMplsPlatformLabels` and
  `MplsWritable` (the write and the probe, each on a locked thread
  inside the namespace through the container's /proc), internal/
  dataplane/vpp `reconcileMpls` and `mplsAvailable`,
  docker/up-entrypoint.sh (`ip netns add dataplane`), deploy/helm/
  osvbng-up/templates/daemonset.yaml (the pod's securityContext).
- Kubernetes v1.37 (specs/kubernetes): security-context-capabilities.md
  "Managing access to the /proc filesystem" (the runtime's masked and
  read-only paths, `/proc/sys` among the read-only ones; `procMount:
  Unmasked`; the note that Unmasked requires `spec.hostUsers: false`,
  "Kubernetes v1.12 to v1.29 did not enforce that requirement");
  pod-security-standards.md (Privileged Containers, /proc Mount Type
  and Sysctls under Baseline; Capabilities under Baseline, where the
  allowed additions stop at SYS_CHROOT and name neither NET_ADMIN nor
  SYS_ADMIN); user-namespaces.md (fetched 2026-11-15: the kernel and
  runtime requirements, "the capabilities granted to a pod in a user
  namespace are valid only in the namespace and void outside of it",
  the relaxed procMount validation under Baseline, the limitations);
  feature-gates-procmount-userns.md (ProcMountType and
  UserNamespacesSupport, both stable and locked on from v1.36);
  pod-security-admission-config.md ("Defaults applied when a mode
  label is not set").
- k3s (k3s-hardening-guide.md, fetched 2026-11-15): "By default, K3s
  does not include any pod security or network policies", the
  PodSecurity admission controller is enabled, and the guide's
  psa.yaml enforces restricted by default with kube-system and
  compliance-operator-system exempt.
- RKE2 (rke2-pod-security-standards.md and rke2-hardening-guide.md,
  fetched 2026-11-15): with `profile: cis` a PodSecurityConfiguration
  enforcing restricted cluster-wide, exempting kube-system,
  compliance-operator-system and tigera-operator; without a profile,
  privileged cluster-wide; `pod-security-admission-config-file`
  overrides either.
- Linux v6.8 (specs/linux/capability-checks.md, fetched 2026-11-15):
  net/sysctl_net.c `net_ctl_permissions` (a network namespace's sysctl
  is writable by a holder of CAP_NET_ADMIN over the user namespace that
  owns it: "Allow network administrator to have same access as root"),
  net/mpls/af_mpls.c (platform_labels, mode 0644, in the per-namespace
  table), mm/mlock.c and drivers/vfio/vfio_iommu_type1.c (every
  CAP_IPC_LOCK check is `capable()`, the initial user namespace);
  mpls-sysctl.md as before.

### What the measurements say

2026-11-15, Docker 27.5.1 on the lab host (kernel 6.8, `mpls_router`
loaded), the osvbng-up:local image run with the chart's exact
privileges (NET_ADMIN, SYS_ADMIN, IPC_LOCK, SYS_NICE, AppArmor
unconfined, no privileged flag). Docker and the kubelet's containerd
share runc and the OCI defaults the Kubernetes page lists, and
mountinfo in the container shows the same shape: `/proc/sys` is a
read-only bind of the container's own proc (`ro,nosuid,nodev,noexec`).

1. The pod today. `ip netns add dp`, then in that namespace `echo
   1048575 > /proc/sys/net/mpls/platform_labels`: "Read-only file
   system". `MplsWritable` is false, the UP advertises no `mpls`, the
   CP refuses the interface by name. Exactly the issue.
2. A procfs of the container's own. `mount -t proc proc
   /run/osvbng/proc` succeeds under the same four capabilities (it is
   the mount `ip netns add` already makes, under the SYS_ADMIN the
   chart already grants), and in the dp namespace `echo 1048575 >
   /run/osvbng/proc/sys/net/mpls/platform_labels` succeeds and reads
   back 1048575. The container's `/proc/sys` stays as the runtime left
   it, read-only, and its own namespace's table still reads 0: the
   write reached the dataplane namespace's table alone, because
   `/proc/sys/net` is resolved by the opener's network namespace,
   which is why one mount anywhere serves the setns'd thread.
3. Unmasked. Docker's `--security-opt systempaths=unconfined` (the
   masks and read-only paths off, what `procMount: Unmasked` asks
   the kubelet for) makes the write through `/proc/sys` succeed.
4. Privileged. The write succeeds, and `/dev` holds 219 entries,
   every host device.

### The options against the standards

**Where the pod stands today.** By the Pod Security Standards' own
taxonomy the UP pod is already in the Privileged class: Baseline
allows no capability beyond SYS_CHROOT and forbids AppArmor
unconfined, and the UP adds NET_ADMIN and SYS_ADMIN. ADR 0050 point
10 therefore labels its namespace `enforce: privileged`. That label
is the whole admission requirement on every distribution in scope:
k3s as shipped runs PodSecurity with no configuration (every
namespace privileged); k3s hardened and RKE2 with `profile: cis`
enforce restricted by default, and the defaults "apply when a mode
label is not set", so a namespace labelled privileged is admitted
under both; RKE2 without a profile is privileged everywhere. Every
option below is admitted by the label the chart already requires;
none of them changes the requirement on the cluster.

**(a) `privileged: true` behind a `mpls` value.** One line in the
template. What it brings: every capability (SYS_MODULE, SYS_RAWIO,
SYS_PTRACE and the rest), every host device (measurement 4), `/sys`
read-write, seccomp off, the masks off. The device plugins still
work: their extended resources are still requested and scheduled,
and the runtime hands a privileged container the whole of `/dev`
anyway, so tun, vhost-net and the vfio group arrive twice over. What
it costs: ADR 0051's gain ("a UP pod cannot reach host devices beyond
the two it asked for") is lost on every MPLS member, which is every
provider edge; the chart carries two privilege shapes and an operator
chooses one per release; ADR 0050 rejected the flag as "nothing
gained", and this would be the first thing it gained, one sysctl.

**(b) `procMount: Unmasked`.** The ProcMountType gate is stable and
locked on from v1.36, so no cluster flag. But since v1.30 the API
server requires `spec.hostUsers: false` with it: the UP would become a
user-namespaced pod. The doc's own words: the pod's capabilities "are
valid only in the namespace and void outside of it", SYS_ADMIN "is
limited to the pod's user namespace". What that does to the UP, from
the kernel sources: `can_do_mlock`, `do_mlock`, `mlockall` and
vfio's `lock_cap` test `capable(CAP_IPC_LOCK)`, the initial user
namespace, so a user-namespaced UP has no IPC_LOCK for VPP's locking
or for vfio's DMA pinning and falls back to RLIMIT_MEMLOCK, which the
DPDK path of ADR 0052 was never sized against. The node needs Linux
6.3 and containerd 2.0 with idmap mounts on every filesystem the pod
mounts (the mirror's hostPath is covered by the doc; the hugepage
emptyDir is not mentioned). Whether NET_ADMIN in the pod's user
namespace administers the pod's network namespace, which the runtime
creates and Multus fills from the host, the doc does not say and
nothing here measured. Each of those is a research note and a lab
run of its own before the option could be chosen; it is the heaviest
answer to the lightest question.

**(c) The driver's own procfs.** Measurement 2: under the privileges
the chart already grants, the driver mounts a procfs of its own at a
private path, once per container, and makes its sysctl write and its
writable probe through it, in the dataplane namespace as today.
Nothing in the chart changes, nothing is added to the pod, the
container's `/proc/sys` stays read-only, and the write is the same
one the lab's privileged container and a bare-metal UP make. The
kernel's rule for that write is `net_ctl_permissions`: CAP_NET_ADMIN
over the user namespace that owns the network namespace, which the
pod holds for a namespace it created itself; the table is the
dataplane namespace's and the node's is untouched. The runtime's
read-only `/proc/sys` is a blanket over an unprivileged container's
view of its own proc, applied without regard to which sysctl is
written; it is not a boundary against a container holding SYS_ADMIN
in the initial user namespace, which the UP must hold for `ip netns
add` whatever else is decided. Stated plainly so nobody reads it as
an exploit: the UP does not escape anything, it writes a sysctl of
its own namespace through a mount it is allowed to make. On a runtime
whose mounts are locked (a user-namespaced pod, a sandboxed runtime)
the fresh procfs keeps the masks, the probe answers false and ADR
0057's refusal by name stands. Cost: one mount and a path constant in
internal/kernelnet, with a unit test on a host that can mount.
Nothing for the operator to choose, which is the point: a UP under
the chart is a provider edge the day its interface says `mpls-enabled`.

**Rejected on the way.** `securityContext.sysctls` with
`net.mpls.platform_labels`: it reaches the pod's own network
namespace, not the dataplane one, and the name is outside the safe
set, so the kubelet would also need `--allowed-unsafe-sysctls`.
Writing it from the entrypoint: ADR 0057 point 4 rejected it, the
driver owns the write and the refusal. Making the pod's own namespace
the dataplane namespace: ADR 0038 point 2's separation.

### Recommendation

(c). It is the fewest moving parts (rule 1), it adds no privilege and
no value to the chart, it holds under k3s shipped and hardened and
RKE2 with and without `profile: cis` with the label the chart already
requires (HLM-28), it leaves the device plugins and IPC_LOCK exactly
as ADR 0051 and 0052 built them (HLM-29), and the k3s suite proves the
pod advertises `mpls` and takes the interface (HLM-27). (a) is the
fallback if Brandon wants the write path to be visible in the pod
spec rather than in the driver: then the value defaults off and the
k3s suite runs it on. (b) is not recommended at any point: it trades
one sysctl for a user namespace the UP's whole privilege model would
have to be re-measured against.

### No-lock-in and resilience answers

- Second access protocol: none named; the label table is per
  namespace, not per protocol.
- Second transport: SR-MPLS and pseudowire headends share the same
  table and the same write; nothing here is LDP's or L3VPN's.
- Non-VPP UP: the write belongs to the kernel side of the driver
  (internal/kernelnet), which any driver with a kernel mirror reuses;
  a UP without one advertises no `mpls` and nothing changes.
- Hardcoded policy: none; the value written is the kernel's maximum
  (ADR 0057 point 4, nothing to choose below it), and no chart value
  is added.
- Resilience (rule 10): the capability is per member and the CP's
  gate is per member (ADR 0057 point 7); a group whose members differ
  in it is refused at the interface, before any switchover; a member
  replaced by the kubelet comes back with the same answer because the
  mount and the write are redone on every dataplane life.

### Exit

- The ADR 0057 amendment recording the decision (replacing point 9's
  "two options").
- internal/kernelnet: the private procfs, the write and the probe
  through it; `make ci` clean.
- tests/21-k3s-install: a case asserting the UP pod advertises `mpls`
  and a core interface with `mpls-enabled` is accepted and enabled in
  VPP, the pod still without a privileged flag (HLM-27, HLM-28,
  HLM-29 done with it).
