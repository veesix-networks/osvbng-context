# ADR 0099 - A punted packet carries a class, and every stage drops new before continuing before ending

- Status: Accepted
- Date: 2026-12-09
- Deciders: Brandon

## Context

Under more control traffic than the box handles, every stage of the
punt path dropped by rate or by arrival order, knowing only the
packet's protocol (research/control-overload.md, measured on
tests/55-scale-mlx5, one wave of 50,000 IPoE subscribers started and
stopped at 5,000 a second):

- bng_punt's DHCPv4 policer, 5,000 pps divided over three threads of
  which two receive traffic, capped setup at 589 subscribers a second
  and policed 157,344 frames, a DHCPREQUEST for an offer already made
  as readily as a new DHCPDISCOVER. With the policer opened the same
  control plane set up 2,267 a second.
- In the stop it policed 14,381 DHCPRELEASEs and 14,893 sessions
  stayed. A DHCPRELEASE is sent once (rfc2131 4.4.6), as a PADT is
  (rfc2516 5.5); the DHCPv6 Releases policed beside them were sent
  again (rfc8415 18.2.7) and all arrived.
- With the policer opened the releases were dropped by the CP's punt
  workers instead, whose queues drop the newest frame when full:
  9,603 sessions stayed, counted nowhere but a sampled log line.

TR-459 5.2 asks for both halves: R-54, the UP rate limits control
packets per match criteria; R-53, the CP signals the priority of
specific control messages; "it may prioritize control messages for
authenticated subscribers versus subscribers yet to be authenticated".
ADR 0080 point 9 recorded R-53 as a gap of the whole punt path.

## Decision

**The UP names a class for every packet it punts, the class travels
with the frame to the CP, and each stage that drops under pressure
drops new before continuing before ending.** Brandon, 2026-12-09,
through the question tool: classes end to end over two local fixes or
a change of defaults, and one bucket with a floor per class over a
bucket or a rate per class.

1. **Three classes.** *Ending*: a message that ends a session or a
   lease, DHCPRELEASE, DHCPDECLINE, DHCPv6 Release and Decline, PADT.
   *Continuing*: a message from a subscriber the BNG has answered,
   DHCPREQUEST, DHCPINFORM, DHCPv6 Request, Renew, Rebind, Confirm
   and Information-request, PADR, a PPPoE session's PPP, PPP inside
   an L2TP session, the control of a tunnel the UP holds. *New*: a
   message that starts an exchange, DHCPDISCOVER, Solicit, PADI, a
   first SCCRQ, an L2GW trigger. A message the classifier cannot read
   is continuing. An LCP Terminate-Request stays continuing: its
   sender repeats it (rfc1661 4.6) and a PPPoE client follows it with
   a PADT, and reading it would put a PPP parser in the punt path for
   no session it would save. A DHCPv6 Relay-forward has the class of
   the message it relays, one level deep.
