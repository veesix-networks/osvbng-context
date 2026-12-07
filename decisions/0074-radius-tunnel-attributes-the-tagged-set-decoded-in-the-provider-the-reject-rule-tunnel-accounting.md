# ADR 0074 - The RADIUS tunnel attributes: the tagged set decoded in the provider, the Reject rule, tunnel accounting on the session's records

- Status: Accepted (2026-12-01, Brandon: Q1 to Q4, Q24, Q25, Q27 and
  Q28 of the grilling for vbng #539, through the question tool, every
  recommendation taken)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0079 point 14 (point 8's open question: a
  handed-off session carries the policers, the scheduler and the
  rate VSAs of a terminated one and is counted as its PppoeSession;
  every L3 service of the profile is not applied and is never a
  refusal); the amendment of 2026-12-06 below (vbng #562)
- Issue: vbng #539
- Research: research/l2tp.md, "Tunnel and session policy", the
  L2TP-RAD rows and the appendix on rfc2868, rfc2867 and rfc2809;
  research/radius.md, "The tunnel attributes"
- Amends: ADR 0033 (the Accept's reader table and the accounting
  attribute list gain the tunnel attributes)
- Ledger: RAD-66 to RAD-70 (research/radius.md), L2TP-RAD-1 to
  L2TP-RAD-31, L2TP-RAD-51

## Context

Without this decision a LAC has no way to learn from AAA where a
subscriber goes. The RADIUS provider counts every Tunnel attribute as
unknown and skips it (internal/cp/aaa/radius/accept.go), `AuthResult`
has no tunnel set, and v0 never decoded rfc2868 either, so every v0
LAC suite ran local authentication. ADR 0071 gave `AuthResult` a
generic tunnel set and left its decoding here.

Three facts of the tree shape the decision. Tunnel-Password is hidden
with the shared secret and the Request Authenticator (rfc2868 3.5),
and the provider's exchange does not keep the request once the reply
is verified. Accounting is a fixed attribute list per subscriber
session, sent to the session's radius policy group; the only record
with no subscriber is Accounting-On, and there is no accounting
profile. Replies are already gated by the server group's
`require-message-authenticator`, default true.

rfc2868 leaves two things unsaid: what an Accept that mixes tagged
and untagged tunnel attributes means, and what to do with a set that
is unusable for a reason other than its Tunnel-Type. No vendor text
in the corpus answers either.

## Decision

**The RADIUS provider decodes the rfc2868 attributes into the tunnel
set of `AuthResult`, one set per Tag, drops a set it cannot use and
treats an Accept with no usable set as an Access-Reject. Tunnel
accounting rides on the session's own records, with the per-link
records behind one leaf.**

1. **Where.** The provider decodes, because only it holds the secret
   and the request (RAD-69). Its exchange keeps the Request
   Authenticator until the Accept is read. A set carries the
   Tunnel-Type, the medium, both endpoints, the password, the
   Private-Group-ID, the Assignment-ID, the preference and both
   Auth-IDs. The set is typed by Tunnel-Type and nothing in the core
   names a tunnel protocol (ADR 0071 point 3).
2. **Tags** (RAD-66, L2TP-RAD-1, 2, 8). Attributes with the same Tag
   from 0x01 to 0x1F are one set. Untagged attributes (Tag 0x00, or a
   string attribute whose first octet is above 0x1F and is therefore
   the string's first octet) form one set of their own. They are
   never defaults for the tagged sets: the RFC does not say so and
   nothing is guessed. A Tunnel-Password whose Tag is outside 0x01 to
   0x1F belongs to the untagged set (rfc2868 3.5, "the Tag field
   SHOULD be ignored").
3. **A usable set.** A set is usable when its Tunnel-Type has a
   handoff provider (L2TP, value 3), it has a Tunnel-Server-Endpoint
   that is a dotted-decimal IPv4 address or an IPv6 literal (an FQDN
   is refused in the first build, research/l2tp.md), its
   Tunnel-Medium-Type agrees with the literal or is absent, in which
   case the literal's family is taken, its Tunnel-Client-Endpoint is
   absent or is the group's local address in the tunnel's instance
   (ADR 0069 point 3), and its Tunnel-Password, when present, decodes
   (a salt with the most significant bit set, a Data-Length within
   the value). An unusable set is dropped with a counter and a
   sampled log line that names the reason, never the password.
4. **The Reject rule** (RAD-67, L2TP-RAD-4, L2TP-RAD-5). An Accept
   that carries tunnel attributes and no usable set is treated as an
   Access-Reject through the provider's existing "accept treated as a
   reject" path. This goes past rfc2868 3.1, which requires it only
   when every Tunnel-Type is unsupported. A usable set that reaches a
   frontend with no handoff (IPoE, an LNS session, a circuit that is
   not a LAC) is the same Reject, made by the pipeline (ADR 0071).
5. **Order.** The sets are handed over sorted by Tunnel-Preference,
   lowest first, an absent preference last. What happens among equal
   preferences is ADR 0076.
6. **Tunnel-Password** (RAD-69, L2TP-RAD-11, 12, 21). Decoded per
   rfc2868 3.5 and held as the tunnel's secret. It is used whenever
   the reply was accepted: the server group's
   `require-message-authenticator` is the one rule for a reply's
   integrity, and there is no second switch for this attribute. It is
   never logged, never in the state tree and never in a journal
   record.
7. **The names** (RAD-70, L2TP-RAD-13 to 19). Tunnel-Client-Auth-ID
   replaces the profile's Host Name for that tunnel. When
   Tunnel-Server-Auth-ID is present the LAC requires the SCCRP's Host
   Name to equal it; a different name is a failed tunnel
   authentication, answered with a StopCCN, and the next LNS is tried
   (ADR 0076). Tunnel-Assignment-ID names the tunnel (L2TP-RAD-16;
   the key is ADR 0076's). Tunnel-Private-Group-ID is sent to the LNS
   as the Private Group ID AVP.
8. **What else the Accept may say.** With a usable set the address
   assignment attributes are ignored and counted (L2TP-RAD-51, a
   MUST). Session-Timeout, Idle-Timeout, Class, User-Name and
   Acct-Interim-Interval apply as to any session. Which service
   attributes a handed-off session can carry depends on what the
   bridge forwards and is the plugin ADR's question, not decided
   here.
9. **Hints in the Access-Request.** A LAC sends none: it does not
   know the tunnel before the Accept. An LNS adds Tunnel-Type,
   Tunnel-Medium-Type, both endpoints, Tunnel-Client-Auth-ID (the
   LAC's Host Name) and Acct-Tunnel-Connection to the Access-Request
   of an LNS session, always, so its AAA can authorise by the LAC.
10. **Accounting** (L2TP-RAD-22 to 31). The Start, Interim and Stop of
    a LAC or an LNS session gain Tunnel-Type, Tunnel-Medium-Type,
    Tunnel-Client-Endpoint, Tunnel-Server-Endpoint,
    Acct-Tunnel-Connection (the Call Serial Number, rfc2867 sec 2),
    Tunnel-Assignment-ID, Tunnel-Private-Group-ID and both Auth-IDs,
    each when held. Tunnel-Password and Tunnel-Preference are never
    sent (L2TP-RAD-31). Tunnel-Link-Start and Tunnel-Link-Stop are
    sent per session when the radius policy's `tunnel-link-records`
    leaf is true; it defaults to false, and they go to the session's
    accounting group through the record path every session has.
    Acct-Tunnel-Packets-Lost is not sent: nothing counts lost data
    packets when sequencing is off.
11. **Deferred.** Tunnel-Start, Tunnel-Stop, Tunnel-Reject and
    Tunnel-Link-Reject: all MAY, none has a subscriber, so none has a
    policy or a record path. Reopened by an operator whose billing
    reads per-tunnel records. This narrows the note's table, which
    listed Tunnel-Start and Tunnel-Stop. The FQDN endpoint (a SHOULD)
    stays the note's recorded gap.
12. **Other providers.** A LOCAL user names a tunnel set by leafref
    (ADR 0075). The HTTP provider returns no set until its design
    names a form. A CoA or Disconnect that carries tunnel attributes
    is answered Unsupported-Attribute, as today.

### The five questions

- A second access protocol: the set is on `AuthResult` and any
  frontend that hands off reads it; the decoder knows no frontend.
- A second transport: a second tunnel protocol is a second
  Tunnel-Type with a provider; the decoder reads every type and the
  usable test asks the registry.
- A non-VPP UP: nothing here reaches a UP.
- Hardcoded policy: none. The refusals are refusals. The one new
  leaf, `tunnel-link-records`, defaults to the behaviour before it.
- Backup here, active elsewhere: the set is read once at admission
  and the session's group was chosen before AAA (ADR 0065). Nothing
  in it is per member. The accounting attributes are the tunnel's
  identity, the same on every member.

## Consequences

- `AuthResult` gains the tunnel set and the provider's exchange
  returns the request with the reply. The Accept's known list and the
  accounting list each grow by the attributes above.
- osvbng-radius gains `tunnel-link-records` on the policy and counters
  for dropped sets by reason.
- RAD-66 to RAD-70 leave "deferred" and name this ADR.
- An Accept with a broken backup set still serves the subscriber on
  its good set. An Accept whose only set is broken refuses the
  subscriber, with the reason counted.
- The lab proof is tests/<nn>-l2tp-radius: preference, tags, a
  dropped set and Tunnel-Password from FreeRADIUS.

## Alternatives considered

- **Untagged attributes as defaults for every tagged set:**
  friendlier to a server that mixes, and our reading, not the RFC's.
- **A mixed Accept as a Reject, or any unusable set as a Reject:**
  one stray attribute, or a misconfigured backup LNS, refuses a
  subscriber whose primary is fine.
- **Tunnel-Password only from a reply with a verified
  Message-Authenticator:** a second integrity rule for one attribute,
  and a set that silently loses its tunnel authentication.
- **Server-Auth-ID recorded and never compared:** v0's behaviour; the
  attribute then means nothing.
- **Per-tunnel accounting records now:** a record with no session,
  journaled and retried on its own path, for a MAY nobody has asked
  for.
- **Decoding in the l2tp component:** it holds neither the secret nor
  the Request Authenticator.

## Amendment (2026-12-06, vbng #562): as built

Five points the build found. The first Brandon decided through the
question tool on 2026-12-06, the recommendation taken; the others
follow from the points above and record where the code put them.

13. **A tunnel terminator follows rfc2868 3.1.** Point 4 made any
    tunnel set on an LNS session a Reject. Once point 9 sends
    Tunnel-Type in the LNS's Access-Request, a server that echoes it
    back in the Accept would refuse every subscriber. On a session
    that arrived through a tunnel, an Accept whose Tunnel-Types
    include the protocol in use is accepted, its tunnel attributes
    ignored and counted and its addresses kept; an Accept whose every
    Tunnel-Type is another protocol is the Reject 3.1 asks for. Point
    4 stands for every session that arrived on no tunnel.
14. **The session's tunnel is a generic record, `TunnelAttributes`.**
    Point 10's attributes are field 57 of the session context, in
    rfc2868 and rfc2867 terms, written by the l2tp component for both
    roles and read by the RADIUS provider, which reads no L2TP
    evidence (rule 9: a second tunnel protocol writes the same
    record). The LNS's Access-Request hints of point 9 travel as
    `Evidence.Tunnel`, a `TunnelSet` with the new `Connection`
    member, Acct-Tunnel-Connection, which an answer never sets.
15. **A handed-off session's Start waits for its tunnel.** Commit
    installs a LAC session before the LNS is chosen (ADR 0071 point
    4), so a Start sent there would name no tunnel. The core holds
    the Start of a session with a handoff tunnel type and no tunnel
    until the provider's Established writes it, and sends it then. A
    session that ends before its far end answers has its Stop alone,
    with the cause.
16. **A Tunnel-Link record rides on its session's record.** The
    Tunnel-Link-Start is sent after the session's Start and the
    Tunnel-Link-Stop after its Stop, to the same group, and the core
    is told of the Start or the Stop only when both were
    acknowledged; a lost link record is retried alone. The journal's
    pending state then covers both, so a replay or a repeated Stop
    sends neither twice. The unusable-set counters of point 3 are
    reasons in osvbng-radius's drops list ("tunnel set dropped, ..."),
    and so are the attributes point 8 and ADR 0079 point 14 ignore.
17. **Where the usable test sits.** The provider asks the pipeline's
    registry for the Tunnel-Type (`Pipeline.HandsOff`) and checks the
    server endpoint, the medium and the password. Whether a
    Tunnel-Client-Endpoint is the group's local address is the l2tp
    component's test at the call, which alone knows that address
    (ADR 0069 point 3); the provider checks only that it is an
    address of the set's family. A set that repeats an attribute
    under one Tag, or an integer attribute whose Tag is above 0x1F,
    is no tunnel the RFC describes and is dropped by name. On a LAC,
    Tunnel-Server-Auth-ID in accounting is the name the tunnel was
    opened under, not the joining session's set, since the server
    name is no member of the tunnel key (ADR 0076 point 3).
