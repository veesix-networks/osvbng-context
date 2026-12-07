# Reference repositories (local clones, never committed)

Fixed with Brandon 2026-08-08. External codebases we study live as
local clones under `refs/` (gitignored) or as existing siblings in
`~/osvbng-dev/`; this file is the central index. `scripts/fetch-refs.sh`
clones anything missing.

**No-copy rule, non-negotiable:** reference repos are STUDY ONLY.
Never copy code, comments or distinctive structure from a reference
into this tree, whatever its license, so the tree's provenance stays
trivial. Read, understand, design fresh. The porting rule of ADR 0085
covers osvbng v0 only and does not extend to these.

## Index

| Repo | Where | License | Why we study it |
| --- | --- | --- | --- |
| vyos-1x | `refs/vyos-1x` (also `~/osvbng-dev/vyos-1x`) | GPL/LGPL | The southbound abstraction counter-example to v0: a declarative config model (interface-definitions XML) that never speaks backend vocabulary, conf_mode verify/generate scripts, per-type ifconfig classes owning ALL OS specifics. v0's southbound leaked VPP terms until VPP was irreplaceable; VyOS shows the discipline that prevents it. |
| vyos-vpp-patches | `~/osvbng-dev/vyos-vpp-patches` | per VPP | How VyOS makes VPP OPTIONAL: VPP as an accelerator under an unchanged system via linux-cp mirror taps plus linux-nl netlink sync; the kernel stays source of truth and the config model never learns VPP exists. Borrow for the CORE plane only (our kernel_mirror + per-UP FRR is this shape). Do NOT borrow for the subscriber plane: 50k sessions with QoS/NAT/AC state have no kernel representation to mirror and netlink cannot carry storm churn; that is why the TR-459 SCi programs the UP directly. osvbng runs both strategies side by side, split exactly at the contract's no-route-entities line. |
| frr | `refs/frr` (also `~/osvbng-dev/frr`) | GPL | Routing integration surface: daemon config semantics, vtysh behavior, northbound YANG work; informs the per-UP FRR orchestration. |
| vpp | `refs/vpp` | Apache-2.0 | The dataplane itself: feature arcs, punt infra, bihash, upstream plugin idioms (pppoe, nat44-ed, det44 namespaces per ADR 0005); Apache-licensed, but the study-only rule still applies to keep provenance trivial. |
| bngblaster | `refs/bngblaster` (also `~/osvbng-dev/bngblaster`) | BSD | The traffic oracle: protocol behaviors it exercises define what our robot suites can assert. |
| accel-ppp-ng | `~/osvbng-dev/accel-ppp-ng` | GPL | Mature BNG protocol state machines (PPP FSM edge cases, IPoE liveness); behavioral reference for frontend design, strictly study-only. |
| freeradius-server | `refs/freeradius-server` (release_3_2_7, the lab image's version) | GPL | The RADIUS oracle: how the server verifies the Request, Response and Message-Authenticator, detects duplicates, handles Acct-Delay-Time, and what the files, pap and chap modules need; read for research/radius.md, cited by file and line, never copied. |
| accel-ppp | `refs/accel-ppp` (the upstream of accel-ppp-ng) | GPL | The second RADIUS client implementation we compare defaults with: retransmit, server failover and fail-time, interim jitter, the stop retry and the terminate cause map (research/radius.md). |
| cilium | `refs/cilium` (pkg/bgp only matters) | Apache-2.0 | Intent-in-Kubernetes with an agent-side reconcile loop: coalescing signal, backoff, priority-ordered reconcilers. The shape ADR 0019 adopts for CP config realization, minus its last-applied diffs (`config-model-prior-art.md`). |

Add a row when a new reference earns study; keep pins in
fetch-refs.sh when exact-version reading matters (VPP pinned to the
dataplane target version).

## What NOT to do

- Do not commit any reference clone or vendored snippet into this
  repo.
- Do not cite reference code as authority in ADRs; cite standards and
  our own measurements. References inform, specs govern (foundational
  rule 3).
