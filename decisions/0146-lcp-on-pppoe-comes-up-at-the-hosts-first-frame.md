# ADR 0146 - LCP on PPPoE comes up at the host's first frame

- Status: Accepted (Brandon, 2026-12-30, osvbng #1049: recommendations
  accepted while away, this one recorded for him to read)
- Date: 2026-12-30
- Deciders: Brandon

## Context

rfc2516 5.4 lets the access concentrator "proceed to the PPP Session
Stage" once it has sent the PADS, and the pppoe frontend did: the first
LCP Configure-Request left a few microseconds behind the PADS.

A host whose PPP runs in its kernel cannot hear it. pppd with the pppoe
plugin, which is OpenWrt and most CPE firmware built on Linux, runs
discovery on a raw socket in user space, and only when it has read the
PADS does it connect the session socket the kernel delivers session
frames to. A session frame that arrives before that is discarded. Our
Configure-Request is that frame. The host then sends its own request,
we acknowledge it, and LCP waits in Ack-Sent for the Restart timer to
send again what the host never saw (rfc1661 4.6: 3 s by default).

Measured on tests/07 on 2026-12-30 with pppd 2.4.9: 3.26 s from the
PADS to the IPCP Configure-Ack, 3.16 s of it that wait. BNG Blaster
listens before it sends its PADR and never showed it. Nothing is
broken by the letter, and every Linux subscriber waits a Restart time
at every connect, which after a restart of a BNG or a street cabinet
is all of them at once.

The automaton is rfc1661 4.1's table cell by cell and stays so. What
is open is when its Up event happens: 4.3 says Up "occurs when a lower
layer indicates that it is ready to carry packets", and on PPPoE the
access concentrator has no indication of that from the host until the
host sends a session frame.

## Decision

**On PPPoE, LCP's Up event is the host's first session frame, or one
Restart time after the PADS for a host that sends none.**

1. At the PADS the link is opened and nothing is sent: LCP is in
   Starting, which is 4.2's "an administrative Open has been initiated,
   but the lower layer is still unavailable".
2. The host's first session frame, whatever its protocol, is the Up
   event, taken before the frame is handled: our Configure-Request
   leaves (4.1, Up in Starting: irc, scr), and the frame is then
   handled as any frame in Req-Sent. When it is the host's
   Configure-Request, ours leaves ahead of the Configure-Ack of it.
3. A host that sends nothing gets the Up event one Restart time after
   the PADS, so a host that waits for the access concentrator to speak
   first (rfc1661's passive option, 4.2) still gets a session. The
   duration is the profile's `restart-timer`, the operator's own, and
   it is the same time such a host's first retransmission took before.
4. The transport says which it is (`ppp.Inputs.PeerSpeaksFirst`). L2TP
   does not set it: an LNS that negotiates LCP speaks to a peer that is
   already in a PPP session with its LAC and will send nothing of its
   own accord, and a LAC's PPP toward its subscriber is the pppoe
   frontend's link, which has it.

## Consequences

- A Linux host's session is up in the time its own packets take. On
  tests/07: 0.1 s from the PADS to the IPCP Configure-Ack.
- A host that listens before its PADR and speaks first, which is every
  client measured, loses nothing: its request arrives within its own
  first round trip and ours goes out with the answer.
- A host that waits for us to speak first waits one Restart time more
  than it did. None is known; pppd, BNG Blaster, RouterOS and Windows
  all send first.
- The PADS is the only frame a PADR draws. A capture that showed PADS
  and Configure-Request together now shows the request after the
  host's.
- Max-Configure counts from the first request sent, as before; a host
  that never speaks is given up on one Restart time later than it was.

## Alternatives considered

- **Send the request with the PADS and again at the host's first
  frame:** a host that did hear the first has by then acknowledged it
  and may be in Opened when the second arrives, where 4.1 has a
  Configure-Request restart the negotiation (RCR+ in Opened: tld, scr,
  sca). It turns a wait into a flap for the hosts that work today.
- **Wait in Stopped for the host's request (the passive option):** the
  same result for a host that speaks first, and no session at all for
  one that does not.
- **Delay the first request by a fixed time after the PADS:** a number
  chosen in code that is too short for a slow CPE and wasted on a fast
  one (rule 15).
- **Leave it:** conformant, and three seconds on every connect of the
  commonest kind of CPE.
