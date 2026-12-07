# ADR 0008 - Distribution of the Kubernetes packaging: Helm charts and images from an OCI registry

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

Where osvbng is deployed on Kubernetes (ADR 0086), operators run GitOps
on both planes. Distribution has to respect the up-node-lifecycle
rule that UP nodes are cattle whose network personality never lives
in Git, and it must never become something a running network depends
on.

## Decision

**The Kubernetes packaging ships as Helm charts (CP and UP) pulling
images from an OCI registry.**

- **Where they are published** (Brandon, 2026-12-05). Releases go to
  the two places osvbng already uses: Docker Hub under the name
  `veesixnetworks/osvbng`, so an existing pull keeps working and moves
  to the new release by its tag, and ghcr.io under the project's
  organisation, where the Helm charts are published as OCI artifacts.
- **What is not decided: the release packaging.** There are two
  programs and two images today, the control plane's and the user
  plane's, and one existing image name. Whether a single box gets one
  combined image or package beside the separate ones, how the
  binaries are published outside containers (packages, archives), and
  which image carries the existing name are settled together, in
  their own session before publication (ADR 0086 records that an
  install path without Kubernetes is not written).

- Plugin images (ADR 0007) are published the same way, so the plugin
  catalog needs no separate machinery.
- GitOps on both planes is the expected operator workflow: the CP
  estate config and chart values in the operator's repo; the UP side
  is lightweight infra GitOps (chart version, node bootstrap, additive
  plugin apps) and never network personality, which stays in the CP
  (up-node-lifecycle doc).
- **The product is purely operator-hosted.** CP and UP both run inside
  the operator's network, on their metal or their cloud. There is no
  SaaS component, no cloud control plane, and no phone-home from inside
  the deployment. The only infrastructure the project hosts is the
  registry the charts and images are published to, and it is touched
  only at pull, install and upgrade time; no agent reports anything
  outward.
- **Runtime never depends on registry reachability.** Images are
  pinned and pulled IfNotPresent; a running dataplane keeps forwarding
  and a running CP keeps serving if the registry is unreachable or no
  longer exists. There is no runtime kill-switch. Consequence: an
  air-gapped delivery path (chart plus image bundle) is a packaging
  variant, not a special product.

## Consequences

- Charts are a product surface: values schemas, upgrade notes and
  version compatibility (chart vs image vs contract) need the same
  discipline as APIs.
- Air-gapped operators are first-class by construction.
- The charts' values name the registry (ADR 0050), so a mirror needs
  no chart change.

## Alternatives considered

- **A third-party distribution platform:** buys the same outcome with
  a dependency and a bill; a registry is enough.
