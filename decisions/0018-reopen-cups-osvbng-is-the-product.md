# ADR 0018 - Reopen the CUPS direction; osvbng is the product again

- Status: Accepted
- Date: 2026-10-16
- Deciders: Brandon
- Supersedes: 0017

## Context

ADR 0017 (2026-08-16) stopped osvbng because one person's effort was split
across two codebases and osvbng's distance to production parity was years
wide. osvbng v0 carried the product and the osvbng concepts moved into its
queue as design items.

Two months on, four requirements are pulling that osvbng v0 cannot meet
in its monolithic shape without becoming osvbng by another name:

1. The control plane and the user plane must scale independently.
2. A management plane that a central controller can drive across many
   instances, so a fleet of BNGs is operated from one place.
3. VPP plugins generic enough to stand apart from one control plane's
   internals.
4. AAA, IPAM, DHCP and PPPoE built as BNG functions to their RFCs,
   not as a generic DHCP server or PPPoE server with a BNG bolted on.

osvbng already holds the architecture for 1 and 3: CP and UP as separate
artifacts over the SCi (ADR 0003, ADR 0010), the journal session store
(ADR 0011), the dataplane driver boundary (ADR 0014, ADR 0015), the
component bus (ADR 0016) and the identity rule (foundational rule 5).
It holds the discipline for 4: rule 3, the RFC corpus under
`research/specs/`, and the admission pipeline design that keeps
protocol frontends out of the subscriber-generic core. Requirement 2
was decided in direction only (ADR 0006) and nothing was built.

osvbng v0's config tree, southbound and HA assume one process and one
VPP. The HA and identity lessons recorded in rule 5 show what
retrofitting separation costs after the fact.

## Decision

**osvbng resumes as the product line. ADR 0017 is superseded. The CUPS
separation is pursued to completion, with the management plane pulled
forward to the front of the plan.**

Scope changes relative to the 2026-08 plan:

- **An instance is one CP managing its UPs over the SCi.** A CP may run
  as several replicas (ADR 0016); that is still one instance. The
  central controller is a fleet layer above instances that speaks the
  management plane (ADR 0019) and never the SCi. The single-node
  colocated deployment of ADR 0003 is one instance whose CP manages
  one UP.
- **The management plane is M1-critical, not later.** The config
  datastore, schema assembly and reconcile model (ADR 0019) are built
  before protocol breadth, because every component built afterwards
  owns its YANG module, verifier and reconcilers from day one. Bolting
  a config model onto finished components is the cost osvbng v0 paid.
- **Protocol functions are BNG functions.** DHCPv4/v6, PPPoE, AAA and
  IPAM are frontends and providers of the admission pipeline
  (`design/cp-admission-pipeline.md`), never standalone servers. The
  first-pass dhcpv4 package is re-based on rfc2131, rfc2132 and
  rfc3046 during the component re-cast, option 82 and the parameter
  request list included.
- **Plugins stay generic by contract.** The driver (ADR 0014) is the
  only consumer of VPP plugin APIs, and plugin APIs are shaped by the
  contract entities, not by the CP's internals. osvbng-vpp's plugins
  are the import source per the ADR 0005 rename map; each import
  passes the `research/vpp-dataplane-performance.md` review bar.
- **osvbng v0 is the behavioral oracle again.** The porting discipline
  direction is restored: v0 informs osvbng, nothing flows from this
  tree into osvbng. This repo's `todo.md` is the
  working queue; the osvbng-context items that carried osvbng concepts
  are no longer the tracking point.

## Consequences

- Effort concentrates on osvbng; osvbng v0 moves to maintenance.
- The M0 leftovers are finished first, because everything after stands
  on them: lab verification of the L2-ignorant refactor and the
  static attachment circuit forwarding assertion.
- The standalone-CGNAT and multi-UP theses return to the plan at M3.
- The parity gap recorded in ADR 0017 is still true. The mitigation is
  unchanged: osvbng v0's robot and bngblaster suites are the yardstick,
  and a milestone is done when the ported suites pass.
- `context/todo.md` is rewritten against this order in the same change.

## Alternatives considered

- **Evolve osvbng v0 in place toward CUPS:** rejected. Its config tree,
  southbound signatures and HA assume one process and one VPP; the
  separation would be a rewrite inside that tree.
- **Keep both codebases moving:** rejected for the reason ADR 0017
  gave; the split effort was visible in both repos' pace.
- **Stay wound down and buy or integrate a management layer later:**
  rejected. Requirement 2 is a property of how components are built,
  not a product to add afterwards.
