# ADR 0081 - L2TP, four amendments from the design doc: retransmissions counted as sent, a LAC follows the LNS's sequencing in the plugin, one Call Serial Number counter per CP, a NONE circuit handed off with no proxy authentication

- Status: Accepted (2026-12-03, Brandon: four questions of the
  session for vbng #549, through the question tool, every
  recommendation taken)
- Date: 2026-12-03
- Deciders: Brandon
- Issue: vbng #549
- Research: research/l2tp.md; design/l2tp.md, "Settled for this
  document"
- Amends: ADR 0070 point 1 (the Call Serial Number counter leaves
  the tunnel record) and its use of "31 s" for our own cycle; ADR
  0073 point 3 (the bridge's `sends Ns` field); ADR 0075 point 10
  ("every authenticated session"); ADR 0076 Context, point 5 and
  Consequences (the cycle's length); ADR 0077 point 4 (a NONE
  circuit); ADR 0079 point 12 (who sets a bridged session's Ns)
- Ledger: L2TP-111 to L2TP-113, L2TP-117, L2TP-126 to L2TP-128,
  L2TP-RAD-22, L2TP-RAD-29, L2TP-RAD-44

## Context

Writing the design doc for L2TP (ADR 0024 step 4) mapped every row
of research/l2tp.md to code and found four places where the twelve
L2TP ADRs could not be built as written.

The cycle. ADR 0070 and ADR 0076 call a retransmission cycle 31 s at
the defaults, which is 1, 2, 4, 8 and 16: five intervals. ADR 0076
point 5 says a count of 2 "gives 7 s", which is 1, 2 and 4: three
intervals. No one rule gives both. rfc2661 5.8 says "after several
retransmissions (a recommended default is 5)" and 5.7 calls the
cycle 31 seconds. bngblaster, xl2tpd, Juniper and Nokia count
retransmissions sent; Nokia documents 1, 2, 4, 8, 8, 8 for a count
of 5.

Sequencing at a LAC. rfc2661 5.4: the LNS turns data sequencing on
and off by sending data with or without Ns, and the LAC "MUST begin"
and "MUST stop" to match. ADR 0073 point 3 put a `sends Ns` flag on
the PppoeSession's bridge, set by the CP, and ADR 0079 point 12 has
the plugin ignore a received Ns. The CP never sees data, so nothing
could change the flag.

The Call Serial Number. ADR 0070 point 1 kept its counter in each
tunnel's record. rfc2661 4.4.4 wants the numbers "progressively
increasing ... likely to be unique for a significant period of time
across all interconnected LNSs and LACs", ADR 0074 point 10 sends
the number as Acct-Tunnel-Connection, and ADR 0076 allows several
tunnels between the same two endpoints, whose counters would
collide.

Authentication NONE. osvbng-pppoe's NONE exists "for the lab and for
wholesale circuits where an LNS authenticates". ADR 0075 point 10
tunnels "every authenticated session", its verifier says nothing of
the authentication leaf, and ADR 0077's `send-proxy-authentication`
defaults to true. rfc2809 4.1.2.3: with authentication at the
tunnel server only, authentication forwarding "MUST NOT be
employed".

## Decision

**The four are decided as below and design/l2tp.md is written on
them.**

1. **`max-retransmissions` counts retransmissions sent.** A message
   is sent once and retransmitted N times, and the tunnel is cleared
   when the interval after the Nth expires. The defaults (1 s
   doubling, cap 16 s, 5) give 47 s; a count of 2 gives 7 s. A dead
   LNS at the default counts costs 47 s, and the state kept after a
   StopCCN is 47 s at the defaults. The takeover bound of ADR 0070
   point 8 stays 31 s, the earliest a peer on rfc2661's recommended
   timers can give up.
2. **A LAC follows the LNS's sequencing in the plugin.** On a
   bridged session bng_l2tp's input records whether the LNS's last
   data message carried Ns, and the upstream bridge sends Ns while
   it is set, on the PppoeSession's owner, from a counter that keeps
   its value while sequencing is off (5.4, "picks up where it left
   off"). The bridge's `sends Ns` field leaves ADR 0073's revision.
   The L2tpSession's flag stays the CP's, set from the LAC's
   Sequencing Required AVP. A LAC binding on a member without the
   data sequencing capability is refused at placement.
3. **One Call Serial Number counter per CP.** The l2tp component
   holds one increasing counter, reserved from the journal's
   metadata a block at a time, so a restart or a takeover resumes
   above every number given out. The tunnel record holds no counter;
   a session's number is on its evidence arm, and
   Acct-Tunnel-Connection is its decimal text.
4. **A LAC circuit with authentication NONE is handed off with no
   proxy authentication.** A session admitted with no credentials is
   handed off like any other. Its ICCN carries proxy LCP by
   `send-proxy-lcp` and no proxy authentication AVP, whatever
   `send-proxy-authentication` says, and there is no held reply. ADR
   0075 point 10 reads "every admitted session".

Two cross-references are corrected by this ADR without changing a
decision: ADR 0079 point 7's "a measured row (point 15)" is point
16, and ADR 0080 point 6's "(ADR 0071 point 6)" for the `CpFrame`
target is ADR 0073 point 6.

### The five questions

- A second access protocol: none of the four names PPPoE beyond the
  bridge that already does; the counter and the count are the l2tp
  component's.
- A second transport: nothing here touches the underlay.
- A non-VPP UP: point 2 asks a UP to follow the S bit of what it
  receives on a bridged session, behind the data sequencing
  capability it already advertises. How it remembers is its own.
- Hardcoded policy: the count and the timers are leaves; the block
  size of the counter is an internal bound no operator would set.
- Backup here, active elsewhere: a new active member learns the
  LNS's sequencing from its next data message and starts its counter
  again, ADR 0069 point 6's stated limit. The counter of point 3 is
  the CP's and survives a takeover with a gap.

## Consequences

- The operator documentation says 47 s, not 31 s, beside the count,
  and that a second LNS is reached after 47 s at the defaults.
- bng_l2tp carries one octet per bridged session written from the
  receive path; the plugin's affinity note says one worker writes it
  because a tunnel is one 5-tuple.
- The contract revision of ADR 0073 has one field fewer.
- No oracle on the rig sends Ns as an LNS, so point 2 is proven by
  the perf scenario's byte checks and stated as unproven against
  another implementation.

## Alternatives considered

- **N intervals, the RFC's 31 s:** the count would read one lower
  than the same number on a Juniper or Nokia peer, and ADR 0076's
  7 s becomes 3 s.
- **The UP reports the LNS's sequencing and the CP sets the flag:**
  a report message in the contract and a round trip during which
  the MUST is unmet.
- **The counter per tunnel with the tunnel id in
  Acct-Tunnel-Connection:** the number in the ICRQ restarts on every
  new tunnel.
- **Proxy Authen Type 4 alone on a NONE circuit:** closer to 4.4.5's
  value table and arguably the forwarding rfc2809 forbids.
- **Refusing a LAC binding on a NONE circuit:** contradicts the
  leaf's own stated purpose.