2. **The UP classifies, once.** bng_punt's node for the protocol reads
   the message type (DHCPv4's option 53, the first octet of a DHCPv6
   message, the PPPoE code) and writes the class into the punt
   descriptor (bng_punt's shared memory, version 5). The driver copies
   it into the CPRi frame (`UpFrame.punt_class`, contract v0.20).
   Nothing above the plugin parses a packet to rank it, and the
   pipeline core learns no protocol.
3. **The policer is one bucket per protocol with a floor per class.**
   A new packet is admitted while the bucket holds more than half its
   burst, a continuing one more than a quarter, an ending one while it
   holds a token. The protocol punts at most the rate the operator
   set; `punt-policers` gains no setting. bng_punt counts what it
   polices by protocol and class.
4. **The configured rate is the rate applied.** It is divided among
   the worker threads when there are workers and is the main thread's
   whole when there are none. The burst stays whole per thread (the
   reason in bng_punt.c stands).
5. **The CP's punt workers use the same floors.** A worker's queue
   takes a new frame while it is under an eighth of its depth, a
   continuing one under a quarter, an ending one until it is full,
   and the depth rises from 256 to 2,048 frames so the ending share
   holds a mass release. One queue per worker stays, so one client's
   frames keep their order. A frame with no class (a UP that names
   none) is taken until the queue is full, as every frame is today.
6. **Every drop is counted where an operator reads it.** The punt
   workers' drops are reasons under `/subscriber-management/drops`,
   one per class. bng_punt's nodes count a policed frame per class
   and a full ring apart, where one counter said "ring full or
   policed"; a UP's `errors` show reads them, and `show bng_punt
   stats` has the policed count by class.
7. **The ring and the driver's queue do not change.** Neither dropped
   a frame in either measured run (the queue's high water was 1,487
   of 4,096). The class is in the descriptor and the frame for them
   if a measurement ever shows a loss.
8. **The defaults: a later stage never binds before the stage that
   admits.** DHCP stays at 5,000 pps, burst 1,000: with points 3 and 4
   the wave came up at about 1,000 a second, which is what the user
   plane installs, so a higher rate would only feed the apply queue.
   PPPoE's session stage and the PPP of an LNS go from 20,000 to
   40,000 pps, burst 4,000 (Brandon, 2026-12-09, through the question
   tool, over lowering discovery to 3,000 or leaving both). Once the
   rate was divided among the workers alone, discovery's 5,000 pps
   admitted 2,500 sessions a second, whose PPP is about 30,000 pps:
   the session stage policed 135,449 frames of sessions half way
   through LCP and the wave reached 49,767 of 50,000 in 182 s. At
   40,000 nothing is policed in the session stage, discovery's floor
   turns away PADIs instead, and the wave held in 54 s.
9. **R-53 is met from the UP's side, not signalled.** The priority is
   a property of the message type and is the same on every UP, so the
   CP signals nothing. A priority the operator sets per message type
   or per subscriber is not built; rate limiting per subscriber or
   per port (the finer match criteria of R-54) stays open.

## Consequences

- A mass start no longer wastes the offers it was given, and a mass
  release ends its sessions unless releases alone pass the rate.
- A flood of one class starves the classes below it: forged REQUESTs
  at the protocol's rate keep every new subscriber out, where today
  they keep out a share of everything. Forged RELEASEs compete with
  real ones. Both need the per-subscriber limit of point 9.
- bng_punt's shared memory moves to version 5, so the plugin and the
  agent move together, as at every version before.
- A punt worker's queue is eight times deeper: at most 65,536 frames
  held, about 30 MB at a DHCP frame's size.
- The setup ceiling moves from the policer to the UP's apply rate:
  at 2,267 setups a second the CP outran the agent and resynced it
  once. That is the track's next item, not this decision's.

## Alternatives considered

- **Two local fixes, no contract change** (an ending bucket in
  bng_punt, the frontends naming releases to the punt workers): mends
  the two measured losses and leaves a REQUEST competing with a
  DISCOVER, so a mass start still collapses, and puts protocol
  parsing in two places.
- **Defaults and the thread split only:** moves the rate at which
  releases are lost and loses them all the same.
- **A bucket per class at the protocol's rate:** no class starves
  another, and a protocol punts up to three times what was set.
- **A rate per class in `punt-policers`:** three times the settings
  and a default to choose for each, for a control nobody has asked
  for.
- **A second queue per class in the punt workers:** a release would
  overtake the same client's REQUEST queued before it.
- **Classifying at the CP:** the policer, which drops first, would
  still be blind, and the pipeline core or every frontend would parse
  frames to rank them.

## As built

osvbng-vpp #45 and the osvbng change of the same branch. Measured on
tests/55-scale-mlx5, the mlx5 host, `-v waves:50000 -v rate:5000 -v
outstanding:10000`, every setting at its default, 2026-12-09:

| Wave | Before | As built |
| --- | --- | --- |
| IPoE 50,000 | 49,984 in 182 s, 14,893 left after the stop | held: 67 s, 1,022 a second, gone 24 s after the stop |
| PPPoE 50,000 | 47,016, not held | held: 57 s, 1,131 a second, gone in 27 s |
| IPoE and PPPoE, 100,000 | 97,829 in 242 s, not held | held: 56 s, 2,022 a second, gone in 33 s |

- In the IPoE wave the policer dropped 99,263 new frames, 979
  continuing and no ending one; the punt workers dropped none. In the
  wave of both, the punt workers shed too, new frames first.
- The churn case (tests/55-scale-mlx5 "Releases End Their Sessions
  While Starts Are Offered Above The Rate"): 20,000 subscribers
  released at 2,500 a second while 20,000 others start at 5,000. All
  20,000 releases ended their sessions, none policed, with 75,918
  starts policed beside them.
- A PPPoE stop at 5,000 a second sits on discovery's 5,000 pps, so
  PADTs were policed as ending (23,917 in one wave): releases alone
  above the rate are shed, as point 3 says. Those sessions ended on
  their LCP Terminate-Request.
- bng_punt's Clocks/Packet: the not-enabled gate is unchanged, and a
  frame that reaches the policer costs about 17 clocks more at
  saturation, which is reading DHCPv4's option 53 (the plugin's
  docs/PERF.md).
- Found while measuring: `show bng_ipoe sessions` prints every session
  with VPP's workers stopped, and polled beside 50,000 sessions it made
  the access port drop frames at receive, releases among them. The
  session shows of bng_ipoe and bng_pppoe gained `summary`, the count
  alone, and the suite polls that.
- Not this decision's, and next: a single protocol sets up at about
  1,000 a second because that is what the user plane installs, and the
  CP still passes the apply queue's bound and resyncs the UP once in a
  stop of 50,000.
