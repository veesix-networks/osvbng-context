# Research note: a single-hop BFD session per IPoE subscriber (subscriber liveness)

Written before implementation, per ADR 0024.

- Issue: osvbng #649
- Phase 1 step or work package: none, after v1.0.0
- Feeds ADRs: none yet. The issue asks for one before code: where the
  session runs, what crosses the SCi, the switchover behaviour, the
  profile's leaves, the Acct-Terminate-Cause.

## Question

How does osvbng hold one single-hop BFD session per IPoE subscriber,
as the Passive end, so that the subscriber's liveness is part of its
IPoE session: visible per session, acted on when the profile says so,
and ended with a notice when osvbng ends the session on purpose.
Without it an IPoE session is as alive as its lease: a gateway behind
a dead path keeps its address until T1, osvbng keeps a session and its
accounting for a gateway that left until the lease runs out, and a
gateway that osvbng cleared learns of it at its next renewal (osvbng
#649, Problem).

## Sources read

Spec text, fetched 2026-12-13 into `research/specs/rfc/`:

- rfc5880: 3.2, 4.1, 6.1 to 6.6, 6.8.1 to 6.8.7, 6.8.10 to 6.8.18,
  7 and 9. 4.2 to 4.4, 6.7, 6.8.8 and 6.8.9 read to list them as not
  applicable.
- rfc5881, whole.
- rfc5882: 3.1 to 3.3 and 4.3 (what a client of BFD is told, the
  AdminDown state, the C bit).
- rfc5082: 3 and 5.3 (GTSM, which rfc5881 section 5 and rfc5880
  section 9 point at).
- rfc9747: 2, 4 and 5.
- draft-patterson-intarea-ipoe-health-05 (the latest revision; the
  datatracker lists none after it and it expired on 2019-04-04): 3.1
  to 3.4, 5 and 7.
- rfc2866 5.10 (the Acct-Terminate-Cause values).
- TR-459 issue 2 (`research/specs/tr-459.md`): 4.4 to 4.4.7, 4.5.39,
  R-27 to R-29, R-106 to R-108.

The product, read at osvbng b48e1eb3 with `vpp/` at osvbng-vpp
6c169e3 and `context/` at deef927:

- `vpp/plugins/bng_ipoe`: docs/ARCHITECTURE.md, bng_ipoe_input.c,
  bng_ipoe_encap.c.
- `vpp/plugins/bng_pppoe`: docs/ARCHITECTURE.md, docs/API.md,
  bng_pppoe_echo.c, bng_pppoe_api.c.
- `vpp/plugins/bng_srg`: docs/ARCHITECTURE.md, docs/API.md.
- `vpp/plugins/bng_punt`: docs/ARCHITECTURE.md.
- `api/proto/osvbng/up/v1/`: session.proto, capability.proto,
  reports.proto.
- `internal/cp/pipeline/pipeline.go` (OnSessionEvent),
  `internal/dataplane/vpp/pppoe.go` (onKeepalive),
  `internal/dataplane/vpp/circuits.go`.
- ADR 0021, 0032, 0035, 0036, 0083, 0086, 0105;
  `design/up-contract.md`; `research/control-overload.md`;
  `research/vpp-dataplane-performance.md`.

VPP's own BFD, read from the upstream repository at the tag osvbng-vpp
builds (`VPP_TAG` v26.06, `vpp/build/inner-build.sh:14`; commit
c3200b88): `src/vnet/bfd/` bfd_main.c, bfd_main.h, bfd_udp.c,
bfd_udp.h, bfd.api, and `src/vnet/udp/udp_local.c`. No VPP source tree
is kept on the build host; the clone was read and discarded.

Vendor and oracle documentation is listed with its URLs under
"Oracles and real equipment". FRR's bfdd page at the frr-10.7.1 tag is
in `research/specs/frr/bfd.md`.

## Requirement ledger

Scope of the rows: the Passive end of a single-hop session over IPv4
in Asynchronous mode, with no authentication, no Echo function of its
own and no Demand mode of its own. Rows that fall outside that scope
are listed once each as `n/a` with the reason. BFD-66 onward are the
contract of osvbng #649 and the house rules, which the design must
map as it maps the spec rows.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| BFD-1 | A system taking the Passive role MUST NOT begin sending BFD packets for a session until it has received a BFD packet for that session and so learned the remote discriminator; it MUST NOT transmit BFD Control packets while bfd.RemoteDiscr is zero | rfc5880 sec 6.1, 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "Nothing Is Sent Before The Gateway Speaks" |
| BFD-2 | In the single-hop application both sides of a session MUST take the Active role. The contract of osvbng #649 makes osvbng Passive: a deviation to accept or refuse before code (Options, 1) | rfc5881 sec 3 | n/a | ADR 0109 point 1: osvbng is Passive by decision, a recorded deviation; tests/59 "Nothing Is Sent Before The Gateway Speaks" |
| BFD-3 | There is one session between two systems over a given interface for a protocol, bound to that interface; a packet with Your Discriminator zero MUST be associated with the session bound to the remote system, interface and protocol | rfc5881 sec 3 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("one session a subscriber, found by where the packet came from") |
| BFD-4 | Each session between a pair of systems MUST traverse a separate network-layer path in both directions; BFD for IPv4 and for IPv6 on one path MUST be separate sessions, each carried by its own protocol | rfc5881 sec 2 | done | TestIpoeSessionBfdRefusals (IPv4 only, a session without an IPv4 address refused) |
| BFD-5 | bfd.SessionState and bfd.RemoteSessionState MUST be initialized to Down when the session is created; state variables are never reinitialized afterwards, even if the session fails and is reestablished | rfc5880 sec 6.8.1 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-6 | Each system MUST choose an opaque discriminator per session; bfd.LocalDiscr MUST be unique across all BFD sessions on the system and nonzero, and SHOULD be a random value | rfc5880 sec 6.3, 6.8.1 | done | TestBfdDiscriminatorIsNonzeroUniqueStableAndReleased; TestBfdDiscriminatorIsTheSubscribersAgainAfterItsSessionEnded (ADR 0109 amendment: a keyed draw) |
| BFD-7 | bfd.RemoteDiscr MUST be initialized to zero and MUST be set to zero when a Detection Time passes without a valid packet from the remote system | rfc5880 sec 6.8.1 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Blackhole Takes Both Ends Down After The Detection Time And Recovery Brings Them Up" |
| BFD-8 | bfd.LocalDiag MUST be initialized to zero; bfd.RemoteMinRxInterval MUST be initialized to 1; bfd.RemoteDemandMode MUST be initialized to zero; bfd.DetectMult MUST be a nonzero integer | rfc5880 sec 6.8.1 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-9 | bfd.DesiredMinTxInterval MUST be initialized to at least one second, and while bfd.SessionState is not Up the system MUST set it to not less than one second (the slow rate) | rfc5880 sec 6.8.1, 6.8.3 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("the slow rate while not Up"); TestBfdLeavesAreVerified (neither interval is ever under a second) |
| BFD-10 | Once a packet has been received, session state (timing parameters included) MUST be preserved for at least one Detection Time after the last received packet, whatever the session state; it MAY be kept longer | rfc5880 sec 6.8.1, 6.8.18 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-11 | Reception, first check: a packet whose version is not 1 MUST be discarded, and processing of a discarded packet MUST cease at that point; the checks run in the order of BFD-11 to BFD-20 | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-12 | A packet whose Length field is less than 24 (the A bit clear) MUST be discarded | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-13 | A packet whose Length field is greater than the payload of the encapsulating protocol MUST be discarded | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-14 | A packet whose Detect Mult field is zero MUST be discarded | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-15 | A packet whose Multipoint (M) bit is nonzero MUST be discarded | rfc5880 sec 4.1, 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-16 | A packet whose My Discriminator field is zero MUST be discarded | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-17 | A nonzero Your Discriminator MUST be used to select the session; if no session is found the packet MUST be discarded | rfc5880 sec 6.3, 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-18 | A packet with Your Discriminator zero whose State is not Down or AdminDown MUST be discarded | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-19 | With Your Discriminator zero the session MUST be selected from other fields (source address, interface); when none matches a session MAY be created or the packet MAY be discarded (Options, 2) | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-20 | A packet with the A bit set MUST be discarded while no authentication is in use (bfd.AuthType zero) | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-21 | An accepted packet sets bfd.RemoteDiscr, bfd.RemoteSessionState, bfd.RemoteDemandMode and bfd.RemoteMinRxInterval from its fields, then the transmit interval and the Detection Time are updated, before the state machine runs | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Session Comes Up With The Negotiated Intervals" |
| BFD-22 | A received Final bit MUST terminate a Poll Sequence the local system is transmitting | rfc5880 sec 6.5, 6.8.6 | done | tests/59 "A Timer Change Is A Poll Sequence And The Session Stays Up" |
| BFD-23 | While bfd.SessionState is AdminDown a received packet is discarded | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("a packet for a session that is AdminDown is discarded"): AdminDown is the state of a deleted session's notice and of nothing else (ADR 0109 point 6) |
| BFD-24 | A received AdminDown takes a session that is not Down to Down with bfd.LocalDiag 3 (Neighbor Signaled Session Down) | rfc5880 sec 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Cleared Session Sends AdminDown And Comes Back Up After The Renew" |
| BFD-25 | The state machine: Down and received Down gives Init; Down and received Init gives Up; Init and received Init or Up gives Up; Up and received Down gives Down with bfd.LocalDiag 3; every other pair changes nothing | rfc5880 sec 6.2, 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Session Comes Up With The Negotiated Intervals" |
| BFD-26 | When Demand mode is active on the remote system (its D bit set, both ends Up) the local system MUST cease periodic transmission; when it is not, the local system MUST send periodic packets | rfc5880 sec 6.8.6, 6.8.7, 6.8.14 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-27 | A packet received with the Poll bit set MUST be answered with a packet with Poll clear and Final set as soon as practicable, whatever the transmission timer, the session state or Demand mode; the rate of such answers MAY be limited, and then the advertised Desired Min TX Interval MUST be no less than the interval the limit imposes | rfc5880 sec 6.5, 6.8.6, 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-28 | A packet that was not discarded counts as received for the Detection Time; a discarded one does not | rfc5880 sec 6.8.4, 6.8.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-29 | The Detection Time is the Detect Mult received from the remote system multiplied by the greater of bfd.RequiredMinRxInterval and the last received Desired Min TX Interval | rfc5880 sec 6.8.4 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Session Comes Up With The Negotiated Intervals" |
| BFD-30 | When a Detection Time passes without a received packet and the session is Init or Up, the system MUST set bfd.SessionState to Down and bfd.LocalDiag to 1 (Control Detection Time Expired) | rfc5880 sec 6.8.4 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Blackhole Takes Both Ends Down After The Detection Time And Recovery Brings Them Up" |
| BFD-31 | A change of bfd.DesiredMinTxInterval or bfd.RequiredMinRxInterval MUST initiate a Poll Sequence | rfc5880 sec 6.8.3 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Timer Change Is A Poll Sequence And The Session Stays Up" |
| BFD-32 | When bfd.DesiredMinTxInterval is increased while Up, the transmission interval in use MUST NOT change until the Poll Sequence has terminated | rfc5880 sec 6.8.3 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-33 | When bfd.RequiredMinRxInterval is reduced while Up, the previous value MUST be used for the Detection Time until the Poll Sequence has terminated | rfc5880 sec 6.8.3 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-34 | When the remote system advertises a reduced Required Min RX Interval the new, shorter transmit interval MUST be honoured immediately, the next packet sent as soon as practicable if the new interval has already passed | rfc5880 sec 6.8.3 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-35 | Any other timing parameter change MUST take effect immediately; several changes that each need a Poll Sequence MUST go in a single packet or be separated as 6.8.3 lists | rfc5880 sec 6.8.3 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-36 | A packet MUST NOT have both Poll and Final set; a Poll Sequence MUST ride the scheduled periodic packets, and additional packets MUST NOT be sent for it | rfc5880 sec 6.5 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-37 | Packets MUST NOT be transmitted at an interval less than the larger of bfd.DesiredMinTxInterval and bfd.RemoteMinRxInterval, less the jitter; the interval MUST be recalculated whenever either value changes | rfc5880 sec 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Session Comes Up With The Negotiated Intervals"; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-38 | Periodic transmission MUST be jittered per packet: each interval reduced by a random 0 to 25 percent | rfc5880 sec 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-39 | With bfd.DetectMult equal to 1 the interval between packets MUST be no more than 90 percent and no less than 75 percent of the negotiated interval | rfc5880 sec 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("a Detect Mult of 1 keeps every interval inside 75 to 90 percent") |
| BFD-40 | Packets MUST NOT be transmitted periodically while bfd.RemoteMinRxInterval is zero | rfc5880 sec 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("no periodic packet while the gateway's Required Min RX is zero") |
| BFD-41 | A packet SHOULD be transmitted between periodic transmissions when its contents would differ from the last one sent (other than Poll and Final), to communicate a state change sooner | rfc5880 sec 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-42 | A transmitted packet carries: Version 1; Diag bfd.LocalDiag; State bfd.SessionState; Poll set only during a Poll Sequence; Final set only in answer to a Poll; A clear; D clear (bfd.DemandMode is 0); M zero; Detect Mult bfd.DetectMult; Length 24; My Discriminator bfd.LocalDiscr; Your Discriminator bfd.RemoteDiscr; Desired Min TX Interval and Required Min RX Interval from the state variables; Required Min Echo RX Interval zero | rfc5880 sec 4.1, 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-43 | The C bit is set to 1 only if the implementation continues to function through a disruption of the control plane (Options, 9) | rfc5880 sec 4.1, 6.8.7 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-44 | A system SHOULD advertise the lowest Required Min RX Interval it can under the circumstances, and is committing to receive at the rate it advertises | rfc5880 sec 6.4 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("what is advertised is received"): the lowest value the add takes is the floor of a second (ADR 0109 point 5) |
| BFD-45 | To disable a session administratively the system MUST set bfd.SessionState to AdminDown and bfd.LocalDiag to an appropriate value (Administratively Down, 7, is offered); to enable it, to Down | rfc5880 sec 6.8.16 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Cleared Session Sends AdminDown And Comes Back Up After The Renew" |
| BFD-46 | Control packets SHOULD be transmitted for at least a Detection Time after the transition to AdminDown, so that the remote system learns of it | rfc5880 sec 6.8.16 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Cleared Session Sends AdminDown And Comes Back Up After The Renew" |
| BFD-47 | When the forwarding plane of the local system is reset so that the remote system can no longer rely on the local forwarding state, the system MUST set bfd.LocalDiag to 4 (Forwarding Plane Reset) and bfd.SessionState to Down | rfc5880 sec 6.8.15 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("a session put back after a forwarding plane reset"); TestIpoeBfdAfterADataplaneRestartStartsWithDiag4; tests/59 "A Dataplane Restart Is A Down With Diag 4 And A Recovery" |
| BFD-48 | A system that receives no packet for a Detection Time SHOULD reset bfd.RemoteMinRxInterval to its initial value of 1 | rfc5880 sec 6.8.18 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-49 | A congestion control algorithm SHOULD be used even across a single hop; the means are the Min RX and Min TX intervals, and the operator is required to provision the rates so that BFD causes no congestion of link, I/O or CPU (Options, 10) | rfc5880 sec 7; rfc5881 sec 2 | n/a | ADR 0109 point 5: the profile's intervals with a floor of one second, no adaptive mechanism (Options, 10) |
| BFD-50 | Control packets MUST be sent in UDP with destination port 3784 | rfc5881 sec 4 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-51 | The UDP source port MUST be in the range 49152 to 65535 and MUST be the same for every Control packet of a session; it SHOULD be unique among the sessions of the system, and above 16384 sessions it MAY be reused with the number of uses of one port minimized | rfc5881 sec 4 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-52 | The source port MAY aid demultiplexing, but the mechanisms of rfc5880 MUST ultimately demultiplex a packet to its session | rfc5881 sec 4 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("the source port selects nothing") |
| BFD-53 | With no authentication in use every Control packet MUST be sent with TTL 255 | rfc5881 sec 5; rfc5880 sec 9; rfc5082 sec 3 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-54 | With no authentication in use a received Control packet demultiplexed to a session MUST be discarded if its TTL is not 255 | rfc5881 sec 5; rfc5880 sec 9 | done | osvbng-vpp perf/ipoe-bfd-check.sh |
| BFD-55 | Control packets MUST be transmitted over the one-hop path being protected | rfc5881 sec 6 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-56 | On a multiaccess network Control packets MUST carry source and destination addresses that are part of the subnet | rfc5881 sec 6 | done | TestBfdAddressesAreOfTheSubnetTheLeaseDescribes; osvbng-vpp perf/ipoe-bfd-check.sh ("the addresses are the subscriber's and the one it was given"); a circuit with no subnet (UNNUMBERED_PTP, a relayed lease whose router is outside its mask) by ADR 0109 point 16 |
| BFD-57 | A system SHOULD NOT report a connectivity failure to a client when the local or the remote state becomes AdminDown while that client has an independent means of liveness detection, and SHOULD report one when it has none (Options, 7) | rfc5882 sec 3.2 | done | TestBfdClearBindingDecision |
| BFD-58 | The state transitions of bringing a session up SHOULD NOT cause a connectivity failure notification to the session's clients | rfc5882 sec 3.3 | done | TestBfdClearBindingDecision; tests/59 "Clear-Binding Ends The Session When BFD Leaves Up" |
| BFD-59 | A packet a subscriber sends to its own address on UDP 3785 (an Unaffiliated BFD Echo packet or the draft's health check probe) is looped back by normal IP forwarding, without being intercepted or parsed, and returns with its TTL decremented once (the sender checks for 254) | rfc9747 sec 2; draft-patterson-intarea-ipoe-health-05 sec 3.4, 7 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Probe To The Gateway's Own Address Is Reflected With TTL 254 And Draws No Redirect" |
| BFD-60 | The loop of BFD-59 is not subject to a reverse path check that would refuse a packet whose source is the subscriber's own address arriving from the subscriber | rfc9747 sec 5; rfc5881 sec 2 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Probe To The Gateway's Own Address Is Reflected With TTL 254 And Draws No Redirect" |
| BFD-61 | Authentication: the Authentication Section, its five types and their state variables | rfc5880 sec 4.2 to 4.4, 6.7, 6.8.1 | n/a | the contract of osvbng #649 has no authentication: bfd.AuthType is zero, BFD-20 discards a packet with the A bit and BFD-53 and BFD-54 apply in its place |
| BFD-62 | Demand mode of the local system: setting the D bit, the Poll Sequence as a connectivity check, the Demand mode Detection Time | rfc5880 sec 6.6, 6.8.4, 6.8.14 | n/a | bfd.DemandMode is always 0 (the contract: no Demand mode); the remote system's D bit is honoured by BFD-26 |
| BFD-63 | The Echo function of the local system: sending, receiving and demultiplexing BFD Echo packets, the echo failure, the one second Required Min RX while echo is active, the Echo encapsulation rules | rfc5880 sec 6.4, 6.8.3, 6.8.5, 6.8.8, 6.8.9, 6.8.13; rfc5881 sec 2, 4 | n/a | osvbng sends no Echo packets and advertises Required Min Echo RX Interval zero, which tells the gateway not to send affiliated Echo (rfc5880 sec 4.1, 6.8.6); the loop of BFD-59 is forwarding, not this function |
| BFD-64 | Congestion control across multiple hops, concatenated paths and their diagnostics, tunnels, point-to-point addressing | rfc5880 sec 7, 6.8.17; rfc5881 sec 6, 7 | n/a | the session is single hop on an Ethernet access circuit, which rfc5881 sec 6 treats as multiaccess (BFD-56) |
| BFD-65 | The initiator's rules of Unaffiliated BFD Echo: its session, its TTL 254 check, its field values | rfc9747 sec 2, 3 | n/a | osvbng is device B of rfc9747 Figure 1, the forwarder, and BFD-59 is all that is asked of it |
| BFD-66 | A session exists only for a subscriber whose profile enables BFD; a Control packet from any other source, or on any other circuit than the subscriber's, is dropped and counted, and none creates state | osvbng #649, Exit; BFD-19 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Profile Without BFD Answers None And Still Reflects The Probe"; TestBfdRidesTheEntityOnlyWhereResolvedAndAdvertised; TestBfdOffByDefaultAndTurnedOnByACoA |
| BFD-67 | osvbng answers from the group's gateway address and the group's virtual MAC, the destination the subscriber's leased address | osvbng #649, Exit; TR-459 4.4.6 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "The Answer Comes From The Gateway Address And The Virtual MAC With TTL 255 And One Source Port" |
| BFD-68 | The local Desired Min TX, Required Min RX and Detect Mult are the subscriber profile's, with a floor; no value is built in | osvbng #649, Exit; rule 8a | done | TestBfdLeavesAreVerified; TestBfdProfileDefaultsAreTheSchemas |
| BFD-69 | When osvbng ends an IPoE session on purpose it sends AdminDown with Diag 7 at least three times about a second apart, then deletes the BFD session | osvbng #649, Exit; BFD-45, BFD-46 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Cleared Session Sends AdminDown And Comes Back Up After The Renew" |
| BFD-70 | On BFD Down the profile chooses: report only (the default), or end the IPoE session with a Stop whose cause names it | osvbng #649, Exit | done | tests/59 "A Blackhole Takes Both Ends Down After The Detection Time And Recovery Brings Them Up"; tests/59 "Clear-Binding Ends The Session When BFD Leaves Up"; TestBfdClearBindingEndsTheSessionWithLostCarrier |
| BFD-71 | Per session on gNMI and in the CLI: state, both diags, both discriminators, the negotiated intervals, the detect multiplier, the last change, packets in and out, the down count, and the count of UDP 3785 packets reflected | osvbng #649, Exit | done | TestSubscribersBfdState; tests/59 "The Session Comes Up With The Negotiated Intervals"; TestIpoeBfdStateChangesBecomeSessionEvents |
| BFD-72 | Received Control packets are rate limited per session and per circuit | osvbng #649, Exit; TR-459 R-54 | done | osvbng-vpp perf/ipoe-bfd-check.sh ("a flood of Polls is limited to one in flight"): one packet per session in flight to the main thread; no per-circuit limit, by decision (ADR 0109 amendment) |
| BFD-73 | A member on which the session's group is backup generates no Control packet for it, counts no detection time and reports nothing | TR-459 4.4.1, R-108 by analogy; ADR 0083 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Switchover Is No Down At The Gateway"; TestIpoeBfdGateFollowsTheGroup; TestBfdStateEventsCountOnlyFromTheForwardingMember |
| BFD-74 | A switchover of the group in either direction, inside the bound of Options 8, is seen by the gateway as no Down | osvbng #649, Exit; rule 10; ADR 0021 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Switchover Is No Down At The Gateway" |
| BFD-75 | The session keeps running on the UP while the CP is unreachable | ADR 0086; TR-459 R-106 by analogy | done | tests/59 "The Session Runs On While The Control Plane Is Away" |
| BFD-76 | The UP advertises the function and the CP sets it only toward members that do; nothing that crosses the SCi for it is a node-local handle | up-contract.md rule 5; rule 5; rule 9 | done | TestBfdRefusalNamesEachReason; TestIpoeSessionBfdRefusals |
| BFD-77 | Nothing built for the session takes a packet to UDP 3784 or 3785 that is not a Control packet from a BFD-enabled subscriber to its own group's gateway address: routed BFD on core interfaces and the loop of BFD-59 keep working | osvbng #649, Exit; Findings, 8 | done | osvbng-vpp perf/ipoe-bfd-check.sh; tests/59 "A Probe To The Gateway's Own Address Is Reflected With TTL 254 And Draws No Redirect"; tests/59 "A Profile Without BFD Answers None And Still Reflects The Probe" |

## Findings

### 1. VPP's own BFD (vnet/bfd at v26.06)

Facts, each from the source:

- **No Passive role.** The words passive and active role do not occur
  in the directory. A session in Down or AdminDown sends periodically
  whatever it has received (`bfd_on_timeout`, bfd_main.c:1152-1156;
  `bfd_send_periodic` holds back only for a remote Min RX of zero or
  remote Demand, bfd_main.c:1014-1031).
- **Sessions are created by API only, with the peer named.** A session
  is `bfd_udp_add` with an interface, a local address and a peer
  address (bfd.api:85-104). A received packet with Your Discriminator
  zero is looked up by (RX sw_if_index, destination, source) and, when
  nothing matches, dropped as `BFD_UDP_ERROR_NO_SESSION`; no session is
  created from a packet (bfd_udp.c:1175-1205).
- **The key is (sw_if_index, local address, peer address)**, with the
  interface a u16 (bfd_udp.h:18-28).
- **Transmit goes through a neighbour adjacency.** A single-hop
  session locks `adj_nbr_add_or_lock (peer, sw_if_index)` at creation
  (bfd_udp.c:602) and sends by that adjacency, to ip4-rewrite when it
  is resolved and ip4-arp when not (`bfd_udp_calc_next_node`,
  bfd_udp.c:416-482). The source address is the key's local address;
  the session add does not ask that it be an address of the interface
  (`bfd_udp_validate_api_input` checks the interface exists and the
  families agree, bfd_udp.c:671-709). The Ethernet source is whatever
  the adjacency's rewrite carries, the interface's own address.
- **Receive is a global UDP port registration.** The first single-hop
  session registers UDP 3784 and UDP 3785 with udp-local for the whole
  instance (bfd_udp.c:614-617), and a registration replaces whatever
  node held the port (`udp_register_dst_port`, udp_local.c:447-481).
- **Scale model.** One pool, one hash by discriminator, one timer
  wheel at 1 ms a tick (`BFD_TW_TPS`, bfd_main.h:462), all driven by
  one process node on the main thread (bfd_main.c:1351-1354), all
  under one spinlock. The input node runs on whichever thread received
  the packet and takes that spinlock for every packet
  (bfd_udp.c:1416); state change notifications from a worker go to the
  main thread by RPC (bfd_main.c:613-620). Per session: the
  `bfd_session_t` pool entry (bfd_main.h:76-234), a key hash entry, a
  discriminator hash entry, a wheel entry, four combined counters and
  one adjacency.
- **Events.** `want_bfd_events` and `bfd_udp_session_event`, which
  identifies the session by sw_if_index and the two addresses and
  carries the state (bfd.api:240-262), and an in-process listener
  callback (bfd_main.h, `bfd_notify_fn_t`).
- **TTL and source port.** A single-hop packet whose TTL is not 255 is
  dropped (bfd_udp.c:1103-1113). A source port below 49152 is logged
  and accepted (bfd_udp.c:1115-1119). The source port sent is 49152
  plus the pool index modulo 16384 (bfd_udp.c:159-170).
- **Intervals.** The API refuses only a Desired Min TX below 1
  microsecond and a Detect Mult below 1 (bfd_udp.c:755-764); the slow
  rate is one second (`BFD_DEFAULT_DESIRED_MIN_TX_USEC`,
  bfd_main.h:465). Discriminators are random and checked for
  uniqueness (bfd_main.c:1466-1478). On expiry the remote
  discriminator is zeroed and the session goes Down with Diag 1
  (bfd_main.c:1108-1125).

Against an IPoE subscriber on an osvbng access circuit:

- bng_ipoe has no interface per session, no neighbour and no adjacency
  per session, and no neighbour cache on the access side: "the session
  is the neighbour entry", and a received ARP never creates a binding
  (bng_ipoe ARCHITECTURE.md:13-18, 27-28). VPP's session needs an
  adjacency for the subscriber on the circuit, which would be a second
  neighbour state beside the session, resolved by an ARP exchange the
  access design does not have.
- A frame sent through that adjacency carries the port's MAC. The
  subscriber resolved its gateway to the group's virtual MAC
  (bng_srg ARCHITECTURE.md:129-136, 195-203), and the backup gate of
  ADR 0083 works on the virtual MAC as the frame's source
  (bng_srg ARCHITECTURE.md:379-403): a frame from the port MAC is
  neither the identity the subscriber knows nor gated on a backup.
- A session keyed by sw_if_index and created by API with a known peer
  means one binapi call per subscriber carrying node-local state, and
  no Passive role: VPP would send to every enabled subscriber at the
  slow rate from the install.
- The global registration of UDP 3784 takes the port from routed BFD.
  osvbng's routing BFD is FRR's bfdd on the core interfaces
  (`docker/frr-daemons`: `bfdd=yes`; `design/routing.md`, the `bfd`
  leaves), reached through linux-cp; a VPP node on 3784 at udp-local
  sees those packets first. The registration of 3785 does not touch
  the loop of BFD-59, which is forwarded and never reaches udp-local.
- A spinlock on a worker's per-packet path and state shared between
  the workers and the main thread are what the performance bar bans
  outright ("the per-packet path takes no locks, ever", "every piece
  of dataplane state has exactly one writer",
  vpp-dataplane-performance.md, Concurrency doctrine 1 and 2).

It does not fit. Making it fit means patching VPP: a Passive role,
creation from a packet or a session without an adjacency, a transmit
path through the session's rewrite, a source MAC per session, a
receive path that does not own the port, and per-group gating. That is
a rewrite of its transport half carried as a patch against upstream.

### 2. An offload in osvbng's plugin set (the LCP echo's shape)

How the LCP echo offload works today:

- **The split.** A worker that receives a valid echo stores 1 into one
  flag of the session's echo entry and answers a request in place; it
  never sees the timer (bng_pppoe ARCHITECTURE.md:186-194;
  bng_pppoe_input.c:679). A process node on the main thread ticks a
  timer wheel once a second, exchanges the flag with 0 for every
  session whose timer fired, counts misses, builds the Echo-Request
  from the session's rewrite and hands frames to `interface-output`
  (bng_pppoe_echo.c:1-32, 66-110, 119-186, 289-320). The echo state
  is its own cache line beside the session, which the data path never
  touches (ARCHITECTURE.md:64-66, 274-279).
- **Events.** At the miss limit the plugin sends
  `bng_pppoe_keepalive_event` to every registered binapi client and
  repeats it once an interval while the session stays silent
  (bng_pppoe_api.c:364-386; API.md:91-97). The driver resolves the
  plugin's session to the contract's session id at its own edge, drops
  and counts what it cannot resolve, and emits `SessionEvent`
  `TYPE_KEEPALIVE_TIMEOUT` (`internal/dataplane/vpp/pppoe.go:604-622`;
  reports.proto:184-190). The pipeline drops an event from a member
  that is not the session's active one and ends the session with Lost
  Carrier otherwise (`internal/cp/pipeline/pipeline.go:2272-2281`).
  The UP never ends a session (ADR 0032 point 7; TR-459 4.5.39).
- **Desired state.** The offload is a member of the session entity
  (`LcpEchoOffload`, session.proto:137-148), advertised as
  `Capabilities.lcp_echo_offload` (capability.proto:115-116). The two
  magic numbers are chosen above the UP and "ride the session-context
  record so a restored CP re-asserts them" (session.proto:142-147).
- **Backup.** A session names its group at the add; for a session of a
  group marked backup nothing is sent, an inbound request is dropped,
  and the tick holds the miss state at zero (ARCHITECTURE.md:208-221;
  bng_pppoe_echo.c:139-149; TR-459 R-108).
- **Switchover.** A group leaving backup announces every session with
  its Echo-Request, paced on the wheel under a budget, with the miss
  state starting from zero (ADR 0035; bng_pppoe_echo.c:188-286).

The same shape already exists a second time for IPoE: the neighbour
probe of ADR 0105 is `IpoeSession.neighbor_probe`
(session.proto:215-235), `Capabilities.ipoe_rs_trigger`, a probe from
the group's link-local and virtual MAC on the active member only, and
`TYPE_KEEPALIVE_TIMEOUT` (bng_srg API.md:64-75). A BFD offload is the
third instance, not a new architecture.

What BFD adds to that shape: the received packet carries state (the
remote state, discriminator, intervals, the Poll bit), so a flag is
enough only for the steady state. The performance bar's answer is the
one bng_srg already uses for Router Solicitations: the worker
validates, and what needs the state machine goes to the main thread on
a frame queue, so the session state keeps one writer
(bng_srg ARCHITECTURE.md:89-95; vpp-dataplane-performance.md,
Concurrency doctrine 1 and 4).

### 3. The control plane over the punt path

- A punted packet passes a policer per protocol per thread, a ring of
  4,096 descriptors per thread, the driver's queue of 4,096 frames,
  the CPRi stream and the CP's punt workers, 32 queues of 256 frames
  (control-overload.md, "The punt path and where it drops").
- The default policers are 20,000 packets a second for DHCPv4, DHCPv6
  and PPPoE discovery and 40,000 for PPPoE session and PPP (bng_punt
  ARCHITECTURE.md:165-175). The injected direction has one ring with
  one consumer, VPP's main thread, "control-plane rate" by design
  (bng_punt ARCHITECTURE.md:103-105).
- Measured on 2026-12-09: unpoliced, the control plane set up 2,267
  subscribers a second (M1), and a stop that offered 10,000 frames a
  second for ten seconds overflowed the punt workers and lost 9,603
  releases (M5).

The gateway sends on average 12.5 percent faster than the negotiated
interval (rfc5880 6.8.7), and so must osvbng. At a negotiated one
second:

| Sessions | Punted, packets a second | Injected, packets a second |
| --- | --- | --- |
| 10,000 | about 11,400 | about 11,400 |
| 100,000 | about 114,000 | about 114,000 |

10,000 sessions are a permanent load above the rate that overflowed
the punt workers in a ten second burst, and more than half of a
default policer, forever, through the one consumer of the inject
ring. 100,000 sessions are nearly three times the largest default
policer in each direction. Neither figure was measured for BFD; they
are arithmetic on the measured stages.

Two facts decide it whatever the throughput. Every answer would cross
the CP to UP link, so a CP restart, a takeover or a WAN partition
longer than the gateway's detection time (three seconds at its
defaults) takes every subscriber's session Down at once, against "UP
survivability while the CP is unreachable is a first-class
requirement" (ADR 0086). And TR-459 puts keepalive generation and
processing on the user plane (R-106, 4.4.1), which is why the LCP echo
is where it is.

### 4. Recommendation: where the session runs

**An offload in osvbng's own plugin set, in the LCP echo's shape.**
The reasons, in order: it is the only candidate that sources from the
session's rewrite and the group's virtual MAC and is gated by the
group (finding 1); it keeps running with the CP away (finding 3); it
keeps the hot path as it is; and every part of it has a precedent in
the tree (finding 2).

The smallest form of it:

- **The intercept is in `bng-ipoe-input`**, beside the DHCPv4 client
  redirect that node already has (bng_ipoe ARCHITECTURE.md:173-189;
  bng_ipoe_input.c:408-414): after the source and MAC check has found
  the session, a packet of a session with BFD enabled, UDP to port
  3784, to that session's gateway address, goes to the BFD node.
  Everything else is untouched. This is BFD-77: no registration of
  UDP 3784 at udp-local (it would take routed BFD's port, finding 1)
  and nothing at all on 3785. The cost on the hot path is one more
  test on the UDP branch the node already takes for DHCP, to be
  measured in Clocks/Packet on a release build (rule 4). The packet no
  longer passes ip4-local, so the UDP length and checksum are checked
  there as the DHCP redirect checks them
  (bng_ipoe ARCHITECTURE.md:186-188).
- **The worker absorbs the steady state.** A packet for a session that
  is Up, whose fields equal the last accepted ones and whose Poll and
  Final bits are clear, stores the session's seen flag and is counted;
  the TTL, length and discriminator checks run first. Any other packet
  goes to the main thread on a frame queue.
- **A process node on the main thread owns the state machine**, the
  timer wheel, the periodic transmit built from the session's rewrite
  into `interface-output` (so ADR 0083's gate holds a backup's frames
  without a line of BFD code), the Final answers and the events.
- **The session's BFD state is created by the install**, from the
  entity, not by a packet: the packet path allocates nothing, an
  unknown source cannot create state (BFD-66), and the Passive role is
  then one rule, send nothing while bfd.RemoteDiscr is zero (BFD-1).
- The wheel needs ticks finer than the echo's one second: the jitter
  of BFD-38 is a quarter of the interval.

What it costs is not known until measured: at 100,000 sessions and one
second the process node builds about 114,000 frames a second, where
the echo wheel at its 30 second default builds 3,300. The issue's exit
records the cost at 10,000 sessions; the design should say at what
measured cost the transmit moves to per-worker wheels, and not build
that first (rule 1).

### 5. Resilience: the session across a switchover

What the members see. While a group is active on a member its virtual
MAC is on that member's port, so the gateway's packets reach the
active member and nowhere else (bng_srg ARCHITECTURE.md:129-136). A
backup sends no frame from the virtual MAC (ADR 0083) and must not
generate offloaded control packets (TR-459 4.4.1). A backup therefore
neither hears nor speaks BFD, and a session that counted a detection
time there would always be Down.

A fresh session on the new active member cannot be hitless. With the
gateway at its defaults (1 s, 1 s, 3) and the same in the profile:

- The gateway's detection time is osvbng's Detect Mult times the
  greater of the gateway's Required Min RX and osvbng's Desired Min
  TX: 3 s (rfc5880 6.8.4).
- After the switchover the gateway keeps sending Up with Your
  Discriminator set to the old member's value. The new member has no
  session for it and MUST discard (6.8.6).
- The gateway's state machine has no way out of Up but Down (6.2), and
  it zeroes its remote discriminator only when its detection time
  expires (6.8.1). So at 3 s after the old member's last packet the
  gateway goes Down with Diag 1, and only then sends Down with Your
  Discriminator zero, at the slow rate of 6.8.3: up to a second later.
- The new member answers Init, the gateway goes Up and says so, osvbng
  goes Up: one exchange, since each state change may be sent at once
  (6.8.7).

The gateway sees a Down on every switchover, between two and three
seconds after it and for up to about a second. Speaking first would
not help: the only thing a new session may say is Down, and Up with a
received Down is Down with Diag 3 (6.8.6). The issue's exit ("the
subscriber seeing no Down it should not") rules this option out.

The session must continue, and the least that lets it:

1. **The local discriminator is chosen by the CP and is part of the
   session entity**, projected to every member with the session, as
   the echo's magic numbers are (session.proto:142-147). It is
   protocol identity, the same value on every member, and passes rule
   5's test. The source port, which must not change within a session
   (rfc5881 section 4), is derived from the discriminator by a rule
   the contract states, so it is the same on every member and is not
   carried. The value rides the journal's session record, so a
   restored CP re-asserts the same one and the driver issues no call
   (rule 12).
2. **A backup holds the session and runs nothing**: no transmit, no
   detection time, no event, its counters untouched (BFD-73), as the
   echo holds its miss state at zero.
3. **A group becoming active resumes its sessions.** The detection
   time starts at the activation. Until the first packet arrives the
   session sends nothing (it has no remote discriminator: BFD-1). The
   first valid packet that carries the session's own discriminator in
   Your Discriminator and the state Up is taken as the session being
   Up; the remote discriminator and intervals are learned from it
   (6.8.6) and the answer is sent at once (6.8.7). A packet with Your
   Discriminator zero, or in Down or Init, runs the state machine from
   Down as written.
4. **No runtime BFD state crosses the contract.** The remote
   discriminator, the remote intervals and the session state are
   learned from the gateway's next packet.

The budget. The gateway hears nothing for: the age of the old member's
last packet (up to 1 s), the switchover until the access network
delivers the virtual MAC to the new member, and the wait for the
gateway's next packet (up to 1 s). At 1 s and 3 that leaves between
one and three seconds for the switchover itself, one in the worst
case. In general the bound is Detect Mult times the interval, less
two intervals. The profile's multiplier is the operator's dial: the
gateway's detection time is set by osvbng's values, not its own
(6.8.4). A switchover longer than the bound, an unplanned member loss
for one, is seen as Down by the gateway, correctly: the path was gone
for longer than the two ends agreed to tolerate. The session then
comes back through Down, Init and Up as any session does.

Point 3 is the one place this departs from the letter of rfc5880: a
session that enters Up on a received Up. The reading that supports it:
6.8.1's initial values apply "only at the time that the session ...
is created", the session is the group's and was not created at the
activation, and to the gateway the group is one system (TR-459 4.4:
one user plane is active for a session at a time; 4.4.6: one MAC).
rfc5882 3.3 asks that re-establishing BFD state not perturb the
session's clients. It is a decision for the maintainer (below), and
the alternative that keeps the letter is to carry the state as well
as the discriminator, which costs an event and an entity update per
session per transition.

The other cases:

- **Both members active for a moment** (the overlap of TR-459
  4.5.47.2, as bng_srg ARCHITECTURE.md:204-210 has it): both may
  answer with the same discriminator, port and content. The gateway
  sees duplicates of one session.
- **The CP unreachable, restarted or taken over**: nothing changes on
  the UP; the session runs (BFD-75). Events raised meanwhile are lost;
  the state is read again from the UP afterwards.
- **A dataplane restart on the active member**: the forwarding state
  was lost, which is rfc5880 6.8.15's case. The re-applied session
  starts Down with Diag 4 and resumes nothing (BFD-47). The measured
  restart is about five seconds without forwarding
  (research/up-launch-settings.md), longer than the default detection
  time in any case.
- **Track-logical-port**: the member decides the group's state from
  its link and the same per-group rule applies; nothing is
  protocol-specific.

### 6. The existing reflection, and what could break it

Why a packet to the subscriber's own address on UDP 3785 comes back
today:

- `bng-ipoe-input` finds the session by (circuit, source address),
  checks the frame's source MAC against the session's, and passes the
  packet to the lookup in the session's table
  (bng_ipoe ARCHITECTURE.md:30-35, 171-173;
  bng_ipoe_input.c:333, 383-397, 460). Only DHCPv4 client messages are
  taken out (bng_ipoe_input.c:408-414).
- The destination is the subscriber's own /32, a FIB entry whose DPO
  is the session; ip4-lookup hands it to `bng-ipoe-encap4`
  (ARCHITECTURE.md:32-35).
- The encap node decrements the TTL of a packet the UP did not
  originate and prepends the session's rewrite
  (bng_ipoe_encap.c:162-171, 250-255). A probe sent with TTL 255
  returns with 254, which is what rfc9747 section 2 has the sender
  check; one sent with TTL 1 draws ICMP time exceeded instead.

Nothing in that path knows the port. What a BFD implementation could
break:

- A UDP port registration at udp-local for 3785 does not see these
  packets (they are forwarded, not local) but a registration for 3784
  takes routed BFD (finding 1).
- An intercept in `bng-ipoe-input` keyed on the UDP port alone, or on
  a range that includes 3785, or on port 3784 to any destination,
  would take the probe or a subscriber's transit BFD. The key must be
  the whole of BFD-77: the session's BFD flag, port 3784 and the
  session's gateway address.
- A reverse path check on the access circuit that refuses the
  subscriber's own address as a source would break it (rfc9747
  section 5). The anti-spoof filter is by source and MAC and admits
  it.
- Counting reflections (BFD-71) is a per-session counter on a packet
  whose source and destination are the session's own address and
  whose port is 3785: a compare on a branch, never a change of path.

### 7. Security

- rfc5880 section 9: an attacker in control of the link can drop or
  pass BFD selectively and "this attack cannot be prevented by BFD".
  For lesser attackers there are two mechanisms, GTSM and the
  Authentication Section. On a single link the TTL MUST be 255 on
  transmit and checked on receipt. Random discriminators further
  mitigate replay.
- rfc5881 sections 5 and 9: without authentication, TTL 255 sent and
  required; with the association to the incoming interface this is
  "viewed as supplying equivalent security characteristics to other
  protocols used in the infrastructure".
- rfc5082 5.3: GTSM does not stop an attacker on the link, who "can
  disturb a GTSM-protected session on the same or another interface
  (by spoofing a GTSM peer's address) unless ingress filtering has
  been applied on the connecting interface".

What the contract's protections cover:

- **Off-link senders**: the TTL check (BFD-54).
- **A subscriber spoofing another's address**: the anti-spoof filter,
  which is exactly the ingress filtering rfc5082 5.3 asks for. A
  packet whose source names no session on the circuit, or whose source
  MAC is not that session's, is dropped and counted before anything
  else sees it (bng_ipoe ARCHITECTURE.md:171-173, 190-192; TR-459
  6.8.1.5).
- **State from an unknown source**: none is created (BFD-66).
- **Load**: the per-session and per-circuit limits (BFD-72), and a
  session's own Required Min RX.

What they miss:

- **Demultiplexing by Your Discriminator alone.** rfc5880 6.3 selects
  the session by discriminator only, so a bound subscriber that learnt
  another's discriminator could send Down or AdminDown into that
  session and, under clear-binding, end it. The filter does not stop
  this: the sender's own address is genuine. The offload can close it
  at no cost, because the intercept has already found the sender's
  session: the discriminator must be that session's, or the packet is
  discarded as naming no session (Options, 3).
- **Two hosts behind one subscriber MAC and address** are one
  subscriber to every check here.
- **A subscriber attacking its own session** can only take itself
  down.
- **A flood of valid packets from one subscriber** costs the worker
  the validation up to the limit; where the limit sits relative to the
  checksum is the design's (bng_srg puts the intake limit first,
  ARCHITECTURE.md:89-93).
- **No authentication** means an on-path device between the gateway
  and osvbng (the access network) can forge either end. rfc5880
  section 9 says the same of any such device with or without it.

## Options the spec leaves open, and the choice

1. **The role (BFD-1, BFD-2).** rfc5880 6.1 leaves the role to the
   application and requires one Active end. rfc5881 section 3 then
   says both sides MUST be Active. The contract of osvbng #649 makes
   osvbng Passive. Being Active costs a packet a second to every
   enabled subscriber whether its gateway speaks BFD or not, the case
   6.8.3's slow rate exists to bound; being Passive costs nothing
   toward a gateway that does not, and interoperates with any Active
   peer. FRR offers the same choice for the same reason ("a router
   that acts as the central node of a star network", specs/frr/bfd.md,
   `passive-mode`), while Junos is the Active end toward its DHCP
   clients (below). The failure it admits: a gateway that is itself
   Passive never comes up. Recommended: Passive as the contract says,
   recorded in the ADR as a deviation from rfc5881 section 3 with
   this reason. It is the maintainer's to accept: rule 3 does not let
   a required behaviour be contradicted quietly.
2. **Session creation and its bound (BFD-19).** The spec lets an
   unmatched packet create a session or be discarded. Chosen: never
   from a packet. The BFD state is part of the installed IPoE session
   when the profile enables it, so the bound on sessions is the bound
   on subscribers, and a packet from anything else is dropped and
   counted.
3. **Selecting the session (BFD-3, BFD-17).** Chosen: the session is
   the IPoE session of the packet's source on its circuit; a nonzero
   Your Discriminator must equal that session's local discriminator or
   the packet is discarded. This is 6.8.6's selection within a table
   of one, and it closes the cross-subscriber case of finding 7.
   rfc5880 6.3 lets a peer's source address change mid-session; a
   subscriber's cannot, since the address is the lease.
4. **After the detection time expires on the Passive end (BFD-7,
   BFD-10, BFD-30).** At expiry the state becomes Down with Diag 1 and
   bfd.RemoteDiscr becomes zero in the same instant (6.8.4, 6.8.1),
   and a Passive system MUST NOT transmit with a zero remote
   discriminator (6.8.7). So the Passive end goes quiet: it cannot
   send its Down, at the slow rate or at all, and the gateway learns
   of the failure from its own detection time. VPP's own BFD shows the
   Active behaviour for contrast: it keeps sending Down at the slow
   rate (finding 1). Chosen: quiet, as the text has it. The state may
   be discarded one Detection Time after the last packet (6.8.1);
   chosen: it is kept for as long as the IPoE session is installed,
   which the spec allows ("MAY preserve session state longer") and
   which is what shows the operator a Down session with its diags and
   counts.
5. **The source port (BFD-51).** Chosen: derived from the local
   discriminator, 49152 plus the discriminator modulo 16384, stated in
   the contract so every member and every UP implementation sends the
   same one. Above 16,384 sessions ports repeat, evenly, which the
   spec allows; it is not the strict minimum of reuse, which would
   need an allocator on the CP for no gain the gateway can see.
6. **AdminDown when osvbng ends the session (BFD-45, BFD-46,
   BFD-69).** 6.8.16 asks for AdminDown packets for at least a
   Detection Time; the gateway's detection time is osvbng's Detect
   Mult times the interval, so three packets a second apart at the
   defaults, which is the contract's figure. Diag 7 tells the gateway
   the session was taken down by administration at osvbng and is no
   statement about the path (rfc5880 4.1, 6.2; rfc5882 3.2); what the
   gateway does with it (renew at once) is the gateway's. Two things
   the contract leaves open:
   - *What survives the delete.* The frames are built from the
     session's rewrite, and the session is deleted first. The plugin
     keeps what the three frames need for their few seconds after the
     delete, and a re-add of the same subscriber ends the stint.
     Holding the IPoE session for three seconds instead would hold
     its address and its accounting stop.
   - *Which endings are "on purpose".* The contract names clear,
     Disconnect and session timeout. The session delete on the SCi
     carries no cause. Recommended: the UP sends the stint on every
     delete of a session whose remote discriminator is known, that is
     whenever a gateway is listening, with no cause on the wire. A
     session that is Down has no remote discriminator and gets nothing
     (BFD-1), which covers the ending by BFD Down itself; a gateway
     that released its lease gets a notice it does not need and can
     ignore. The alternative is a cause on the delete. The
     maintainer's to confirm.
7. **A received AdminDown and clear-binding (BFD-24, BFD-57).** The
   session goes Down with Diag 3 either way. rfc5882 3.2 says not to
   report a failure to a client that has another liveness signal, and
   to report one to a client that has none. An IPoE session's other
   signal is its lease. Recommended: a received AdminDown is shown and
   counted and does not trigger clear-binding: a gateway that sends it
   is alive and has said BFD is off on purpose, and ending a live
   subscriber for it is the harm the feature exists to avoid.
   Clear-binding acts on a session that leaves Up by its detection
   time (Diag 1) or on the gateway's Down (Diag 3 after a received
   Down, which says the gateway stopped hearing osvbng). And only on
   leaving Up: a session that never came Up, a gateway without BFD,
   is never cleared (BFD-58; Junos says the same of its clients,
   below). The maintainer's to confirm.
