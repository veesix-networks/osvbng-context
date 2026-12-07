# Feature gates: ProcMountType and UserNamespacesSupport

- Source: https://kubernetes.io/docs/reference/command-line-tools-reference/feature-gates/
- Fetched: 2026-11-15
- Describes: Kubernetes v1.37 (kubernetes/website main), the two gate pages whole
- Converted from the upstream markdown source. Read for vbng #404: both gates are stable and locked on from v1.36, the release the k3s lab runs.

---

## ProcMountType

---
title: ProcMountType
content_type: feature_gate
_build:
  list: never
  render: false

stages:
  - stage: alpha
    defaultValue: false
    fromVersion: "1.12"
    toVersion: "1.30"
  - stage: beta
    defaultValue: false
    fromVersion: "1.31"
    toVersion: "1.32"
  - stage: beta
    defaultValue: true
    fromVersion: "1.33"
    toVersion: "1.35"
  - stage: stable
    defaultValue: true
    locked: true
    fromVersion: "1.36"

---
Enables control over the type proc mounts for containers
by setting the `procMount` field of a Pod's `securityContext`.

## UserNamespacesSupport

---
title: UserNamespacesSupport
content_type: feature_gate
_build:
  list: never
  render: false

stages:
  - stage: alpha
    defaultValue: false
    fromVersion: "1.28"
    toVersion: "1.29"
  - stage: beta
    defaultValue: false
    fromVersion: "1.30"
    toVersion: "1.32"
  - stage: beta
    defaultValue: true
    fromVersion: "1.33"
    toVersion: "1.35"
  - stage: stable
    locked: true
    defaultValue: true
    fromVersion: "1.36"

---
Enable user namespace support for Pods.
