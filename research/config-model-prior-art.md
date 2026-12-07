# Configuration model prior art: Cilium BGP control plane

Studied 2026-10-16 for ADR 0019. Study only under the reference-repos
no-copy rule; Cilium is Apache-2.0 and the rule still applies to keep
provenance trivial.

## How Cilium BGP configures and reconciles (cilium/cilium, pkg/bgp)

- **Intent lives in Kubernetes objects** (cluster config, peer config,
  advertisements). The operator derives a per-node config object from
  them; the node agent only ever reads its own derived object. If the
  operator is down the agent keeps running on the last derived object.
- **The agent reconciles.** A manager owns one router instance per
  virtual router. A one-slot signal channel coalesces change events
  into a single pending run; the run retries with exponential backoff
  (100 ms, factor 1.2, ten steps). Instances are diffed into register,
  withdraw and reconcile sets before any reconciler runs.
- **Ordered reconcilers.** Each feature (neighbors, route policy, pod
  CIDRs, services, pools, interfaces) is a reconciler with a name and
  a priority; they run lowest first on every event, and a registry
  dedupes by name with the higher-priority one winning. Each returns
  errors that are joined, not fatal to the loop.
- **The diff is against last-applied metadata.** A reconciler keeps a
  per-instance map of what it applied and computes create, update and
  remove against that map, not against the live GoBGP state. Drift
  inside the router, or state lost across a restart of the router
  alone, is invisible until the metadata is rebuilt.

## What osvbng takes and what it rejects

Adopted: the coalescing signal, backoff with a cap, priority ordering
inside a component, joined errors, and intent persisted in a vanilla
Kubernetes object that every replica can read.

Rejected: last-applied caches as the diff basis. osvbng reconciles
against observed state, as the UP agent already does (PRs 43 and 47),
and adds a periodic resync so drift is repaired without a trigger.

Cilium has no datastore of its own and no standard northbound: the
Kubernetes API is both. A BNG needs transactional config with rollback
over gNMI and NETCONF (TR-459 section 5.3), operational-state YANG
trees, and a definition of converged that an operator can read. ADR
0019 takes the reconcile loop from here and supplies the rest: a
schema assembled from component-owned YANG modules, one
candidate-and-commit transaction behind every frontend, observed-state
diffs, and applied-generation reporting.
