# ADR 0050 - Two Helm charts, configuration generations as Secrets, and a UP pod that never restarts its dataplane behind the operator

- Status: Accepted (2026-11-03, Brandon, grilled in three rounds of
  eleven questions on research/helm-chart.md; every recommendation
  taken); point 10's "the four capabilities suffice" superseded by ADR
  0051 (tun and vhost-net from a device plugin); point 9's "optional
  while ports are af_packet" amended by ADR 0052 point 8 (hugepages
  mandatory with a DPDK port); point 8's "the agent pinned to the main
  core" amended by ADR 0102 (the agent moves to the CPUs VPP leaves
  spare)
- Date: 2026-11-03
- Deciders: Brandon

## Context

The phase 1 exit is a greenfield ISP running IPoE subscribers on one
node from a Helm install (design/phase1-ipoe-plan.md), and there is no
chart. The CP keeps its configuration generations as files under its
data directory; the UP's node-local settings are a containerlab node's
environment; nothing states what the UP pod needs from the node or how
the kubelet's restarts keep ADR 0022 (an agent restart keeps VPP) and
ADR 0049 (only the operator restarts the dataplane).

research/helm-chart.md (HLM-1 to HLM-26) read the Kubernetes, Helm,
Multus, host-device, k3s and RKE2 documentation into
research/specs/kubernetes/, VPP's CPU and buffer code at the pin, v0's
CPU layout and osvbng PR #44 (read for its findings), and ran a k3s
node in containerlab with the UP image. What it found that binds the
design:

- ADR 0019's one object holding the tree and its history does not
  fit: a lab tree is 16 KB, the API's request limit is 1.5 MiB, and 50
  retained generations of a production tree exceed it many times. The
  tree also carries RADIUS shared secrets, and the distributions'
  encryption at rest (RKE2 by default, k3s with one flag) covers
  Secrets only.
- VPP's absolute `main-core 0` aborts in a pod whose cpuset is 2, 12,
  14; `cpu { relative ... }` places main and workers inside it.
