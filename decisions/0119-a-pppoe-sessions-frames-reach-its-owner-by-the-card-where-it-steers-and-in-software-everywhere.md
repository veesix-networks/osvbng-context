# ADR 0119 - A PPPoE session's frames reach its owner: by the card where it steers, in software on every card

- Status: Accepted
- Date: 2026-12-18
- Deciders: Brandon

## Context

No card hashes inside a PPPoE frame, so everything a port receives
from PPPoE subscribers lands on one receive queue and one worker
carried the port's whole upstream, whatever the worker count (osvbng
#726, research/subscriber-upstream-spread.md). On the load rig, eight
workers behind a ConnectX-5 held IPoE subscribers at 15 Gb/s of the
mix each way and lost 18 % of a PPPoE port's upstream at the same
rate.

Upstream VPP was checked first. Its soft-rss plugin hashes IPv4 and
IPv6 behind tags and nothing else; the change that taught it to read
past a PPPoE header (gerrit 45595) was abandoned in May 2026, the
maintainer wanting the plugin to do only what a card's RSS does.
Nothing there carries a PPPoE session to a worker.

Every session already has an owner worker, chosen at its add from its
table and address (ADR 0060 point 3, ADR 0062 point 5), and
bng-pppoe-input already handed a policed session's IP to it. Three
ways to bring every session's frames there were measured on the rig,
a thousand sessions and a minute a trial:

| What brings a frame to its owner | 10 Gb/s each way | 15 Gb/s | 20 Gb/s |
| --- | --- | --- | --- |
| nothing (before) | nothing lost | 18.1 % of upstream lost | - |
| the existing hand-off, for every session | nothing lost | 2.8 % lost | - |
| a hand-off at receive, ahead of ethernet-input | nothing lost | nothing lost | 14.1 % lost |
| a rule in the card a client MAC, naming the owner's queue | - | nothing lost | upstream whole |

The existing hand-off costs the polling worker the receive,
ethernet-input and the session lookup for every frame of the port;
the hand-off at receive leaves it the receive and one small node; the
card's rule leaves it nothing, but only a card with flow rules on a
source MAC takes one.
The lab has one such card. Brandon's ruling on the first draft, which
led with the card: a plugin is never built around one card's ability,
since a user plane runs on whatever card the operator has; the path
every card gets comes first, and a card's help is taken where the
card offers it (2026-12-18).

## Decision

1. **Every frame of a PPPoE session is worked on the session's
   owner, on every card.** bng-pppoe-input hands a session's IP that
   arrived on another worker to the owner, policer or none. This is
   the guarantee; the two points below only decide how early a frame
   gets there.
2. **A port spreads its sessions in software at receive, unless its
   card steers them.** A node on the port's receive arc, ahead of
   ethernet-input, reads the Ethernet header, up to two tags and the
   PPPoE session id, finds the owner in the session table's entry and
   hands the frame to it. It is the same on every card and every kind
   of port, and it is what a port runs from the first time its card
   refuses a rule. An aggregate has no card of its own and runs it on
   its members.
3. **A card that takes a rule on a source MAC steers the session
   itself.** Each session asks, through VPP's flow API, for the rule
   that sends its client's MAC to the queue its owner polls. Nothing
   names a card or a driver: the asking is the probe, a refusal is
   remembered a port, and the port falls to point 2. The rule is asked
   for by a process with the workers running, never under the barrier:
   a card takes some 0.2 ms a rule, and a thousand sessions leaving
   together under the barrier held other sessions' frames 16 ms.
4. **A hand-off never waits and never repeats.** A frame the owner's
   queue has no room for is dropped and counted by the node that held
   it; a handed-off frame arrives on its owner and is not handed on.
   No lock is taken on any of the three paths, and a session's state
   keeps its one writer.
5. **Which path a port takes is found, not configured.** There is no
   operator setting and no list of cards (ADR 0052). `bng_pppoe
   steering software` on VPP's CLI stops the asking, for measuring
   point 2 on a card that steers.

## Consequences

- A PPPoE port's upstream is shared by the workers as its sessions
  are shared by the owners. On the rig: nothing lost at 15 Gb/s each
  way by either path, where 18 % of the upstream was.
- On a card that does not steer, one worker still receives every
  PPPoE frame of the port, so the port is bounded by what a worker
  receives and hands on (175 and 100 clocks a packet on the rig),
  about one and a half times what it carried before. A card that
  steers has no such bound.
- A port that carries no PPPoE, or whose card steers, never runs the
  node of point 2: an IPoE port pays nothing (SUS-3).
- A session costs a card with rules one rule, and its setup two
  installs when its IPv4 address arrives after the add and moves the
  owner. The main thread spends that time between its other work.
- The 82599's IPoE behind two tags, which its card does not spread
  either, is not changed by this: bng_ipoe's sessions keep their
  policer-only hand-off, and that case stays open on osvbng #726's
  ledger (SUS-1).
- Resilience: the owner is chosen from the session's table and
  address, the same on every member of a group; the rules and the
  spread are local to a user plane and are made from the sessions it
  holds, so a switchover and a VPP restart rebuild them with the
  sessions.

## Alternatives considered

- **Upstream's soft-rss plugin:** it does not read PPPoE, and
  upstream declined the change that would have.
- **The existing hand-off alone:** every card, and 2.8 % of the
  upstream still lost at the rate IPoE holds.
- **The card's rules alone:** the largest gain, on the cards that
  take them. A user plane on any other card would have gained
  nothing, which is the lock-in rule 9 forbids.
- **A hash of the MAC and session id at receive, with no lookup:**
  the frame would land on a worker that is not the owner seven times
  in eight and be handed on a second time; the entry's owner costs
  the same miss and saves the hop.
- **Rules in the card on bits of the MAC, a handful a port:** VPP's
  flow API matches a whole MAC, so this is a patch to VPP for a path
  that still leaves a policed session its hop.
