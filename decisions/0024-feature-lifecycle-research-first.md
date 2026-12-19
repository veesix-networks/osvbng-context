# ADR 0024 - Feature lifecycle: issues in, research before code, requirement ledgers, strict local runners

- Status: Accepted, point 6 amended by 0053 and by 0063 (the per-PR
  lab tier is gone: a PR merges on hosted CI plus the issue's own
  cases on the standing lab, every suite runs nightly and on release);
  point 1 amended by 0122 (an issue is the unit of work and its record)
- Date: 2026-10-16
- Deciders: Brandon
- Amends: 0001 (the "no GitHub-issue flow" clause)

## Context

Brandon, 2026-10-16: v0's DHCP server and proxy had many things
wrong because not enough time went into research before building;
PPPoE AC-Name handling and the PPP and HDLC framing differences
between bngblaster and xl2tpd were learned on the rig rather than
read beforehand. Features were built on the fly. osvbng must change how
it develops, not only what it develops: features arrive as GitHub
issues that an agent can pick up, every feature starts with a deep
research step, every decision that touches architecture, protocols
or the stack gets an ADR, and the test workflow runs locally on our
own runners and is strict about failure.

ADR 0001 ruled out a GitHub-issue spec flow for osvbng because the v0
spec-NNN workflow had rotted into filed-and-forgotten tickets. The
rot came from issues standing in for work, not from issues as the
intake. v0 since replaced spec-NNN with ADRs and purposeful comments
and kept a work-item issue template that leads with the problem;
that shape is carried here.

## Decision

**Every feature, fix and research task is a GitHub issue; no protocol
or stack feature starts without a research note and its requirement
ledger; the ledger is checked mechanically; the lab suites gate merges
on our own runners.**

1. **Issues are the intake.** Three templates: feature (problem,
   spec sections, v0 behavior and known defects, exit suite),
   research (the question, sources, what decision it feeds) and
   work item (v0's shape: problem, where, done when, verification,
   notes). An issue labeled `ready` is one an agent may pick up;
   Claude works one at a time and the PR closes it. An issue is
   never a substitute for fixing something found mid-build; that
   rule stands.
2. **Research before code, mandatory.** A note in `context/research/`
   from the template, written and reviewed before implementation,
   with: the spec text read from the corpus with sections named;
   every MUST and SHOULD enumerated into a requirement ledger with a
   stable id; the options the spec leaves open and the one chosen;
   v0's implementation and its audited defects; the behavior of the
   test oracles and of real equipment (bngblaster, xl2tpd, Linux
   clients, named CPE) where they differ; the five no-lock-in answers
   (rule 9) and the resilience contract (rule 10). A feature whose
   note is missing or thin does not start.
3. **ADRs as before**, written in the session that makes the decision
   (rule in CLAUDE.md). The research note is where those decisions
   surface; the ADR records them.
4. **Design docs at full depth.** Anything being built has a design
   doc that maps each ledger requirement to the code that implements
   it and the test that proves it. `make ledger-check` fails the
   build when a requirement marked done has no evidence, when the
   evidence names a Go test that does not exist, when a status is
   not one of the allowed values, or when an id is defined twice.
5. **Implementation PRs** cite spec sections per behavioral branch
   (rule 3) and name the ledger ids they close.
6. **Local runners, strict.** The lab suites run on self-hosted
   runners on our box, in v0's tiers (per-PR core set gated on
   approval, nightly full matrix, release qualification), and a green
   per-PR tier is required to merge. No suite is skipped without a
   recorded reason and an issue; a flaky suite is fixed or quarantined
   with an issue, never ignored. Hosted CI stays the thin smoke gate
   it is today (minutes policy).

## Consequences

- `.github/ISSUE_TEMPLATE/` gains the three forms;
  `context/research/0000-research-note-template.md` and
  `scripts/check-ledger.sh` land with this ADR; `make ci` runs the
  ledger check.
- Adoption order: the templates, rules and check now; the first
  issues are the phase 1 steps already planned; the self-hosted
  runner and the merge gate land with the first ported v0 suite
  (phase 1 step 2), copied from v0's integration and nightly
  workflows; the DHCPv4 note at step 3 is the first research note and
  sets the standard.
- Every protocol step gets slower to start and faster to finish. The
  research note is the cost; not relearning v0's DHCP on the rig is
  the return.
- Research notes are written for a public reader (ADR 0085).

## Alternatives considered

- **Keep building on the fly with ADRs only:** rejected by Brandon;
  ADRs record decisions but do not force the reading that precedes
  them.
- **A separate spec repository or tracker:** rejected; the research
  note lives beside the ADRs it feeds and the code it governs, and
  the index already exists.
- **Hosted CI running the suites:** rejected by the minutes policy and
  by the hardware the suites need.
