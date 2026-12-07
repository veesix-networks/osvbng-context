# ADR 0085 - osvbng is open source under AGPL-3.0-or-later, v0 code is ported with its authorship kept, and the project is published with a fresh history

- Status: Accepted (2026-12-05, Brandon, through the question tool); point 7 amended by 0093
- Date: 2026-12-05
- Deciders: Brandon

## Context

osvbng is a disaggregated BNG: a control plane and user planes that an
operator runs to terminate its subscribers, following TR-459. It is
the successor to osvbng v0, which is GPL-3.0-or-later under a
collective copyright with external contributors and no contributor
agreement. v0 is the reference implementation and the test oracle,
and code is ported from it module by module.

Three things follow from a licence and had to be settled together:
the header every file carries, which v0 code may be ported and how it
is marked, and how the repositories reach the public.

A BNG is not handed to its users as a binary. An operator runs it as
a service, and so does anyone who hosts it for an operator. The GNU
GPL's source obligations are triggered by conveying a work, so a
modified version that is only run owes nothing under the GPL alone.
Section 13 of the GNU Affero GPL version 3 adds the case of a
modified version that users interact with remotely through a network:
those users must be offered its source. The same section, in both
licences, permits a GPLv3 work to be combined with an AGPLv3 work,
with the GPL continuing to apply to the part that is under it. v0 is
GPL-3.0-or-later, so its code can be combined into an AGPL work.

The VPP plugin suite lives in its own repository, osvbng-vpp, and is
Apache-2.0 from its first commit (ADR 0025), the licence of the VPP
ecosystem it plugs into.

## Decision

**osvbng is open source under AGPL-3.0-or-later. The product is free
software and anyone can run it. What is paid is optional support, not
the product. The VPP plugin suite (osvbng-vpp) stays Apache-2.0.**

1. **Headers.** Every source file carries three lines in its file
   type's comment style (JSON has none and is exempt):

   ```
   Copyright 2026 The osvbng Authors
   Licensed under the GNU Affero General Public License v3.0 or later.
   SPDX-License-Identifier: AGPL-3.0-or-later
   ```

   The year is the year the file is created. The legal name "Veesix
   Networks Ltd." does not appear in file headers. The brand
   "veesix ::networks" stays where the project is named outward (ADR
   0009). osvbng-vpp's files carry the same holder line above their
   Apache-2.0 SPDX line.
2. **Provenance.** v0 (osvbng, GPL-3.0-or-later) code may be ported
   whoever wrote it. A port checks `git log --follow` on the v0 file
   first, so its authorship is recorded. **A file that carries an
   external contributor's work keeps its GPL-3.0-or-later header and
   that contributor's credit**; it is combined into the AGPL work
   under section 13 and stays under the GPL. A ported file with no
   external contributor's work carries the three lines of point 1.
   The porting discipline (research/porting-discipline.md) is
   unchanged in everything else: v0 code is ported only when it
   passes the review.
3. **osvbng-vpp.** osvbng-vpp is Apache-2.0, so GPL plugin code cannot
   enter that repository. What a v0 plugin did is rewritten fresh
   there.
4. **Publication.** No git history is rewritten. The project is
   published with a fresh history into the original osvbng
   repositories (osvbng, osvbng-vpp, osvbng-context): the existing
   code, whose releases are v0.1 to v0.16.0, goes to a `v0` branch
   and the new code replaces main and is released as v1.0.0. That
   step is not carried out now; it is done when Brandon says so.
   **Until then the repositories are private and everything in them
   is written as it will be read in public.**
5. **The name.** The published project is called osvbng. vBNG is the
   name of the supported offering. The rename of the Go module path,
   the binaries, the YANG modules and the documents, and with it the
   words "v1" and "v2" for the two code bases, is a session of its
   own before publication (done by ADR 0092). A release of v1.0.0 keeps the module
   path free of a major version suffix.
6. **Contributions.** A contributor keeps their copyright and
   certifies each commit with a Signed-off-by line, the Developer
   Certificate of Origin. There is no contributor licence agreement.
   The sign-off is enforced when the repositories open.
7. **Where releases are published.** ADR 0008: the image keeps
   osvbng's Docker Hub name and is also pushed to ghcr.io, where the
   charts go.

## Consequences

- One header for the Go tree, the protos, the charts, the lab and
  this repository's scripts. A file ported with an external
  contributor's work is the exception and is recognisable by its GPL
  header and its credit line.
- An operator, or a host running osvbng for operators, that modifies it
  and lets users interact with the modified version over a network
  owes those users its source (AGPL section 13). An unmodified
  deployment owes nothing beyond the licence's ordinary terms.
- The tree holds files under two licences once a file with external
  work is ported. The combined work is conveyed under the AGPL; those
  files stay GPL-3.0-or-later, and their headers must not be
  normalised by a mechanical header change.
- Design memory (this repository) is published with the project, so
  ADRs, design docs and research notes are written for a public
  reader: no secrets, and nothing that only makes sense inside one
  organisation.
- osvbng-vpp cannot take v0's GPL plugin code, so a plugin whose v0
  source carries GPL work costs a rewrite there, where the Go tree
  could port it.
- With no contributor agreement, a later change of licence needs
  every contributor's consent. That is accepted.

## Alternatives considered

- **GPL-3.0-or-later, v0's licence:** no obligation on a modified
  version that is run as a service and never conveyed, which is how
  this product is used.
- **Apache-2.0 for everything, matching osvbng-vpp:** v0's GPL code
  could not be ported into it, and it carries no source obligation at
  all.
- **AGPL for osvbng-vpp too:** rejected; the plugins sit in the VPP
  ecosystem, which is Apache-2.0, and the repository already is.
- **Publishing the existing history:** rejected; the project is
  published with a fresh history and no history is rewritten.
- **Releasing as v2.0.0 with the existing code on a `v1` branch:**
  matches how the two code bases were spoken of, but the existing
  releases are all 0.x, the version would skip 1.x, and a Go module
  tagged v2 must carry `/v2` in its path.
- **A contributor licence agreement:** keeps relicensing open at the
  cost of a signing step for every contributor.
