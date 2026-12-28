# ADR 0141 - A release cycle's result stands until what it tested changes

- Status: Accepted (Brandon, 2026-12-28)
- Date: 2026-12-28
- Deciders: Brandon

## Context

The release cycle (ADR 0063 point 5, ADR 0116) is every lab suite, the
coverage ratchet, each NIC's suites, the acceptance suite and the load
leg, about eight hours on the two lab nodes. Its results are commit
statuses on the Release PR's last commit, and a commit that reaches
main after the cycle started voids all of them (osvbng CLAUDE.md,
feature lifecycle point 6).

That rule is right for a change to the product and costs a whole cycle
for a change to one suite. The 1.2.0 cycle ran six times. The failures
of its fourth and fifth runs were each a suite's or the rig's own
(osvbng #997, #999, #1001, #1004): a fix of a few lines to one file
under `tests/`, proven on a node in minutes, then eight hours to have
the other 77 suites and four hardware legs say again what they had
already said about code that had not changed. A failed suite also
skipped the coverage ratchet, so the one check no run had passed stayed
unread for three runs (osvbng #1007).

What a suite's result says is "this product, driven by this suite,
passed". It stays true while neither changes.

## Decision

**A suite's or a leg's result belongs to what it ran, not to a commit:
the product's tree and the test's own files. It stands until one of
them changes, and the gate is green when every suite and leg has a
passing result for the release's tree.**

1. **Two digests name a result.** The product digest is the git tree
   of the release's commit with `tests/`, `docs/`, `release-notes/`,
   `context` and the Markdown files left out: what the images, the
   packages and the binaries are built from, the submodule pins of
   `vpp` and `frr` included. The suite digest is the suite's own
   directory, every directory under `tests/` it names with
   `${CURDIR}/../`, and the shared files every suite loads
   (`tests/*.robot`, `tests/lib/`, `tests/rf-run.sh`).
2. **Results are records, kept in the repository.** A run writes one
   record a suite: both digests, the verdict, the run. They live on a
   branch of their own, written by the lab and hardware workflows and
   by nothing else. A status on a commit is derived from them and is
   no longer the record.
3. **`make release-cycle` runs what has no passing record.** For the
   Release PR's commit it computes the digests, lists the suites and
   legs with no passing record for them, and dispatches those alone.
   The first cycle of a release runs everything, as now. After a fix
   to one suite it runs that suite.
4. **A change to the product voids everything, as now.** The product
   digest is in every record, so a `fix` or a `feat` that reaches main
   leaves no record that matches and the next cycle is whole. A change
   to a shared test file voids every suite that loads it.
5. **The coverage ratchet reads the profiles of the records.** A
   suite's lab profile is kept with its record for as long as the
   record stands. The ratchet runs when every suite has a passing
   record for the product digest and merges those profiles, whichever
   run made each.
6. **The gate does not change its question.** `release-gate` is green
   when the lab suites, the ratchet, both NICs, the acceptance and the
   load each pass for the commit to be released. Only how it learns
   that changes.

## Consequences

- A fix to one suite is proven and the gate updated in the time that
  suite takes. The cycle shows every failure of a run at once and
  each is cleared alone.
- A result can be older than the commit it vouches for. That is sound
  only while the digests are complete: a file that reaches the product
  or a suite and is in neither digest is a result that stands when it
  should not. `scripts/` and `Makefile` are in the product digest for
  that reason, and a unit test holds the suite digest to the paths a
  suite reads.
- The suites no longer run in one order on one freshly built host in
  every cycle. A suite that passes only after another has run was
  always a defect; it now shows as one.
- Work: the digest and the records (a script and its test), the
  workflows' writing of them, `release-cycle.sh` and
  `release-gate.sh` reading them, the profiles' keeping. About two
  days.
- The hardware legs and the load leg keep their length. They run once
  for a product digest, not once for every fix to a lab suite.

## Alternatives considered

- **Rerun failed suites on the same commit only:** helps when the fix
  is to the host and not to a file. Every fix of the 1.2.0 cycle was a
  commit.
- **Mark test-only commits as not voiding the cycle, by commit type:**
  the type is the author's claim. The digest is what the commit did.
- **Make the whole cycle fast enough not to matter:** sharing the lab
  leg over both nodes halves it (osvbng #1007) and is done as well.
  Four hours a fix is still four hours a fix.