8. **The switchover (BFD-73, BFD-74).** Finding 5: the discriminator
   on the entity, the backup idle, the resume at activation, the bound
   of Detect Mult times the interval less two intervals.
9. **The C bit (BFD-43).** With the offload the session runs through a
   CP outage, so 1 is the true value. rfc5882 4.3 gives the bit
   meaning to graceful restart of control protocols, which a
   subscriber gateway does not run. Recommended: 1, since 6.8.7 says
   to set it when it is true.
10. **Congestion control (BFD-49).** rfc5880 section 7 asks for an
    algorithm even on one hop and names the intervals as its means;
    rfc5881 section 2 puts the provisioning on the operator.
    Recommended: the profile's intervals with their floor, and the
    limits of BFD-72, with no adaptive mechanism, the SHOULD recorded
    as not taken until a measurement asks for it.
11. **The remote system's Demand bit (BFD-26).** The contract says no
    Demand mode, and the gateway sets none, but the MUST is on the
    receiver. Chosen: honoured (no periodic transmit while it is
    active; a Poll is still answered), a few lines in the transmit
    rule and a test with a hand-built packet.
12. **The timers' floor and defaults (BFD-68).** The spec's only floor
    is one second while not Up (BFD-9). "Seconds, not milliseconds" is
    the contract's. The values are the maintainer's (below).
