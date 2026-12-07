# ADR 0092 - The tree is renamed osvbng, and the old code base is called v0

- Status: Accepted
- Date: 2026-12-07
- Deciders: Brandon

## Context

ADR 0085 point 5 named the published project osvbng and left the
rename of the module path, the binaries, the YANG modules and the
documents, with the words "v1" and "v2" for the two code bases, to a
session of its own before publication. Until it, two names sat in the
tree: vbng in paths, binaries and documents, osvbng in the copyright
line. ADR 0009 had chosen vbng while osvbng named the old code; ADR
0085 reversed that, since the new code is published into the osvbng
repositories and released as v1.0.0 with the old code on a `v0`
branch.

Left as it was, a published reader would meet three problems: a module
path and binaries that name a project which does not exist publicly,
"v1" meaning the old code beside a v1.0.0 release of the new one, and
"v2" for a code base that never carries that number.

The rename touches about 9,700 occurrences in about 1,050 files of
vbng, with more in vbng-vpp and here. Rule 8b of vbng's CLAUDE.md
bans transforming source with scripts, because a scripted edit can
half-apply and hide its diff.

## Decision

**Everything inside the three trees says osvbng; vbng stays only as
the names of the repositories until publication.**

1. **Names.** The Go module path is
   `github.com/veesix-networks/osvbng`, with no major version suffix
   (ADR 0085 point 5). The binaries are `osvbng-cp`, `osvbng-up` and
   `osvbng`, the command line client. Environment variables are
   `OSVBNG_*`, paths are `/etc/osvbng-cp` and the like, the charts are
   `osvbng-cp` and `osvbng-up`, the proto packages are
   `osvbng.up.v1`, `osvbng.cpri.v1` and so on, and the metrics are
   `osvbng_*`. The YANG modules are `osvbng-aaa` and so on, with the
   namespace `urn:v6n:osvbng:<module>`, the extension module's prefix
   `osvbng`, and the organization still "veesix ::networks". No
   compatibility is kept with the vbng names: nothing has been
   released under them.
2. **The code bases.** The old code base is "osvbng v0", after the
   branch it is published on (ADR 0085 point 4), and the new one is
   plain osvbng. This holds in code comments, the CLAUDE.md files,
   design documents, research notes and ADRs. In an ADR only the
   wording changes, never what it decided. A contract or proto `v1`
   is a version of an interface and is not touched.
3. **What keeps vbng.** The GitHub repositories (vbng, vbng-vpp,
   vbng-context), the submodule URLs, the runner labels (`vbng-ci`,
   `vbng-lab`), and references to their issues and pull requests
   ("vbng #634"). They move when the code is pushed into the osvbng
   repositories (ADR 0085 point 4). The name vBNG belongs to the
   supported offering and appears nowhere in the trees.
4. **How it is applied.** A one-time exception to rule 8b, for this
   identifier rename only: `go mod edit` and `git mv` for the module
   path and the paths, then an exact substitution of the whole name,
   the generated code regenerated rather than edited. The result is
   checked by `make ci`, the proto drift check, a grep that finds no
   vbng left outside point 3, and a read of every hunk that is not
   the plain substitution. The v1 and v2 wording is the same kind of
   substitution on the word alone, never on a path segment, a
   version number or a tool's version, with every changed phrase
   read; the places where it needs judgment (a protocol's version
   two, a quotation of the old words, an ADR whose sentence names
   both code bases) are corrected with the editing tool.

## Consequences

- ADR 0009 is superseded and kept as written, since its subject is
  the old name. Every other ADR, its file name included, follows
  points 1 and 2; links in the three trees move with it.
- Anything stored under the old names on a test host (a CP datastore
  with `vbng-*` module names, an `.env` with `VBNG_*`) is rewritten by
  hand or recreated; the lab suites make theirs fresh.
- The rename moves the proto packages and the gRPC service names, so
  `make proto-breaking` reports it. A CP and a UP of different sides
  of the rename do not talk; both are always built from one commit.
- Rule 8b stands for everything else.

## Alternatives considered

- **Every file edited with the editing tool:** follows rule 8b to the
  letter, at the cost of several sessions with the tree half renamed.
- **Keeping v0's binary names, osvbngd and osvbngcli:** the control
  plane and the user plane are two daemons, so one daemon name does
  not fit.
- **The namespace `urn:osvbng:<module>`, without the v6n authority:**
  the organization of every module is still veesix ::networks, and
  the shorter change keeps the namespace in step with it.
- **"v1" kept in ADRs and research notes, with a glossary line:**
  less churn, but a public reader would meet "v1" meaning the old code
  next to a v1.0.0 release of the new one.
- **Renaming the repositories now:** re-registered runners and new
  submodule URLs for no gain before publication.
