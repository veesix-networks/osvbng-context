# ADR 0061 - NETCONF is a Go frontend over the config datastore: a private candidate per session, a global running lock every frontend honours, :writable-running as one transaction per RPC, the impact acknowledgement as an osvbng capability, SSH with the gNMI users and OpenSSH keys, XML through a goyang-driven codec

- Status: Accepted (2026-11-18, Brandon, twelve decisions from
  research/netconf.md's options, every recommendation taken)
- Date: 2026-11-18
- Deciders: Brandon
- Issue: vbng #442
- Amends: ADR 0019 (the alternatives entry "Adopt a NETCONF/YANG
  stack such as sysrepo and netopeer2: rejected for now ... revisited
  at M2" is decided here; the Frontends bullet's "later frontend over
  the same datastore" is this frontend)

## Context

TR-459 makes NETCONF the one mandatory protocol on the Mi: R-76 (the
DBNG-CP MUST support NETCONF for integration with EMS), R-59
(operational state retrieval in XML via NETCONF) and R-62 (publishing
of state in XML via NETCONF); RESTCONF is SHOULD (R-60, R-63, R-77).
ADR 0019 built the datastore (candidate and running as schema-valid
trees, one candidate per principal, generations, rollback as a
forward commit, confirmed commit with a token, verifiers, the impact
classes of ADR 0022) and gNMI as its first frontend with the mi
service's transaction verbs for the CLI, deferred NETCONF to M2 as an
open MUST, and deferred the make-or-take choice to this ADR. Work
package 8 closed on 2026-11-19 and the todo queue's next item is this
one.

research/netconf.md read rfc6241, 6242, 6243, 6022, 8525, 7950's XML
rules and TR-459 5.3 into a 69-row NC ledger, the NMDA (rfc8342,
8526), notification (rfc5277, 8639, 8640, 8641, 6470), NACM
(rfc8341), TLS (rfc7589), call home (rfc8071) and RESTCONF (rfc8040)
texts beside them, the code the frontend sits on (`internal/cp/
config`, `internal/cp/gnmi`, the mi service), every Go NETCONF stack
on GitHub and the sysrepo stack at source, the three BNG operating
systems' NETCONF guides, and the clients a lab can drive. What it
found that forces the decisions below:

- No Go library implements the server side of rfc6241 above the
  session layer. The clients (nemith/netconf, scrapligo, go-netconf)
  have no server; the two session layers (andaru, damianoneill) are
  framing and hello; freeconf/netconf and sonic-netconf-server stop at
  get and get-config with candidate, lock, commit, validate and the
  confirmed commit on their TODO lists. goyang has no encoder, ygot
  has no XML.
- sysrepo with netopeer2 is the full surface on day one, as four C
  libraries with their own datastores (startup, running, candidate,
  operational), no Go binding, authentication in its own
  ietf-netconf-server tree, and no impact-acknowledgement gate: a
  disruptive edit would commit in sysrepo and be refused by us,
  leaving two runnings apart, and every generation gNMI or the CLI
  commits would need writing back.
- rfc6241 8.3.1 allows the candidate to be shared or private and all
  three BNG vendors offer a private, session-scoped copy of running
  (Junos `private`, IOS XR per client, SR OS `urn:nokia.com:nc:pc`);
  7.5 makes a lock on running block every other path that modifies
  it, CLI and SNMP named, which here means gNMI Set, the mi Commit
  and the CLI.
- ncclient's `edit_config` and Ansible's `netconf_config` default
  their target to running; Cisco advertises :writable-running, Juniper
  and Nokia refuse it.
- Every osvbng commit carries the acknowledged impact classes and a
  message (ADR 0022, CFG-45); rfc6241's commit has no element for
  them; rfc6243 shows the shape of augmenting the operations' inputs
  from a capability.
- The datastore already has the confirmed commit rfc6241 8.4
  describes (timeout, follow-up, token, cancel, revert on restart,
  CFG-40); the tree already distinguishes a set leaf from an unset one
  (rfc6243's `explicit` mode); the operational assembly of ADR 0044
  is already NMDA-shaped.

## Decision

**NETCONF is a second Go frontend, `internal/cp/netconf`, over the
same datastore, state assembly and authenticator the gNMI frontend
uses, built here, not taken. A NETCONF session edits a private
candidate of its own over the datastore's per-principal candidate; a
lock on running is a datastore lock every frontend's commit honours;
an edit-config on running is one transaction per RPC; the impact
acknowledgement and the commit message ride an osvbng capability that
augments commit and edit-config; the transport is the SSH subsystem
on x/crypto/ssh with passwords from the gNMI users file and public
keys from OpenSSH authorized-keys files; the tree is encoded in XML
by a goyang-driven codec beside the JSON one, filtered by subtree.
NMDA, XPath, notifications, NACM, TLS, call home and RESTCONF wait,
each with its reason in the ledger.**

1. **Build, in Go, over our datastore** (research/netconf.md Options
   1). The netconf component (rule 7) imports `config`, `component`,
   `bus` and the IETF modules it owns and nothing from `gnmi`; the
   arch check enforces the import rule. sysrepo and netopeer2 are
   rejected: a second datastore and a second truth whose
   reconciliation with ours is the hard part of the work, the C
   dependency ADR 0019 refused, two user stores, and a C process in
   the component model. The condition that reopens the alternative is
   an EMS that needs the full rfc8639 and rfc8341 surface before the
   second issue (point 10) can ship it. No Go library is taken: there
   is nothing above the session layer to take, and a framer is a day
   of code we would own anyway.
2. **A private candidate per session** (Options 2; rfc6241 8.3.1
   allows it, Junos, IOS XR and SR OS offer it). The datastore
   candidate is keyed `netconf/<session-id>`, opened lazily by the
   first operation that names `<candidate/>` as a copy of running at
   that moment, committed under the SSH username as the generation's
   principal with frontend `netconf`, discarded by discard-changes,
   commit, close-session, kill-session and the release of a candidate
   lock (8.3.5.2). A stale candidate (running moved under it) fails
   `operation-failed` with error-app-tag `candidate-stale` and the two
   generations in error-message, and is kept for the client to
   inspect, discard and re-edit, as the CLI's is (GL-16: never a
   merged surprise). The one datastore change: the candidate's key
   and the recorded principal come apart (`Enter(key)`,
   `CommitRequest.Principal`; today `Commit` looks the candidate up by
   the principal). `:startup` and `:url` are not advertised: running
   persists as generations (ADR 0050 point 2) and the chart seeds the
   first one (ADR 0050 point 4), so copy-config and delete-config
   accept `<candidate/>` and `<running/>` only.
3. **A global lock on running, in the datastore** (Options 2;
   rfc6241 7.5). `Datastore.Lock(owner)` and `Unlock(owner)`; a
   commit, a Transaction and a Rollback whose request does not carry
   the lock owner are refused while the lock is held: gNMI Set and the
   mi Commit answer FailedPrecondition naming the holding session,
   NETCONF answers `in-use` (8.3.4.1) and a second lock `lock-denied`
   with the holder's session-id in error-info (Appendix A). The lock
   is refused while another session's confirmed commit is pending
   (7.5) and released by unlock, close-session, kill-session and the
   connection's loss (2.1). No lock timeout and no idle timeout are
   invented (rule 8a): kill-session from another session breaks a
   dead client's lock, the tool 7.5 names. A lock on a private
   candidate is granted unless the candidate holds uncommitted
   changes, and its release discards them (7.5, 8.3.5.2).
4. **:writable-running, one transaction per RPC** (Options 3). An
   edit-config or copy-config with `<running/>` as target is one
   `Datastore.Transaction`, the path a gNMI Set takes: validated and
   committed atomically or refused, one generation per RPC, under the
   running lock. ADR 0019's "no frontend bypasses the transaction"
   holds because the transaction is what the RPC runs. Advertised so
   ncclient's and Ansible's default target works; the multi-RPC edit
   is what the candidate is for.
5. **The confirmed commit maps onto the token datastore with no
   change** (Options 4; rfc6241 8.4). `<confirmed/>` without persist
   generates the token and holds it on the session; the confirming
   `<commit/>` is `Confirm`, a confirming commit with changes is a
   `Commit` with the token (8.4.1 "MAY introduce additional
   changes"), the follow-up resets the timer, the session's close,
   kill or connection loss before confirmation cancels; with
   `<persist>` the token is the persist value and `<persist-id>` on
   any session is it; `<cancel-commit>` is `CancelCommit`; another
   session's commit while one is pending is `in-use`; the restart
   revert is CFG-40's. `:confirmed-commit:1.1` is advertised with the
   600 s default.
6. **The osvbng commit-options capability** (Options 4; ADR 0022,
   CFG-45). `urn:v6n:osvbng:netconf:capability:commit-options:1.0` in
   the hello, with a `osvbng-netconf` module augmenting `/nc:commit/
   nc:input` and `/nc:edit-config/nc:input` with `acknowledge-impact`
   (a leaf-list of the impact classes) and `message`, the shape
   rfc6243 5 uses for with-defaults. A commit or a running edit-config
   that touches a disruptive change without its acknowledgement fails
   `operation-failed` with error-app-tag `impact-unacknowledged` and
   the entities that would drop in error-info, the gNMI
   FailedPrecondition's words. A NETCONF commit never acknowledges
   everything by default: an EMS typo must not drop every session.
7. **:validate:1.1 and :rollback-on-error** (Options 5; rfc6241 7.2,
   8.5, 8.6). `<validate>` of the candidate is `Datastore.Validate`;
   of inline config, the same validation over a tree built from the
   XML (an exported `ValidateTree`, today unexported); every error is
   one rpc-error with its error-path. On a candidate target
   test-then-set validates what an edit can validate alone (the
   schema's typing at edit time), the verifiers run at validate and
   commit, as Junos and SR OS do; error-option is honoured literally
   on the candidate (stop-on-error leaves the earlier operations
   applied, rollback-on-error edits a clone and swaps it in,
   continue-on-error answers with every error); on running every
   option leaves running unchanged because the transaction fails
   whole.
8. **XML through a goyang-driven codec, subtree filtering first**
   (Options 6; rfc7950 7.1.3 and the XML encoding rules, rfc6241 6,
   rfc6243). `Tree.EncodeXML` and `DecodeXML` beside `EncodeJSON` and
   `DecodeJSON`, the same walk of `Node` and `yang.Entry` with the
   module's namespace as the element's and the lexical value as its
   text, the edit-config `operation` attribute surfacing as a
   per-element annotation; `encoding/xml` for tokens, nothing new in
   go.mod for the data path. Subtree filtering (6.4.1 to 6.4.8) is the
   mandatory base of get and get-config and ships first; `:xpath` is
   deferred (NC-37) with antchfx/xpath as the study for its own issue
   once tests/34 shows which forms the clients send, and the day it is
   chosen is the day schema.go's refusal of `must` and `when` is
   revisited (research/yang-modeling.md). with-defaults is advertised
   as `basic-mode=explicit&also-supported=report-all`: the stored tree
   holds explicit nodes only, which is rfc6243's explicit mode; gNMI
   Get keeps reporting defaults in use (CFG-13), the two frontends
   differing by specification.
9. **The SSH subsystem on x/crypto/ssh, the gNMI users, OpenSSH
   keys** (Options 7; rfc6242, rfc6241 2.2). One new dependency,
   `golang.org/x/crypto/ssh`, no wrapper: the `netconf` subsystem
   request is answered and `shell`, `exec`, `pty-req` and every other
   subsystem refused; port 830 by default, configurable. The NETCONF
   username is the SSH username and the generation's principal, so the
   principal space is the gNMI listener's: passwords from the users
   file's `user:password` entries (tokens do not apply to SSH), public
   keys from an OpenSSH `authorized_keys` file per user under a
   directory the CP is given and the chart mounts as a Secret (the
   format every operator and EMS produces, nothing of ours), the host
   key from a Secret the operator generates once and never by the CP
   at start (a key that changes per restart teaches operators to
   disable host key checking). The listener is off unless the host key
   is given; no insecure mode exists because SSH has none. Every
   authentication outcome, session start and end, lock, commit and
   kill-session is audit-logged with the session-id and the username,
   never the credential (GL-22's rule). TLS (rfc7589, NC-64) and call
   home (rfc8071, NC-65) are deferred until an EMS asks; the listener
   shape (one `net.Listener` per transport handing a framed connection
   to the session layer) keeps TLS a second listener and call home a
   dialer.
10. **ietf-netconf-monitoring and ietf-yang-library as state
    providers, get-schema from the embedded text** (Options 8;
    rfc6022, rfc7950 5.6.4, rfc8525). Both `config false` trees are
    providers (ADR 0044 point 1) the netconf component registers:
    `/netconf-state` (capabilities, datastores with the locks and
    the sessions' candidates, schemas, sessions, statistics) and
    `/yang-library` plus the deprecated `/modules-state`, content-id
    and module-set-id a hash of the sorted module list; `get-schema`
    returns the module text the components embed, `yang` only. The
    IETF data modules the schema gains (ietf-netconf-monitoring,
    ietf-yang-library, ietf-datastores, ietf-yang-types,
    ietf-inet-types) carry no `must`, `when`, `anydata` or `anyxml`
    data node, so the loader accepts them unchanged; ietf-netconf
    and ietf-netconf-with-defaults define operations, not data, and
    are protocol in the frontend. The hello advertises
    `yang-library:1.0`, `ietf-netconf-monitoring` with its revision
    and every osvbng module as `<namespace>?module=<name>&revision=
    <date>`.
11. **Classic get first, NMDA deferred** (Options 9; rfc8342,
    rfc8526, NC-61). `get` is the state assembly over a clone of
    running (gNMI's ALL) in XML through the subtree filter;
    `get-config` is running or the candidate. Every oracle and every
    EMS flow starts there, and get-data on the same assembly is a
    datastore parameter on four operations when it comes; nothing is
    thrown away.
12. **Publication is the second NETCONF issue, carrying both**
    (Options 10; R-62, NC-59, NC-62, NC-63, NC-67). The first issue
    ships retrieval (R-59) and configuration (R-57, R-76) and
    advertises neither notification capability. The second ships
    rfc5277 with the NETCONF stream carrying rfc6470's events (what
    `create_subscription` and every EMS alarm feed expects) and
    rfc8641 YANG-push over rfc8640 for state at a cadence or on
    change (R-61's words), on one `Subscription` abstraction the gNMI
    and NETCONF frontends share, which rule 9 wants anyway;
    tests/35-netconf-notifications is reserved for it.
13. **RESTCONF deferred** (Options 11; NC-66). Every row is a SHOULD,
    gNMI JSON_IETF serves the JSON case (OS-4), no EMS or operator
    has asked, and the frontend seam makes it the same imports with
    HTTP in place of SSH when one does.
14. **The oracle is ncclient, with netopeer2-cli for two cases**
    (Options 12). A Python keyword library under `tests/lib` pinned
    beside robotframework in tests/rf-run.sh's venv drives
    tests/34-netconf against the CP's port 830 with a lab host key the
    suite trusts, never a skipped check; netopeer2-cli in the
    `sysrepo/netopeer2` image proves the hello and chunked framing
    against a second independent implementation and key
    authentication (its scripted mode has no password path). yangcli
    is the reserve for a base:1.0 end-of-message case. bngblaster
    keeps the subscribers online under the suite's get and action
    cases.

## Consequences

- The datastore grows three generic things and no NETCONF
  vocabulary: a candidate key apart from the recorded principal, a
  global lock any frontend can take and every commit honours (a
  future CLI `configure exclusive` takes it too), an exported tree
  validation; and the tree gains an XML codec RESTCONF and any later
  frontend reuse. The gNMI frontend changes in one place: a Set and an
  mi Commit are refused while another frontend holds the lock.
- A new component with its own module (`osvbng-netconf`), two IETF
  state providers, a listener and a flag set (`-netconf-listen`,
  `-netconf-host-key`, `-netconf-authorized-keys-dir`), a chart Secret
  for the host key and one for the keys, documented in the user guide
  with the private-candidate semantics (rfc6241 8.3.1's "specific
  information" the client must have).
- One new Go dependency (`golang.org/x/crypto/ssh`); the Robot venv
  gains ncclient; the lab gains the `sysrepo/netopeer2` image.
- TR-459 R-76, R-57 and R-59 close with the first issue; R-62 and
  R-61's NETCONF half with the second; R-60, R-63 and R-77 stay
  deferred SHOULDs recorded in the ledger. CFG-4 and OS-3 move to
  done naming tests/34 when the first issue merges.
- Resilience (rule 10): a session's candidate, locks and unconfirmed
  token are process memory of the instance it connected to and die
  with it, which is rfc6241 2.1's connection termination and 8.4.1's
  reboot revert, the specified behaviour; generations persist as every
  frontend's do; the backup replica (vbng #276) serves the same
  running and no other instance's candidate or lock until candidates
  move to Redis, the day the design doc already names. There is no
  NETCONF-specific HA path; tests/34's resilience case is a CP restart
  under an open session with a lock, a candidate and a pending
  confirmed commit.
- Deferred with the condition that reopens each: `:xpath` (a client
  that sends it), NMDA (an EMS that needs get-data), NACM (a second
  role, with GL-12's read-only users), TLS and call home (an EMS that
  asks), RESTCONF (a client that asks), `:startup` and `:url` (never:
  running persists as generations).

## Alternatives considered

- **sysrepo and netopeer2 beside the CP:** a second datastore and a
  second truth, four C libraries on the CP's restart path, no impact
  gate, two user stores, every generation written back; rejected,
  with the reopening condition recorded in point 1.
- **A Go server library:** none exists above the session layer;
  rejected because there is nothing to take.
- **libyang for the XML through cgo:** a C dependency for one encoder
  goyang's entries already describe; rejected.
- **One shared candidate with locks:** a new datastore object, one
  session's commit carrying another's half-typed edits, the CLI's
  candidate a second kind; rejected. **Per-user candidates shared
  across a user's sessions:** two EMS connections of one service
  account editing one candidate without a lock; rejected. **Rebasing
  a stale candidate onto the new running:** GL-16's merged surprise;
  rejected.
- **A NETCONF-only lock:** contradicts rfc6241 7.5; rejected.
- **:candidate only:** refuses ncclient's and Ansible's default
  target with `invalid-value` for no gain; rejected.
- **A NETCONF commit acknowledging every impact class:** contradicts
  ADR 0022; rejected.
- **Passwords only, or a key column in the users file:** keys are
  what EMS integrations and operators use, and the column is a format
  of our own (rule 8a); rejected.
- **antchfx/xpath in the first issue; NMDA from the first commit;
  rfc5277 alone for publication; RESTCONF after notifications:** each
  deferred or shaped as the points above say, for the reasons there.
- **The dead Robot ncclient library, scrapligo, netopeer2-cli alone:**
  incomplete, a Go client proving a Go server, no password path;
  rejected as the oracle.

## Amendment (2026-11-27, vbng #512): the CP's own writers under the lock

Point 3 refuses every commit that does not carry the lock owner, and
the CP writes running itself: the Promoter's `active-member` on a
port, a member loss or an isolation (ADR 0046, ADR 0067) and the
Balancer's fill (ADR 0065 point 6). Under a held lock those commits
were refused and the Promoter forgot the promotion: a member lost
while an operator's session held the lock was never failed over.
rfc6241 7.5 leaves no room for the CP to write anyway: "the server
MUST prevent any changes to the locked resource other than those
requested by this session".

Decided by Brandon on 2026-11-27 through the question tool, the
recommendation taken: **the lock is honoured and the promotion is
owed until the lock is released.** A commit of the CP's own that the
datastore refuses stays owed, is warned once per cause naming the
holder, and is made when the lock goes (`Datastore.OnUnlock`) or at
the next member report, while its cause still holds; the Balancer's
fill runs at the unlock as well. The cost is stated: a failover
waits for as long as an operator holds the lock, and 7.5 says such
locks are intended to be short-lived. kill-session remains the tool
for a lock nobody is using.

Rejected: the CP's promotion committing under the lock (it
contradicts 7.5's MUST and makes the holder's next commit stale).
Not taken now: issuing the failover order to the members without
waiting for the configuration write, which would take the traffic
out of the lock's reach and is a change to ADR 0046's shape, to be
researched if a deployment holds locks long enough to matter.

## Amendment (2026-12-02, vbng #541): a secret is read as stored by a principal that may write it

`osvbng:sensitive` said a leaf "is never echoed in configuration
output, logs or events", and the two frontends disagreed about it.
gNMI Get and Subscribe replaced every sensitive leaf with the text
"redacted" (`gnmi/redact.go`, design/pppoe-and-radius.md); NETCONF
get, get-config and the YANG push records returned the value.
Neither had a rule for the way back: a gNMI Set of what a Get
returned stored the text "redacted" as the RADIUS secret, and the
placeholder is not even a value of `client-key`'s type. This ADR
and research/netconf.md decided nothing about it.

The first proposal put to Brandon was the placeholder on both
frontends with a write-back rule (a write that carries the
placeholder keeps the stored value). He challenged the premise:
"Why would you attempt to try to redact stuff from an admin?" and
asked for proof that other vendors do it. The documentation read on
2026-12-02 does not show one that does:

- Junos shows a secret field to a login class that has the `secret`
  permission. A user without it sees `/* SECRET-DATA */` in its
  place, and loading that output back is a parser error (Juniper,
  "access privilege permission bits secret"; P. Shafer, j-nsp,
  2012-08).
- SR OS displays a phrase in its hash2 form and reads it back in
  every form (Nokia, "Hash management per management interface
  configuration").
- IOS XR returns the type 7 or type 6 form of a key.

The norm is the stored value, obfuscated or encrypted, to a
principal that administers the box, and a placeholder only by role.
Not verified: a get-config reply from each of the three on a device;
the statements above are from their documentation.

Decided by Brandon on 2026-12-02 through the question tool, the
second recommendation taken: **a principal that may write the
configuration reads a `osvbng:sensitive` leaf as stored, on every
frontend.**

1. NETCONF get, get-config and the push records stay as they are.
   gNMI Get and Subscribe stop redacting, for the configuration leaf
   and for its `state` re-export alike (this replaces the redaction
   sentence of ADR 0044 point 2 and the "gNMI redacts it" of ADR
   0075's consequences). What is read is a configuration: a
   get-config fed back by copy-config, or a Get fed back by a Set,
   changes nothing, and a backup restores onto an empty CP.
2. `osvbng:sensitive` keeps its other half: the leaf's value is
   written to no log line, event or audit line. The extension's
   description says both halves (osvbng-extensions 0.2.1).
3. Every phase 1 principal is read-write (GL-12), so nobody is
   refused the value today. The placeholder returns with the
   read-only role (NC-39, NC-60, GL-12): a principal without write
   access reads a sensitive leaf as absent or as a placeholder, to be
   decided with that role, and can write nothing, so no write-back
   rule is needed. The write-back rule Brandon chose in the first
   round is dropped with the placeholder it served.
4. The transport is the protection in motion (SSH for NETCONF, TLS
   for gNMI) and the Secret the tree persists in is the protection
   at rest (ADR 0050 point 2), both unchanged.

The cost is stated: a collector that subscribes to the configuration
tree, an EMS archive and a get-config pasted into a ticket hold the
secrets in clear, as they hold a Junos `$9$` or a type 7 string in a
form anybody reverses.

Rejected: the placeholder on every frontend with the write-back rule
(no vendor read does it to an administrator, and a management-API
backup could not restore onto an empty box). Not taken now: an
encrypted stored form that every read returns and every write
accepts, which is what SR OS and Junos do; it needs a key, where the
key lives and how it rotates, and a second input form on every
sensitive leaf, a feature with its own research note. Reopened by a
deployment whose archives or collectors may not hold a secret in
clear.