13. **IPv6.** rfc5881 section 2 makes it a separate session. The
    contract names the DHCPv4 gateway address only, and an IPv6
    subscriber's router is the group's link-local from the RA
    (bng_srg ARCHITECTURE.md:148-162). Recommended: IPv4 in this
    issue; the contract's message leaves room for a second family.

## v0 behavior and audited defects

v0 had no subscriber BFD and no IPoE liveness of any kind. Checked,
not assumed: `git grep -il bfd origin/v0` in osvbng finds BFD only as
a routing feature (pkg/config/protocols/bgp.go, isis.go, ospf.go,
ospf6.go, pkg/handlers/conf/protocols/bgp/neighbor_bfd.go, the FRR
templates) and VPP's generated bindings (pkg/vpp/binapi/bfd), which
nothing in the subscriber path calls. There is nothing to port and no
defect list.

## Oracles and real equipment

First-party documentation, read 2026-12-13. Not checked on a device.

- **Junos, DHCP liveness detection.** The router is the Active end:
  "DHCPv4 or DHCPv6 initiates liveness detection checks for clients
  that support BFD when those clients enter a bound state", and
  "clients that do not support BFD are not affected by the liveness
  detection configuration". The failure actions are `clear-binding`
  (the default: the client session is cleared), `clear-binding-if-
  interface-up` (cleared only when the local interface is up, to tell
  a local fault from a host that left) and `log-only` ("a message is
  logged to indicate the event; no action is taken"). BFD and the
  ARP/ND method are mutually exclusive. The page's examples use
  `minimum-interval 45000`, `multiplier 100` and `session-mode
  automatic`; it states no floor, no default interval and no scale
  figure, and the per-statement reference pages for the timers were
  not found.
  https://networkingdocs.hpe.com/documentation/us/en/software/junos/dhcp/topics/topic-map/dhcp-liveness-detection.html
  https://networkingdocs.hpe.com/documentation/us/en/software/junos/subscriber-mgmt-access/topics/ref/statement/failure-action-edit-dhcp-liveness-detection.html
  osvbng's default (report only) is Junos's `log-only`; Junos's
  default is the other one.
- **Nokia SR OS.** No BFD session per subscriber host is documented
  in the ESM chapter. Its liveness check is Subscriber Host
  Connectivity Verification: "SHCV policies are used to control
  subscriber host connectivity verification which verifies the host
  connectivity to the BNG. There are two types of SHCV: periodic and
  event triggered", sent as ARP requests for IPv4 hosts, and a failed
  check under an idle timeout disconnects the host. BFD appears there
  only to protect a subscriber's BGP session ("Fast failure detection
  for ESM dynamic BGP peers using BFD is supported for IPoE and PPPoE
  subscribers", always single hop). The chapter read gives no SHCV
  default interval, retry count or scale.
  https://documentation.nokia.com/sr/26-3/7750-sr/books/tpsda/triple-play-enhanced-subscriber-management.html
- **Cisco.** IOS XE's ISG keepalive for IP subscriber sessions is ARP
  for a directly connected subscriber and ICMP for a routed one, sent
  after the session's upstream traffic has been idle for a configured
  period; the page does not mention BFD. The IOS XR BNG guide's
  chapters on establishing subscriber sessions and on subscriber
  features (release 26.x) do not mention BFD either. No first-party
  page documenting BFD per IPoE subscriber session was found.
  https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/isg/configuration/xe-17/isg-xe-17-book/isg-sess-maint-pol.html
  https://www.cisco.com/c/en/us/td/docs/routers/asr9000/software/26xx/bng/configuration/guide/b-bng-cg-asr9000-26xx/establishing-subscriber-sessions.html
- **FRR bfdd as the lab's subscriber** (specs/frr/bfd.md, 10.7.1, the
  labs' version). A peer is `peer <address> [interface IFNAME]
  [local-address ...]`, single hop unless `multihop`. It is Active by
  default and has `passive-mode` ("will wait for control packets from
  peer before it begins replying"), so both a correct gateway and a
  wrongly Passive one can be played. `shutdown` sends "an
  'administrative down' message". Profiles carry `detect-multiplier`
  (default 3), `receive-interval` and `transmit-interval` (10 to
  4294967 ms, default 300), `echo-mode` (off by default) and `echo
  receive-interval disabled`. `show bfd peer ... json` gives the
  status, both diagnostics, the remote id and the intervals;
  `show bfd peers counters` the packets. It is an implementation
  independent of ours. What it does on a received AdminDown and how
  it words Diag 7 was not read from its source.
- **bngblaster 0.9.30** has no BFD: the word does not occur in its
  sources outside the bundled lwIP PPP code, nor in its documentation.
  Its streams set a destination port, a TTL and a rate per session,
  with a fixed destination address override; whether a stream can be
  sent to each session's own address on UDP 3785, for the reflection
  count at scale, was not established.
- **10,000 Active sessions.** Nothing at hand originates them. bfdd
  would need 10,000 leased addresses and MACs in one namespace, which
  the DHCP client keywords do not give it. The candidates are a small
  generator under `tests/lib` that takes bngblaster's sessions (their
  MAC, tags and address from its control socket) and runs the Active
  state machine over a raw socket, or BFD added to bngblaster
  upstream. Under "Open".

## No-lock-in and resilience answers

- **A second access protocol (PPPoE, L2TP).** The contract's message
  is a BFD member with no IPoE in it, placed on `IpoeSession`; placing
  it on another session kind is additive. In the plugin the state
  machine, the wheel and the frame builder take a rewrite, two
  addresses and a session handle, and live in their own unit with no
  bng_ipoe type in their interface; bng_ipoe supplies the intercept
  and the rewrite. A PPPoE session wanting BFD would add its intercept
  in bng_pppoe and call the same unit. Nothing asks for it today: PPP
  has the LCP echo (R-106). On the CP the pipeline handles the events
  by session id, as it does `TYPE_KEEPALIVE_TIMEOUT`
  (pipeline.go:2272-2281); the profile leaves are the ipoe frontend's.
- **A second transport (VXLAN access).** The intercept runs at the
  IPv4 header on any interface bng_ipoe is enabled on, and the frames
  leave from the session's rewrite on the session's port, as every
  session frame does (bng_ipoe ARCHITECTURE.md:161-163, 203-206).
  Nothing in it names a transport. Not proved in a lab: the exit asks
  tests/51 for one case.
- **A non-VPP UP.** One capability bit, set by a UP that runs the
  session; the CP sets the BFD member only toward members that
  advertise it, the pattern of `ipoe_slaac` (capability.proto:194-200;
  up-contract.md rule 5). What the entity carries is protocol
  vocabulary only: the enable, the three timer values, the local
  discriminator. What the UP reports is the session id with the
  state, the diags and the counters. No sw_if_index, no interface
  name, no pool index (rule 5). Whether a group with a member that
  lacks the bit refuses the profile or runs without BFD is the
  maintainer's (below).
- **Hardcoded policy.** None may be: the enable, the timers, the
  multiplier, the Down action and the cause are profile leaves. The
  floor is the one constant and is the verifier's. RADIUS control of
  any of it is not asked for by the issue and is not proposed.
- **Backup here, active elsewhere, and a switchover both ways.**
  Finding 5. Projected to backup members: the whole entity with its
  discriminator. On group state change: the member leaving active
  stops at once and holds; the member becoming active resumes. Across
  CP failover: the UP runs alone; the discriminator comes back from
  the journal unchanged. No protocol-specific HA path: the gate is the
  group's, as for the echo and the probe.

## Open

Not established by this note:

1. The cost of the offload: Clocks/Packet of the added branch in
   `bng-ipoe-input`, and the main thread's time for the wheel and the
   transmit at 10,000 and 100,000 sessions. Arithmetic only (finding
   4).
2. The time a CP-managed switchover takes from the old member's last
   frame to the new member receiving at the virtual MAC, which decides
   whether the default timers are hitless (finding 5). The measured
   figures in research/switchover-readiness.md are for a returning
   member's routes, not this.
3. What VPP does today with a UDP 3784 packet a subscriber sends to
   its gateway address when nothing listens: dropped, answered with
   ICMP port unreachable, or handed to the kernel by linux-cp, where
   bfdd listens. Not traced; the suite's "a profile without BFD
   ignores 3784" case must pin it.
4. What simulates 10,000 Active peers, and whether bngblaster can send
   the UDP 3785 probe from each session to its own address.
5. Junos's timer floors and scale, Nokia's SHCV defaults, and whether
   any Cisco BNG runs BFD per IPoE subscriber: not found in
   first-party pages.
6. How the gateway of the contract reacts to AdminDown, to Diag 7 and
   to a resumed session. FRR stands in for it in the lab, and its
   handling of AdminDown was not read from source. The gateway's own
   six checks are outside this repository.
   Answered on 2026-12-13: an RDK-B gateway passed them against osvbng
   main (ADR 0109, the amendment "proven against a real gateway"). A
   switchover with that gateway attached has not run; tests/59 runs it
   with bfdd.
7. Whether BFD packets count in the subscriber's accounting octets.
   The frames built from the rewrite bypass the encap node and its
   counters; the received ones pass `bng-ipoe-input`'s counter unless
   the intercept counts them apart, as it does DHCP.
8. Whether rfc5881 section 6's subnet rule (BFD-56) holds for every
   pool shape, that is whether a lease and its gateway address are
   always in one subnet as the DHCP reply describes it.
   Answered on 2026-12-14 (osvbng #655): it does under
   CONNECTED_SUBNET, where the gateway is the circuit's address inside
   the pool's prefix. It does not under UNNUMBERED_PTP (a /32 and a
   router outside it) nor for a relayed lease whose server names one
   of our addresses outside the lease's mask. Those sessions keep BFD
   by decision (ADR 0109 point 16).

## Decisions for the maintainer

Decided by Brandon on 2026-12-13, each as recommended below, and
recorded in ADR 0109. One change to point 6: the leaves are the
service profile's, off by default, and Veesix-BFD in an Accept turns
BFD on or off for one subscriber.

1. Passive, as a recorded deviation from rfc5881 section 3, or Active
   toward every enabled subscriber (Options 1). Recommended: Passive.
2. Where the session runs. Recommended: the offload of finding 4.
3. The switchover: the discriminator on the entity and the resume rule
   of finding 5, with its reading of rfc5880 6.8.1, or state carried
   through the CP. Recommended: the resume rule.
4. Which deletes send AdminDown (Options 6). Recommended: every delete
   of a session whose gateway is listening, no cause on the SCi.
5. Whether a received AdminDown triggers clear-binding (Options 7).
   Recommended: no.
6. The profile's leaves, defaults and floor. Recommended as a starting
   point for the grill: an enable, `desired-min-tx` and
   `required-min-rx` in milliseconds defaulting to 1000 with a floor
   of 1000, `detect-multiplier` defaulting to 3, and a `down-action`
   of report or clear-binding defaulting to report. The floor follows
   the contract's "seconds", and the ticks of the wheel follow the
   floor.
7. The Acct-Terminate-Cause of a session ended by BFD Down. rfc2866
   5.10 offers Lost Carrier (2), which the pipeline already uses for a
   keepalive timeout, and Lost Service (3). Recommended: Lost Carrier,
   one cause for every liveness failure, the detail in the event.
8. A group with a member that does not advertise the capability:
   refuse the profile at admission, or admit without BFD and say so
   in the session's state. Recommended: admit without BFD, since BFD
   reports liveness and does not provide service.
9. The C bit (Options 9), the congestion SHOULD (Options 10) and IPv6
   (Options 13), each with its recommendation above.

## Exit

A lab suite of its own, `tests/59-ipoe-bfd` (the number is free), on
the two-member topology of tests/03 with a Linux DHCP client and FRR's
bfdd as each subscriber. Cases by ledger group:

- Establishment and negotiation (BFD-1, 3, 5 to 9, 21, 25, 29, 37, 42,
  50 to 56, 66 to 68): "A Session Comes Up With The Negotiated
  Intervals", "Nothing Is Sent Before The Gateway Speaks", "The Answer
  Comes From The Gateway Address And The Virtual MAC With TTL 255 And
  One Source Port".
- Reception checks (BFD-11 to 20, 23, 28, 54), hand-built packets from
  a `tests/lib` sender, one case each, the session's state and the
  drop counter read after: "A Packet With TTL 254 Is Dropped And
  Counted", "A Packet Naming Another Session's Discriminator Is
  Dropped", "A Packet From An Address With No Session Creates
  Nothing", and the version, length, multiplier, multipoint,
  discriminator and authentication bit cases as unit tests of the
  plugin's scenario files where a lab adds nothing.
- Timers (BFD-22, 27, 31 to 36, 38 to 41): "A Poll Is Answered With A
  Final At Once", "A Profile Change Runs A Poll Sequence And The
  Interval Moves After It", "Transmit Intervals Are Jittered Inside
  75 To 100 Percent" (from a capture).
- Failure and recovery (BFD-7, 10, 24, 30, 48, 70): "A Blackhole Takes
  Both Ends Down After The Detection Time" (tagged slow), "The Passive
  End Is Quiet While Down", "Recovery Brings Both Ends Up", "A
  Gateway's AdminDown Is Shown And Ends Nothing".
- Ending on purpose (BFD-45, 46, 69): "A Cleared Session Sends
  AdminDown Three Times And Comes Back Up After The Renew", the same
  for a Disconnect-Request and a session timeout.
- The Down action (BFD-57, 58, 70): "Clear-Binding Ends The Session
  With Its Stop And Cause", "Report-Only Keeps The Session", "A
  Gateway Without BFD Is Never Cleared".
- The reflection (BFD-59, 60, 77): "A Profile Without BFD Ignores 3784
  And Still Reflects 3785", "A Reflected Probe Returns With TTL 254
  And Is Counted", and in tests/12-routing "Routed BFD On The Core
  Still Comes Up" beside an enabled subscriber.
- Visibility (BFD-71): "The Session's State Is On gNMI And In The CLI".
- Resilience (BFD-73 to 75): "A Backup Sends Nothing And Reports
  Nothing", "A Switchover Is No Down At The Gateway" in both
  directions with the multiplier the measurement of Open 2 allows, "A
  Member Loss Longer Than The Detection Time Is A Down And A Recovery",
  "The Session Stays Up While The CP Restarts", and in
  tests/20-restart-survival "A Dataplane Restart Is A Down With Diag 4
  And A Recovery".
- Capability (BFD-76): a Go test of the admission gate with a member
  that does not advertise, and the mock UP declining.
- A second transport: one establishment case in tests/51-vxlan-access.
- Cost (BFD-49, BFD-72; Open 1 and 4): in tests/55-scale-mlx5, "10,000
  Sessions At One Second Hold Up" with the main thread's CPU, the
  Clocks/Packet of `bng-ipoe-input` with and without the feature on a
  release build, and the drop counters recorded in the PR.

Unit tests: the state machine as a table test over 6.8.6's pairs, the
interval and detection time arithmetic of 6.8.3, 6.8.4 and 6.8.7, the
resume rule, the driver's idempotent apply (rule 12), the pipeline's
event handling from an active and from a backup member, the profile's
verifier and its floor.
