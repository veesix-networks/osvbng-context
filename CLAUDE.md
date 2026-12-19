# osvbng-context - design memory for osvbng

This repo is the design memory of osvbng, consumed as the `context/`
submodule by veesix-networks/osvbng and veesix-networks/osvbng-vpp. The
working rules live in the consuming repo's CLAUDE.md (osvbng's
foundational rules govern everything here, rules 14 and 15 among
them: a research note or a design doc names the cause of what it
describes, measured, and no design puts a timer of the product's own
on a failover or recovery path, where the only timers are the
operator's); this file only
says how this repo is used.

- `README.md` is the index. Every new ADR and design doc gets an index
  row in the same change that creates it; `make check` fails otherwise.
- `decisions/` holds append-only numbered ADRs. A changed decision is
  a new ADR; the old one is marked `Superseded by NNNN`. Copy
  `decisions/0000-adr-template.md`.
- `design/` holds living design docs for things being built.
- `research/` holds research notes (ADR 0024: every protocol or stack
  feature has one before code, from
  `research/0000-research-note-template.md`), the spec corpus under
  `research/specs/`, and study notes.
- The queue is the milestones of osvbng's tracker and the handover
  between sessions is the comments on each issue (ADR 0122). The
  maintainers' private osvbng-internal repository holds only the test
  environment's details (ADR 0095); everything decided or designed is
  here, in public.
- Changes land by PR here, then the consuming repo moves its submodule
  pin in its own PR. An ADR written in a session is pushed in that
  session, never left on a laptop.
- Style: plain ASCII, no em dashes, en dashes, arrows or emoji; short
  declarative sentences; a committed .md keeps its existing wrap.
- This repo is the project's design memory and is published with the
  project (ADR 0085), so everything in it is written for a public
  reader.
