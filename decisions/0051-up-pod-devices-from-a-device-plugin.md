# ADR 0051 - The UP pod gets tun and vhost-net from a device plugin, not from privilege

- Status: Accepted (2026-11-05, Brandon, through the question tool,
  the recommendation taken)
- Date: 2026-11-05
- Deciders: Brandon

## Context

ADR 0050 point 10 gave the UP container four capabilities (NET_ADMIN,
SYS_ADMIN, IPC_LOCK, SYS_NICE), AppArmor unconfined and no privileged
flag, "the four capabilities the lab proved". The lab never proved it:
containerlab runs every linux node privileged (`docker inspect` on a
lab node reads `Privileged: true`), so the containerlab UP always had
every host device.

The first UP pod on k3s (vbng #332) failed every core interface:
linux-cp's pair create builds a VPP tap, the kernel mirror FRR routes
over (ADR 0038 point 2), and the tap opens `/dev/net/tun` and
`/dev/vhost-net`. Neither exists in an unprivileged container. A
hostPath mount of the node's devices is not enough: the runtime's
device cgroup allows tun by default but refuses vhost-net, and opening
it fails with "Operation not permitted" (verified in the pod). CDI
devices named in pod annotations never reach containerd, because the
kubelet does not pass pod annotations to the container. A device that
is not in the runtime's default allowlist reaches an unprivileged pod
only through a device plugin (or DRA, which needs a driver too).

## Decision

**The UP pod requests one `devic.es/tun` and one `devic.es/vhost-net`
from squat's generic-device-plugin, a node prerequisite beside Multus,
and stays unprivileged with ADR 0050 point 10's four capabilities.**

1. The plugin (Apache-2.0) runs as a DaemonSet in kube-system,
   pinned by image tag (`docker.io/squat/generic-device-plugin:a11f990`,
   2026-10-19), advertising the two device paths with a count of 16
   each; the kubelet adds the devices to a pod that requests them.
   deploy/helm/prerequisites/device-plugin.yaml is the manifest the
   install documentation applies and the k3s suite loads.
2. The UP chart requests one of each in requests and limits. The
   resource names are a values key (`devices.tun`,
   `devices.vhostNet`), defaulting to the plugin's, so a site whose own
   device plugin advertises them under other names sets its names
   there.
3. The plugin itself runs without privilege: no capabilities,
   read-only root, the node's `/dev` and the kubelet's device-plugin
   directory as hostPaths.
4. The install documentation adds `modprobe tun vhost_net` to the node
   prerequisites.

This supersedes ADR 0050 point 10's claim that the four capabilities
suffice; the rest of point 10 (the capabilities, AppArmor unconfined,
the Privileged namespace label, the CP and Redis under Restricted)
stands.

## Consequences

- A third node prerequisite with its own version to track, a
  privileged-path component (it reads `/dev`) in kube-system.
- The UP stays without the privileged flag, so a UP pod cannot reach
  host devices beyond the two it asked for.
- The devices are scheduler-visible: a node without the plugin leaves
  the UP pending with a reason, not running and failing its mirror.
- The lab's containerlab nodes stay privileged; only the k3s suite
  (tests/21-k3s-install) exercises the unprivileged pod.

## Alternatives considered

- **`privileged: true` on the UP container:** no prerequisite, but
  every host device and capability in the pod; ADR 0050 rejected it
  as nothing gained, and the gain (two devices) is had without it.
- **hostPath mounts of the device nodes:** tun works, vhost-net is
  refused by the device cgroup.
- **CDI by pod annotation:** the kubelet does not pass pod annotations
  to the container's runtime request.
- **A device plugin of our own in the UP chart:** a second component
  to write and ship for what an existing plugin does.