- VPP's buffer pool takes the node's default hugepage size (1 GiB on
  the build host) and falls back to normal pages silently when the pod
  requested another size or too few; `memory { default-hugepage-size }`
  fixes the size, and the pod's limit is readable only through the
  downward API (the container's hugetlb files read `max`).
- A liveness probe failure kills the container; a container's init
  dying kills every process in it, VPP included.
- The runtime's default AppArmor profile refuses the mount `ip netns
  add` needs; the lab's four capabilities suffice unconfined.
- rke2-multus installs host-device but not the NetworkAttachmentDefinition
  CRD.

## Decision

**osvbng installs as two charts, `osvbng-cp` and `osvbng-up`. The CP
persists each configuration generation as one Secret through a minimal
in-tree API client, seeded once from the values. The UP runs as a
DaemonSet with OnDelete updates, one container holding the agent, VPP
and FRR, no probes, exact capabilities, and VPP placed and sized
inside what the kubelet granted.**

1. **Charts** (HLM-1 to HLM-4). `osvbng-cp` installs the CP (a
   StatefulSet of one with the journal on a volume claim, HLM-10), its
   Redis (a Deployment and Service, no persistence, HLM-11), the
   Services for SCi, CPRi and, when TLS is configured, gNMI, and the
   store's Role. `osvbng-up` installs one UP per release. FRR stays in
   the UP container (ADR 0038 point 2). Images by pinned tag from the
   registry the values name, IfNotPresent; both charts publish as OCI
   artifacts (ADR 0008). The UP chart passes driver settings, never a
   startup.conf (ADR 0015). A one-node install is two `helm install`
   lines; no umbrella.
2. **The store** (HLM-5, HLM-6, HLM-8, HLM-9). Each generation is one
   Secret of type `veesix.net/config-generation`, named
   `<instance>-gen-<number>`, labelled with the instance, its data the
   gzipped `Record` (persist.go). Save creates it, Confirm patches the
   unconfirmed flag, Load lists by label, retention deletes the oldest
   beyond the count (default 50, a values key). A generation whose
   Secret would exceed 1 MiB fails its commit naming the size. The
   CP's Role in its own namespace: create, get, list, patch and delete
   on secrets, nothing else and nothing cluster-wide; the namespace is
   dedicated to the CP. This supersedes ADR 0019's persistence point on
   the kind (Secret, not a custom resource) and the shape (one object
   per generation, not one per instance); the CP chart ships no CRD.
3. **The client** (HLM-5). A minimal client in the store's package:
   the in-cluster token, re-read on every request because projected
   tokens rotate, the CA and namespace files, five REST calls over
   net/http. No client-go.
4. **Seed and selection** (HLM-7). `-config-store file|kubernetes`
   selects the store; file stays the default for the compose rig and
   the containerlab suites. `-config-seed <file>` names a JSON_IETF
   tree, mounted from a Secret the chart renders from the values; the
   CP commits it as generation 1 (principal `bootstrap`) only when the
   store holds no generation, and ignores it after. gNMI is the one
   writer from then on.
5. **The UP workload** (HLM-19, HLM-22, HLM-23). A DaemonSet per
   release with `updateStrategy: OnDelete`, scheduled by the node label
   `osvbng.veesix.net/user-plane: <logical-up>`; the node id is
   `spec.nodeName` from the downward API, the logical UP a value. A
   chart upgrade changes the template and the running pod keeps
   forwarding until the operator deletes it; upgrading a member is ADR
   0049's procedure with the pod deletion as the restart. The mirror is
   a hostPath, `/var/lib/osvbng-up/<logical-up>`: it survives the pod and
   dies with the node.
6. **One container** (HLM-18, HLM-20, HLM-21). The UP pod has one
   container as the lab image does: tini, the entrypoint's loop
   supervising the agent, VPP launched by the driver, FRR under
   watchfrr. An agent crash is respawned inside the container and VPP
   and FRR keep running; a container restart restarts all three. ADR
   0048 point 9 and ADR 0049 hold unchanged. This replaces ADR 0015's
   "the kubelet supervises the VPP container" and ADR 0022 point 2's
   "the kubelet in production" with the entrypoint, under Kubernetes
   as in the lab.
7. **Probes** (HLM-19). None on the UP: a liveness failure would kill
   VPP, and readiness gates no traffic to a UP. The CP has a TCP
   readiness probe on its SCi port and no liveness probe.
8. **CPU** (HLM-12, HLM-13, HLM-25). The UP pod is Guaranteed with an
   integer CPU count, for the static CPU manager's exclusive cpuset.
   The driver always renders `cpu { relative main-core N ... }`, so
   main-core (the node-local flag, ADR 0048 point 1) is an index into
   the affinity, identical to today on bare metal and in the labs. The
   entrypoint starts FRR and the agent pinned to the main core and
   passes the cpuset it read first to the driver, which launches VPP
   over it.
9. **Hugepages** (HLM-14, HLM-15). Optional while ports are af_packet.
   When the values request them, the chart sets the resource request
   equal to the limit with an emptyDir of medium HugePages, and passes
   two driver settings: `hugepage-size`, rendered as `memory {
   default-hugepage-size }`, and `hugepages`, the budget from the
   downward API's `limits.hugepages-<size>`. The driver refuses a
   DataplaneLaunch whose buffer pool (packet buffers times the buffer
   size, rounded up to pages) exceeds the budget, by name, as it
   refuses workers beyond the affinity (ADR 0048 point 6).
10. **Privileges** (HLM-17). The UP container adds NET_ADMIN,
    SYS_ADMIN, IPC_LOCK and SYS_NICE, runs with `appArmorProfile:
    Unconfined`, never `privileged`, in a namespace labelled
    `pod-security.kubernetes.io/enforce: privileged`. The CP and Redis
    meet Restricted. DPDK's vfio devices arrive through the SR-IOV
    device plugin with DataplanePort (todo item 6), not privilege.
11. **Ports** (HLM-16). Each port in the values is one host-device
    NetworkAttachmentDefinition and one entry of the pod's networks
    annotation whose `interface` is the port's role name, so the
    driver's host-ports map a role to itself and the node's device name
    stays in the release values (rule 5). Multus and its NAD CRD are a
    node prerequisite the install documentation scripts.
12. **gNMI** (HLM-24). By default the listener stays on loopback in
    plaintext, reached with `kubectl exec ... osvbng`. With
    `gnmi.tls.secretName` and `gnmi.usersSecretName` set it listens on
    the pod address with TLS behind a Service.
13. **The lab** (HLM-26). k3s (rancher/k3s v1.36) as a containerlab
    node with the static CPU manager, linked to the subscribers and core
    nodes as tests/01 is, images imported with `ctr images import`,
    Multus by the rke2-multus HelmChart plus the NAD CRD, both charts
    installed from the tree, the configuration through the seed, and a
    Robot suite asserting tests/01's cases.

## Consequences

- Three implementation issues, in order: vbng #330, the cluster store
  and seed (HLM-5 to HLM-9); vbng #331, the driver's relative CPU,
  housekeeping pin, hugepage size and budget (HLM-13 to HLM-15,
  HLM-25); vbng #332, the charts and the k3s suite (the remaining
  rows). The phase 1 exit is claimable
  when the third merges.
- RADIUS secrets at rest are as safe as the cluster's Secrets: the
  install documentation turns on k3s's `--secrets-encryption`; RKE2
  does it by default.
- The CP can read every Secret in its namespace; the namespace holds
  the CP's own only.
- `helm upgrade` of a UP is staged until the operator deletes the pod;
  a forgotten pod runs the old image. `kubectl get pods` and the
  DaemonSet's updated count show it.
- An OOM kill or node reboot restarts the dataplane like a VPP crash
  does; the mirror brings it back with or without the CP.
- The lab gains a k3s image and the Multus images; the hosted CI
  gains `helm lint` with a prebuilt binary, nothing heavier.
- ADR 0015, ADR 0019 and ADR 0022 carry a status line naming the
  points this ADR replaces.

## Alternatives considered

- **One chart with toggles, or an umbrella:** every UP site carries
  the CP, or a third artifact for one deployment shape.
- **A ConfigGeneration custom resource:** plaintext in etcd unless the
  operator replaces the distribution's encryption configuration, and a
  CRD Helm never upgrades.
- **The tree in a custom resource, secrets in a Secret:** both costs
  and a split write.
- **client-go:** about forty modules for five calls.
- **Values as desired state on every upgrade:** a second writer beside
  gNMI and an upgrade that reconfigures the network.
- **A StatefulSet or Deployment for the UP:** a Deployment restarts
  the dataplane on every upgrade; a StatefulSet works but a per-node
  NIC owner is what a DaemonSet is for.
- **VPP in its own container:** VPP before the first SyncEnd, the
  restart action through a shared PID namespace, the capability false.
- **A liveness probe on either:** on the UP it is the silent
  dataplane restart; on the CP it masks a hang.
- **CFS alone for the agent and FRR:** the punt relay and FRR on a
  polling worker core.
- **Accept VPP's fallback to normal pages:** a silent change of what
  the operator sized.
- **`privileged: true`:** every device and capability, nothing gained.
- **emptyDir for the mirror:** a pod replaced during a CP outage
  forwards nothing.
- **gNMI TLS required at install:** a heavier first install for a
  listener nobody may need on day one.
- **kind or a VM for the lab:** not the reference distribution, or
  minutes per boot and no containerlab links.
