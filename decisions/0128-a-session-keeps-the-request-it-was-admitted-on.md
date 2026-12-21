# ADR 0128 - A session keeps the request it was admitted on

- Status: Accepted
- Date: 2026-12-21
- Deciders: Brandon

## Context

A session keeps only the fields its release parsed out of the
subscriber's request: the circuit and remote id, the hostname, the
DUID and the like, in the protocol's evidence in the journal. The
request itself is gone once it is answered (osvbng #854).

So when a later release reads an option nobody read before, or an
operator changes a policy to use an attribute that was never parsed,
the sessions already up have nothing to read it from:

- IPoE gets it at the session's next renewal, up to half a lease later.
- PPPoE never gets it: the discovery tags (the circuit and remote id
  of the access node, rfc4679) come once, in PADI and PADR, and a
  session sends none after.
- An L2TP LNS never gets it either: the call's AVPs (calling and
  called number, proxied LCP and authentication, rfc2661 4.4.5)
  come once, in ICRQ and ICCN.

Getting the field everywhere would mean reconnecting every
subscriber, an outage. And a session admitted by a release that kept
no request can never have it back, so the choice has to be in the
first release that is updated in place (1.1.0, ADR 0126).

Brandon's concern (2026-12-21): a subscriber that floods requests
must not grow what is stored.

## Decision

1. **Each admitted session keeps the raw request of its protocol in its
   evidence**, beside the fields parsed from it:
   - `Dhcpv4Evidence.request`: the options of the DHCPREQUEST that
     bound or last renewed the lease (rfc2131 4.3.2), relay agent
     information included.
   - `Dhcpv6Evidence.request`: the options of the Request, Renew or
     Rebind that last bound it (rfc8415 18.3), with a relay's
     Relay-Forward options.
   - `PppoeEvidence.discovery_tags`: the tags of the PADR the session
     was accepted on (rfc2516 5.3).
   - `L2tpEvidence.call_avps`: on an LNS, the AVPs of the ICRQ and
     the ICCN of the call (rfc2661 6.10, 6.12).

2. **It is bounded so that no input can grow it.**
   - Written only at a session's Commit, and at a DHCP renewal of a
     session that exists. A request that is policed, refused or never
     answered stores nothing.
   - One copy per protocol per session, replaced, never appended.
   - At most 1024 bytes a copy. A request longer than that keeps its
     first 1024 bytes and is counted (`request-truncated` on the
     protocol's counters).

   The worst case is the session limit times the copies a session
   holds, at most 2 KB for a dual-stack IPoE session: about 200 MB at
   100,000 sessions, in the journal and in Redis.

3. **What reads it.** A release, or a configuration change, that needs
   a field of the request reads it from these bytes, through the
   protocol frontend that owns the format (rule 6: a frontend parses
   its own protocol). The parsed fields stay where they are. Code that
   reads a field handles a session whose evidence has no request, a
   session admitted before this release, as one whose request lacked
   the field.

4. **Who sees it.** The bytes are the subscriber's own request, which
   is what the parsed evidence already holds in part: the journal,
   Redis and a CP's replica carry them as they carry the evidence. They
   are not in the management model's state and are not sent to a user
   plane. A resilience group's projection does not carry them.

5. **Proof.** A lab case brings IPoE, PPPoE and L2TP sessions up, then
   restarts the control plane as a build that reads a field the first
   did not, and checks that field for every session with no renewal
   and no reconnect.

## Consequences

- A field added later reaches every session at once, with no outage.
- The journal and Redis grow by up to 2 KB a session, bounded and
  known in advance.
- A subscriber's raw request is kept for the session's life, where
  before only the fields read from it were. The docs say so.

## Alternatives considered

- **Wait for renewals:** works for DHCP alone, and only after half a
  lease; PPPoE and L2TP would need every subscriber reconnected.
- **Keep every request a session sends:** grows with what a subscriber
  sends, the flood this must not allow.
- **Parse every option and tag into fields now:** guesses at what a
  later release will need; whatever is missed is gone.
