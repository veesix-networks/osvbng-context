# ADR 0001 - Fresh osvbng repository with in-repo design memory

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

osvbng v0 is a working monolithic BNG (Go control logic and VPP dataplane in
one deployment) licensed GPL-3.0-or-later with no CLA. osvbng targets TR-459
control and user plane separation, pluggable user planes and unbundled
services (standalone CGNAT and l2gw without BNG subscriber state). Two
process questions had to be settled before any design work:
where osvbng lives, and how design knowledge is recorded.

v0's process kept design memory in a sibling private repo (osvbng-context)
plus GitHub issues and spec-review documents. That split meant specs, fixes
and rationale lived outside the tree they described, and the flow (issue,
spec, review, implementation) added ceremony without making decisions easier
to find later. The authmesh repo's model (a `context/` folder in-repo with
numbered ADRs, design docs and research notes, indexed by one README) has
proven lighter and more durable.

## Decision

**osvbng starts as a fresh repository** (`veesix-networks/osvbng`, created as
osvbng-v2 and renamed by ADR 0009) rather than
evolving in the v0 tree. The CUPS architecture is a rewrite of the
deployment model even where module logic carries over, and a fresh tree
records the provenance of every ported file from its first commit. v0
remains the reference implementation and test oracle; code is ported
deliberately, module by module, after a per-file provenance check.

**Design memory lives in this repo under `context/`**, authmesh-style:
`research/` for exploration, `decisions/` for append-only numbered ADRs,
`design/` for living build docs, plus `ideas.md`, `questions.md` and
`todo.md`. No separate context repo, no GitHub-issue spec pipeline, no
external spec review. `context/README.md` is the index and is updated in the
same change as any new ADR or design doc.

## Consequences

- Licensing and headers are set from day one instead of untangled later;
  the authorship of a ported v0 file is recorded by the provenance rule
  (ADR 0085).
- Design rationale travels with the code in one clone, survives contributor
  churn and is reviewable in the same PR as the change it explains.
- Porting v0 modules costs more than forking wholesale; accepted, because a
  fork would inherit v0's monolith assumptions.
- Nothing ships from this repo until the build-system and repo-topology ADRs
  land; v0 keeps shipping meanwhile.

## Alternatives considered

- **Strangler inside the v0 tree:** right for an evolution of the monolith,
  wrong for a rewrite of the deployment model carried out inside it.
- **Keep osvbng-context as a sibling repo:** proven awkward; rationale
  detached from code, easy to forget, invisible to future contributors.
- **GitHub issues and spec review as the design record:** discussion threads
  are where rationale goes to die; ADRs are greppable, versioned and final.
