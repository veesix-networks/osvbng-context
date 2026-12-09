# Research note: control packets under overload (the punt path, every access protocol)

Written before implementation, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08); TR-459 R-53, the recorded gap of ADR 0080
  point 9 (vbng #547)
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: 0099

## Question

When subscribers send more control packets than the box handles, what
is dropped, and where. Today every stage on the punt path drops by
arrival order or by rate alone, whatever the packet is. A DHCPRELEASE
or a PADT is sent once, so one that is dropped leaves its session in
the dataplane, its address in the pool and its accounting open until a
lease or a keepalive runs out, while the DHCPDISCOVER that took its
place in the queue would have been sent again in four seconds. The
same blindness drops the DHCPREQUEST for an offer the control plane
already made as readily as a new DHCPDISCOVER, so the work done for
the offer is thrown away and the setup rate collapses to a fraction of
what the control plane can do. An operator sees a box that sets up 600
subscribers a second, and sessions that outlive their subscribers
after a mass disconnect.

## Sources read

- TR-459 issue 2, 5.2 (research/specs/tr-459.md lines 10772 to
  10789): R-52, R-53, R-54 and the paragraph before them ("it may
  prioritize control messages for authenticated subscribers versus
  subscribers yet to be authenticated"; "undesired control packets are
  filtered out at the DBNG-UP before reaching the CPR interface").
- rfc2131: 4.1 (the client's retransmission, the first after 4
  seconds, doubling), 4.3.4, 4.4.6 (DHCPRELEASE: "the correct
  operation of DHCP does not depend on the transmission of DHCPRELEASE
  messages"; no reply, so nothing to retransmit against), 4.3.3
  (DHCPDECLINE, no reply either).
- rfc8415: 15 (reliability of client-initiated exchanges), 18.2.7
  (Release: IRT REL_TIMEOUT 1 s, MRC REL_MAX_RC 4), 18.2.8 (Decline:
  DEC_TIMEOUT 1 s, DEC_MAX_RC 4), 7.6 (the constants).
- rfc2516: 5.5 (PADT: no reply is defined, sent "anytime after a
  session is established"), 8 (a host that receives no PADO resends
  its PADI and doubles the wait).
- rfc1661: 4.6 and 3.7 (Terminate-Request, resent Max-Terminate
  times, default 2, then the link closes by itself).
- rfc2866: 2 and 5.1 (one Accounting Stop per session, sent when the
  session ends, so a session that never ends has none).
- ADR 0010 and its amendment of 2026-10-30 (the punt leg sheds and
  never blocks the dataplane; the UP's one punt queue sheds the
  oldest), ADR 0080 (the L2TP rate limit levels, R-53 a recorded gap),
  ADR 0096 (the punt defaults and the `punt-policers` list).
- The code at osvbng 7a63b26b and osvbng-vpp 2b05a50: bng_punt
  (bng_punt.h, bng_punt.c, the protocol nodes), the driver's drain and
  queue (internal/dataplane/vpp/driver.go), the CPRi stream
  (internal/cpri), the punt workers (internal/cp/pipeline/punts.go),
  the apply queue (internal/cp/applyq.go).
- Junos control plane DDoS protection (the `protocols` statement of
  `ddos-protection` and "Configuring Control Plane DDoS Protection",
  networkingdocs.hpe.com, read 2026-12-09): documentation only, not
  checked on a device.

## The punt path and where it drops

A control packet passes five places that can drop it:

1. **bng_punt's policer.** A token bucket per protocol per VPP
   thread. The configured rate is divided by the number of threads,
   the main thread included; the burst is not divided. Over the rate
   the newest packet is dropped and counted as policed.
2. **bng_punt's ring.** 4,096 descriptors per thread. Full drops the
   newest, counted as dropped.
3. **The driver's queue.** 4,096 frames between the rings and the
   CPRi stream. Full sheds the oldest, counted.
4. **The CPRi stream.** gRPC; the CP's receive loop never blocks
   (stage 5 drops instead), so it adds no loss.
5. **The CP's punt workers.** 32 queues of 256 frames, a frame to the
   queue its client hashes to. Full drops the newest, counted in the
   log only (a sampled line, one per ten seconds).

No stage knows what the packet is beyond its protocol.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VPP's main thread and two
workers, local AAA), one wave of 50,000 dual-stack IPoE subscribers,
`-v waves:50000 -v rate:5000 -v outstanding:10000`: bngblaster starts
and stops 5,000 sessions a second. `show bng_punt stats` sampled every
two seconds, the agent's `punt` show and the CP's counters read after
the stop. 2026-12-09, osvbng 7a63b26b.

| | Punt defaults | DHCP policers at 60,000 pps |
| --- | --- | --- |
| Established | 49,984 in 182 s | 50,000 in 25 s |
| Setups a second, average | 589 | 2,267 |
| DHCPv4 policed, setup | 157,344 | 0 |
| DHCPv4 policed, stop | 14,381 | 0 |
| Ring full (stage 2) | 0 | 0 |
| Driver queue drops (stage 3), high water | 0 | 0, 1,487 of 4,096 |
| CP punt worker drops (stage 5) | 0 | over 18,759 |
| DHCPv4 releases the IPoE frontend handled | 35,091 | 40,397 |
| Sessions left on the CP and in VPP | 14,893 | 9,603 |

What the two runs show:

- **M1. The setup ceiling is the policer, not the control plane.**
  With the defaults the control plane was fed about 1,000 DHCPv4
  frames a second and set up 589 subscribers a second. With the
  policers out of the way the same control plane set up 2,267 a
  second with none flapped. The figure the track started from ("about
  750 IPoE a second whatever is offered") was the default of ADR 0096
  measured, not the CP.
- **M2. The configured rate is not the rate applied.** 5,000 pps over
  three threads is 1,667 a thread, and the main thread receives no
  subscriber traffic when there are workers, so the box polices at
  3,333. The stop offered each worker 2,500 releases a second for ten
  seconds; 1,000 of burst and 1,667 a second admit 17,667 of 25,000,
  and 17,543 were punted on one worker in the run of 2026-12-08.
- **M3. A policed packet is not a random packet.** In the setup phase
  the bucket holds DISCOVERs and REQUESTs alike. bngblaster had up to
  10,000 sessions in setup and retries every 5 s, so the bucket was
  empty most of the time, and a REQUEST for an offer the CP had made
  was dropped as readily as a DISCOVER: 157,344 policed for 100,016
  punted. Each lost REQUEST costs a retry interval and the work
  behind its OFFER.
- **M4. A policed release is a session that stays.** 14,381 DHCPv4
  releases were policed in the stop and 14,893 sessions stayed (the
  other 512 were lost to the measurement itself, see M7). The
  DHCPv6 releases were policed too (22,789 policed in the run) and
  all 50,000 arrived, because rfc8415 18.2.7 retransmits a Release
  and rfc2131 has nothing that retransmits a DHCPRELEASE.
- **M5. With the policer out of the way the CP's punt workers drop
  the releases instead.** All 50,000 DHCPv4 releases reached VPP
  (25,000 on each worker), all were punted, the driver dropped none,
  and the IPoE frontend handled 40,397 and refused none. The CP's one
  sampled line for the stop reads 18,759 dropped by then; the 9,603
  lost releases are in that counter, which nothing but the log
  exposes. The stop offers 10,000 frames a second (both families) to
  queues that hold 8,192 in all.
- **M6. The CP now outruns the UP.** At 2,267 setups a second VPP
  held 36,693 sessions when bngblaster had 50,000 established, the
  apply queue passed its bound once and the CP resynced on the stream
  (applyq.go); after it the CP and VPP agreed to the session. 30,821
  of the releases came from an address VPP had no session for yet and
  reached the punt all the same (osvbng-vpp #42). The UP's apply rate
  is the next limit of the track and is not this note's.
- **M7. Watching a wave can lose its releases.** `show bng_ipoe
  sessions` prints every session, and a VPP CLI command runs with the
  workers stopped. Sampled every two seconds beside 50,000 sessions it
  held them long enough for the access port to drop frames at receive
  (the port's rx-missed counter moved in step with the sessions left:
  512 in the first run, 500 and 1,040 in two runs of the built change
  sampled twice a second). With nothing sampled during the wave the
  counter did not move and no session was left. The figures above for
  what the policer and the punt workers dropped are their own
  counters and do not depend on it. A measurement of a wave reads its
  counters after the stop; a count of sessions that does not walk
  them is owed to the plugin.

Not measured before the build: PPPoE (PADT is sent once like a
DHCPRELEASE, and ADR 0096 already found its three policers binding at
their old defaults) and setups and releases offered together; both
were measured with it and are in ADR 0099, "As built". Still not
measured: a wave with RADIUS at these rates.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| OVL-1 | The UP MUST be able to rate limit control packets per match criteria, and undesired control packets are filtered at the UP before the CPRi | TR-459 5.2 R-54 | deferred | built per protocol and, within it, per class (ADR 0099 points 3 and 4; tests/55-scale-mlx5); per subscriber and per port, the finer criteria, are not built and are ADR 0099 point 9's open item |
| OVL-2 | The CP MUST be able to signal the UP the priority of specific control messages per match criteria | TR-459 5.2 R-53 | done | met from the UP's side, the priority being the message type's (ADR 0099 point 9): TestThePluginsClassRidesTheCpriFrame; tests/55-scale-mlx5 "Releases End Their Sessions While Starts Are Offered Above The Rate" |
| OVL-3 | A message that ends a session or a lease and that its sender does not retransmit (DHCPRELEASE, DHCPDECLINE, PADT) is never dropped in favour of a message its sender retransmits | rfc2131 4.4.6, 4.3.3; rfc2516 5.5; M4, M5 | done | TestPuntWorkersDropNewBeforeContinuingBeforeEnding; tests/55-scale-mlx5 "Releases End Their Sessions While Starts Are Offered Above The Rate" (20,000 releases beside 20,000 starts: none policed, 75,918 starts policed, every session ended) |
| OVL-4 | A message that continues an exchange the BNG has answered (DHCPREQUEST, a DHCPv6 Request, Renew or Rebind, PADR, PPP inside a session) is never dropped in favour of a message that starts one (DHCPDISCOVER, Solicit, PADI) | TR-459 5.2 ("prioritize control messages for authenticated subscribers versus subscribers yet to be authenticated"); M3 | done | TestPuntWorkersDropNewBeforeContinuingBeforeEnding; tests/55-scale-mlx5 "IPoE Subscribers Ramp Until A Wave Does Not Hold" at 5,000 a second (99,263 new and 979 continuing policed of a wave that held in 67 s) |
| OVL-5 | A protocol's configured punt rate is the rate the UP applies in aggregate, whatever its thread count | ADR 0096 point 4; M2 | done | bng_punt_policer_apply divides among the workers; tests/55-scale-mlx5 "PPPoE Subscribers Ramp Until A Wave Does Not Hold" (the PPPoE waves' policed counts moved from the session stage to discovery, as the division predicts) |
| OVL-6 | Every stage that drops a control packet counts it where an operator reads it, by stage and by class | rfc2865 1.2 and rfc2866 1.2 by analogy (a discarded packet SHOULD be counted); M5 | done | TestPuntWorkersDropNewBeforeContinuingBeforeEnding (the reasons under subscriber-management/drops); bng_punt's per-class and ring-full counters, read by tests/55-scale-mlx5 "Releases End Their Sessions While Starts Are Offered Above The Rate" |
| OVL-7 | The punt leg never blocks the dataplane: every stage drops and none waits | ADR 0010 | done | TestPuntWorkersDropWhenFull; bng_punt's nodes drop on a policed class or a full ring (docs/PERF.md, the saturated rows) |
| OVL-8 | A session whose release was lost still ends: at its lease's expiry plus the grace (DHCPv4), at its valid lifetime (DHCPv6), at its keepalive's failure (PPP), with its Accounting Stop | rfc2131 4.4.5; rfc1661 5.8; rfc2866 5.1; DH4-17 | done | unchanged by this work: TestLeaseExpiryPlusGraceEndsTheSession (DH4-17) and the PPP keepalive rows of research/pppoe.md |
| OVL-9 | One wave of 50,000 IPoE subscribers started and stopped at 5,000 a second leaves no session, and sets up at the control plane's rate, not the policer's | M1, M4, M5 | done | tests/55-scale-mlx5 at `-v waves:50000 -v rate:5000 -v outstanding:10000`, the three wave cases: IPoE held in 67 s at 1,022 a second (the user plane's apply rate now, M6), PPPoE in 57 s, both together in 56 s at 2,022, every session gone within 33 s of the stop |
| OVL-10 | With starts offered above the box's rate while established subscribers release, every release ends its session and the starts are what is dropped | Brandon, 2026-12-08 (releases before new setups) | done | tests/55-scale-mlx5 "Releases End Their Sessions While Starts Are Offered Above The Rate" |

## Options the spec leaves open, and the choice

TR-459 asks for a rate limit per match criteria and a signalled
priority and says nothing of the mechanism. The options, for ADR 0099:

- **(a) What a packet's class is.** Three classes cover the two
  rules, OVL-3 and OVL-4. *Ending*: DHCPRELEASE, DHCPDECLINE, DHCPv6
  Release and Decline, PADT. *Continuing*: everything from a
  subscriber the BNG has answered, DHCPREQUEST and DHCPINFORM, DHCPv6
  Request, Renew, Rebind, Confirm and Information-request, PADR, a
  PPPoE session's PPP, PPP inside an L2TP session, a held tunnel's
  control. *New*: DHCPDISCOVER, Solicit, PADI, a first SCCRQ, an L2GW
  trigger. The class is read from the message type, one octet at a
  fixed offset for DHCPv6 and PPPoE and DHCPv4's option 53.
- **(b) Who classifies.** The UP, once, in the node that already
  knows the protocol, and the class travels with the frame (the punt
  descriptor, then the CPRi frame). Or each stage for itself: the
  plugin for its policer and the CP's frontends for the punt workers.
  The first keeps protocol knowledge out of the pipeline core (rule
  6) and serves a UP that is not VPP.
- **(c) How the policer uses the class.** One bucket per protocol
  with a floor per class: a new packet is admitted only while the
  bucket is above half its burst, a continuing one above a quarter,
  an ending one while it holds a token. The aggregate stays the rate
  the operator set, and under contention the classes are served in
  order. Or a bucket per class, each at the protocol's rate: simpler
  to explain, and the protocol then punts up to three times what was
  configured. Or new rates per class in `punt-policers`: the most
  control and three times the settings.
- **(d) How the CP's queues use it.** The same floor on each punt
  worker's queue: new below a share of its depth, continuing below a
  larger share, ending until it is full, with the depth raised so the
  ending share holds a mass release (M5: the backlog was about 10,000
  frames). The order of one client's frames is kept, which a second
  queue per class would not (a release overtaking the REQUEST before
  it).
- **(e) The stages that did not drop.** The ring and the driver's
  queue dropped nothing in either run. They stay as they are; the
  class is there for them if a measurement ever shows a loss.
- **(f) The thread split.** The rate is divided among the workers
  when there are workers and is the main thread's alone when there
  are none (OVL-5).
- **(g) The defaults.** With (c) and (f) a rate of 5,000 pps admits
  2,500 setups a second (a DISCOVER and a REQUEST each), about what
  the control plane did unpoliced. Whether 5,000 stays is decided by
  the measurement after the build, not here.

The class is the client's own claim: a forged flood of RELEASEs
competes with real releases, as a forged flood of anything competes
with everything today. Rate limiting per subscriber or per port, the
finer match criteria of R-54, stays open.

## v0 behavior and audited defects

v0's punt plugin (osvbng-vpp-plugin-punt at 7f38cf4, osvbng_punt.c
and osvbng_punt_shm.c) had one token bucket per protocol, shared by
every thread, at 500 or 1,000 pps, and no class: nothing in it tells a
release from a discover. The rewrite kept the shape with a bucket per
thread, and ADR 0096 raised its rates when PPPoE was found policed.

## Oracles and real equipment

- bngblaster 0.9.30: `sessions.stop-rate` paces the stop; a DHCPv4
  session sends its release `release-retry` times at
  `release-interval` (tests/55 sets one retry, and each session's
  release was seen once in VPP); DHCPv6 retries its Release;
  `dhcp.timeout 5` is the setup retry. Its stop is the mass release
  this note measures; real CPE rarely release together, and a mass
  start (an access node's power returning) is the common storm.
- Junos (documentation): `ddos-protection protocols dhcpv4` polices
  discover, request, release, decline, renew and thirteen more packet
  types apart, `dhcpv6` eighteen, `pppoe` padi, pado, padr, pads,
  padt, padm and padn, each with bandwidth in pps, burst and a
  priority ("to specify a medium priority for DHCPv4 release
  packets"). The same shape as (a) to (c) with a class per packet
  type.

## No-lock-in and resilience answers

- A second access protocol: its punt node names a class for each
  message type; nothing else changes.
- A second transport: the class is the message's, not the arrival's.
- A non-VPP UP: the class is a field of the CPRi frame. A UP that
  sets none is served as it is today: a frame without a class is
  never dropped ahead of one with a class.
- Policy: the rates stay the operator's (`punt-policers`). The floors
  and the queue depths are constants of the mechanism.
- Resilience: the class is per frame and stateless. A backup member's
  punts are dropped at the driver's edge as before (ADR 0065). Queued
  frames are memory: a CP failover loses them, the retransmitted ones
  come again and OVL-8 ends the rest.

## Exit

- osvbng-vpp: bng_punt's unit rows for the classifier and the bucket
  floors; `make vpp-perf` rows for the three DHCP and PPPoE punt
  nodes.
- osvbng: unit tests of the driver's class mapping and the punt
  workers' floors; tests/55-scale-mlx5 at `-v waves:50000 -v
  rate:5000 -v outstanding:10000` holding its IPoE and PPPoE waves
  (OVL-9); a case that starts one population while another releases
  (OVL-10); tests/19-reconnect-storm and tests/32-ipoe-qos unchanged
  against main on the same host.
