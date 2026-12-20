# ADR 0122 - Work is driven from issues and milestones, the issue is the handover, and LLM use is disclosed by everyone

- Status: Accepted, points 3 and 6 amended the same day, point 9 added 2026-12-20 (2026-12-19, Brandon in session and through the question tool: disclosure as a section of every pull request and issue, binding the maintainers too, the v0-era issues closed with a note each, four items confirmed for 1.2.0); point 3 amended again 2026-12-20 (Brandon in session, osvbng #835: the board admits triaged issues only)
- Date: 2026-12-19
- Deciders: Brandon
- Amends: 0024 (point 1: an issue is the unit of work and its record, not only the intake), 0095 (point 2: the queue and the handover leave osvbng-internal)

## Context

ADR 0024 made issues the intake and ADR 0095 put the queue
(`todo.md`) and the session handover (`handoff.md`) in the
maintainers' private repository. In practice the work was driven from
those two files and the tracker was left behind. By December 2026:

- `todo.md` still read as the M2 queue, though all fourteen M2
  acceptance rows had been green for a week and the work had moved on
  to guides, the CLI grammar and pre-release fixes.
- The osvbng tracker held 44 open issues, 37 untouched for a month,
  most written against v0's code.
- Nobody outside the maintainers could say what the next release
  holds, what is confirmed for the one after, or where a given piece
  of work stood. What a session learned went into a private file that
  the next reader of the issue never saw.
- Sessions took what they found on the way into the same session, so
  the order of work followed discovery, not a plan.

Separately, osvbng is built with an agent and says so (ADR 0095), and
the rule so far was that nothing in the tree may read as
machine-generated. That rule hides the one thing a reviewer needs to
know: whether the author used an LLM, and whether the author
understands what it wrote. A contribution whose author cannot explain
it costs the reviewer the whole of the work again.

## Decision

**Every change starts as an issue in the repository it changes, the
milestones are the roadmap, the issue's comments are the handover,
and every pull request and issue says whether an LLM was used.**

1. **An issue before a change.** No branch without an issue that
   leads with the problem. The pull request closes it. Design memory
   changes in osvbng-context and plugin changes in osvbng-vpp follow
   the issue in osvbng that needs them, or their own issue when
   nothing in osvbng does.
2. **Milestones are the roadmap.** One milestone per release that is
   confirmed (`1.1.0`, `1.2.0`) and one named `later` for what is
   wanted and not placed. An issue in a release milestone is a
   commitment; an issue in `later` is not. The docs site's roadmap
   page points at the milestones and repeats nothing a milestone
   already says. Only Brandon moves an issue into a release
   milestone, and a release is still his alone to call (ADR 0063 as
   amended).
3. **The board is the state.** One GitHub Project with Inbox, Ready,
   In progress, Blocked and Done. A new issue has no milestone and is
   not on the board; triage gives it labels (`kind:`, `area:`) and a
   milestone, or closes it with the reason. The board admits triaged
   issues only (amended 2026-12-20, Brandon, osvbng #835, after two
   issues never reached it and auto-adding every open issue would put
   anything anyone opens on a public board): its "Auto-add to
   project" workflow takes the repository's open issues with a
   `kind:` label and "Item added to project" sets them to Inbox, so
   Inbox means triaged and not yet Ready, and an untriaged issue is
   one in the issue list without a `kind:` label. The gate holds
   because only someone with triage access can label: the issue
   templates apply `feature`, `research` and `work-item`, never a
   `kind:` label, and blank issues are off. A template that applied a
   `kind:` label would open the gate. Ready means the problem
   is stated well enough to start. `status: blocked` and `status:
   needs decision` say why an issue is not moving; `from: outside`
   marks a report from someone who is not a maintainer.
   The board also holds the order (amended the day it was written,
   Brandon: an order written down anywhere else goes stale the
   moment someone takes an item). Every item has a rank, shown by a
   view grouped by milestone; the next issue is the top Ready item
   of the earliest open release milestone. Taking one moves it to In
   progress and leaves the rest where they are. Only Brandon
   reorders inside a release milestone.
4. **The issue is the handover.** A session, a maintainer's or a
   contributor's, comments on its issue when it starts, when it is
   blocked (with what was tried) and when it stops (what merged, what
   is left, what the next reader must know that the code and the
   design memory do not say). One issue per session. osvbng-internal
   keeps only what cannot be public: the test environment's addresses
   and logins, and notes about that environment. `todo.md` is retired
   and `handoff.md` shrinks to those notes.
5. **Found on the way is an issue, not a detour.** Something a
   session finds that is not its issue becomes a new issue in Inbox
   and the session carries on. Two exceptions keep the older rule
   that a defect is fixed where it is found: a defect in what the
   session is building, and a defect that blocks its issue. A
   maintainer's session gives such an issue its `kind:` and `area:`
   labels, which put it in Inbox; a contributor's is triaged like
   any other.
6. **LLM use is disclosed by everyone.** Every pull request and
   every issue carries an "LLM use" section. It says either that no
   LLM was used, or what one was used for, with the author's
   statement that they understand the problem and the goal, that
   they directed the decisions that led to the change, and that they
   can explain to a reviewer why it is built the way it is. Nobody is
   asked to recite the code line by line (amended the day it was
   written, Brandon: reading a language is no longer the obstacle;
   what the author owes is the decision process, what the model was
   asked for and the goal). The pull request gate
   refuses a description without exactly one of the two lines. A
   comment posted by an agent says on whose behalf. This binds the
   maintainers as it binds any contributor.
7. **What the disclosure replaces.** "Nothing may read as
   machine-generated" narrows to two things: prose is held to the
   project's voice whoever wrote it, and commits carry no attribution
   trailer, no co-author line and no session link. Disclosure lives
   in the pull request and the issue, where a reviewer reads it.
8. **A reviewer may ask.** What problem a part solves, why this
   approach and not another, what the model was asked for. Where the
   statement in point 6 does not hold up under such a question, the
   pull request waits until its author can answer. Using an LLM is never the objection; not understanding
   the change is.
9. **The tracker is reviewed every week** (added 2026-12-20,
   Brandon, after the Inbox tripled in the tracker's first day:
   sessions file what they find, only a maintainer places it, and
   nothing said when). Mondays at 22:00 GMT, a meeting of the
   maintainers at veesix ::networks for now, and of the contributors
   who lead the project if it comes to that. A proposal is prepared
   beforehand as an issue titled `Review, <date>`: a milestone or a
   closure for every Inbox item, issues In progress or Blocked with
   no word in seven days, the release in hand against main, and
   `later` items main has overtaken or nobody has touched in three
   months. The proposal changes nothing; the decisions are the
   maintainers' and are applied after. An issue that affects the
   release in hand is flagged when it is filed and does not wait.

## Consequences

- Anyone can read what 1.1.0 and 1.2.0 hold and where each item
  stands, without asking a maintainer.
- A session's knowledge is on the issue, public, and survives the
  session. What used to be written privately must now be written
  without addresses, credentials or local paths.
- Every small fix now costs an issue. That is the price of the order
  of work being a decision and not a side effect.
- The v0-era issues are closed with a note each; what is still wanted
  is reopened as a v1 issue in `later`. The three reports from
  outside stay open with their state said plainly.
- Maintainers' pull requests say that an agent wrote them. The
  project already says so in its guidance; now each change does.
- The gate checks that the section is there, not that it is true.
  Point 8 is the only check on that, and it is a reviewer's.
- osvbng-vpp and osvbng-context take the same template and check.

## Alternatives considered

- **Keep the private queue and tidy it:** the queue stays invisible
  to contributors and to anyone asking what ships next, which is the
  problem.
- **A roadmap document in the tree:** a second copy of the milestones
  that goes stale the way `todo.md` did. The page points at the
  milestones instead.
- **Disclosure in commit trailers:** rewrites what a squash merge
  keeps, reads as tool attribution, and says nothing about whether
  the author understands the change.
- **Disclosure asked of outside contributors only:** the maintainers
  use an agent more than anyone; a rule they do not follow is one
  nobody believes.
- **Forbid LLM-written contributions:** the project is built with
  one. The risk is an author who does not understand the change, and
  that is what the statement and the reviewer's question address.
