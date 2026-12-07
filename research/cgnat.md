# Research note: CGNAT as a BNG service (PBA and deterministic port blocks, the NAT behaviours, IPFIX logging, the standalone path)

Written before implementation, per ADR 0024.

- Issue: vbng #453
- Phase 1 step or work package: work package 9 of
  design/v0-parity-plan.md (CGNAT rewrite with IPFIX logging), the
  second M2 bullet; the standalone CGNAT of work package 12 (M3) is
  designed here and built from the same entities
- Feeds ADRs: ADR 0062 (grilled in three rounds and written
  2026-11-21): CP-centric blocks on the pipeline, the per-worker
  plugin with owner tables and no barrier on a churning path, the
  keyed port choice within the block, NatMapping beside the session,
  the osvbng-nat module with Veesix-Nat-Pool, IPFIX from the CP. Its
  points revise options 1 to 3, 5 to 7, 11, 12 and the exit's split
  below, marked "Decided"

## Question

A subscriber on osvbng today forwards with its own address: nothing
translates. The contract has carried `NatPool`, `NatMapping` and
`NatBypass` and the ServiceBundle's `nat_pool_id` and `NatBlock` since
2026-10-23 with nothing behind them, `Capabilities.nat_modes` is read
by no code, and no plugin in osvbng-vpp touches an address. An ISP
without a public IPv4 address per subscriber cannot run on it, which
is the second M2 bullet (CGNAT as a BNG service), and the M3 product
that does translation without subscriber management (ADR 0018's
unbundling, phase 4 of design/initial-plan-and-endgoal.md) has no
entities to stand on. This note reads what the standards require of
a BNG that translates (TR-459.2 for the CP and UP split and the
logging; rfc6888 for a CGN; rfc4787, rfc5382 and rfc5508 with
rfc7857 for the UDP, TCP and ICMP behaviours and their timers;
rfc7422 for deterministic blocks; rfc6598 for the shared address
space; rfc8158 over rfc7011 for IPFIX logging; rfc7659 for the
state vocabulary), what VPP 26.06 provides at source (nat44-ed,
det44, the IPFIX library) and which of it passes the hot-path bar,
what v0 built and where it went wrong (a shared session pool with a
lock any worker took, a reap under the barrier that wedged the
dataplane, a handoff of every packet to a descheduled worker, a port
allocator with no in-use tracking, a deterministic mode that never
passed traffic, an HTTP exporter that was not durable), and settles
the options the ADR decides: which plane allocates the block, PBA
and deterministic together or in order, the block lifecycle, the
mapping and filtering behaviours, the worker model, what each plane
and each member holds, the restart and resync, the logging plane
and transport, ALGs and ICMP errors, hairpinning, the VRFs and the
bypass, the tree, the entities, the counters, and the Clocks/Packet
budgets.

## Sources read

Standards (all under `research/specs/`):

- `tr-459.2.md` (TR-459.2 Issue 2, January 2025), the whole
  document: 1.2 (rfc7857 as the behavioural baseline, NAT for IPv6
  out of scope, lines 273 to 291); 2.3 (NAT block, NAT pool, port
  forwarding, 368 to 382); 3.1 (NAT and NAPT, the ALG paragraph
  naming FTP, ICMP and SIP, 483 to 512); 3.1.1 (NAT44 and NAT444,
  the 1000-port block example, extended port ranges, 515 to 552);
  3.1.2 (logging: private address, public address and port range and
  a timestamp per rfc7422, to AAA or syslog, an Accounting Update
  when a range is added, 555 to 566); 3.2.1 and 3.2.2 (the CP
  manages pools and minimises fragmentation, the UP translates on
  instruction, 585 to 602); 3.3.1 and 3.3.1.1 (the CP-centric model:
  the CP assigns the initial block at session creation and reserves
  dynamic blocks on the UP; its benefits and costs; logging accuracy,
  resource gating, policy server, no reliance on NAT timers to free
  resources, port forwarding from PCP or AAA, 611 to 668); 3.3.2 and
  3.3.2.1 (the UP-centric model, the NAT policy's contents, 671 to
  721); 3.3.3 (both models: a contiguous subnet per UP, every address
  reserving dynamic blocks, the same public address for a
  subscriber's additional blocks, minimal SCi logging, 724 to 743);
  4.1.1 to 4.1.3 (the CP-centric DHCP and PPPoE call flows, the log
  event after the Session Establishment Response, the termination
  log listing every block, 757 to 935); 4.2.1 to 4.2.3 (the
  UP-centric flows, 945 to 1107); 4.3 (dynamic allocation reported
  by Session Report, 1115 to 1148); 4.4 (the resilient session: one
  SGRP with private and public prefixes typed per route, advertised
  by each member on local policy, 1151 to 1215); 5.1 to 5.5 (R-1 to
  R-43, 1229 to 1360); 6 (the note that prefix advertisement is Mi
  provisioning, 1371 to 1373), 6.1 to 6.4 (the IE exchanges, R-44 and
  the SGRP prefix types 0x1 private and 0x2 public, the same SGRP id
  for both, 1376 to 1493); 6.5 (the IE applicability tables, 1495 to
  1644); 6.6.1 (NAT-CP bit 7/7 and NAT-UP bit 7/8 of the UP Function
  Features, 1655 to 1681); 6.6.5 (the NAT apply action: drop on a
  failed lookup toward access, create on a miss toward network from
  the provided range, 1856 to 1886); 6.6.6 to 6.6.9 (the port range,
  port forward, dynamic range and 64-bit NTP timestamp IEs, 1889 to
  1965); Appendix I (block dimensioning, the 1024 to 65535 usable
  range, two log events per subscriber, 1975 to 2036).
- `tr-459.md` (TR-459 Issue 2): 4.2.2 line 1771 (the UP's NAT
  function defers to TR-459.2) and 6.6.x lines 18205 to 18220 (the
  BBF Apply Action's NAT bit defined in TR-459.2); nothing else names
  NAT.
- `rfc/rfc6888.txt` (CGN requirements): 3 REQ-1 to REQ-11 (lines 217
  to 495; REQ-1's transport list a to d at 222 to 237, REQ-8's
  exceptions and the state-loss sentence at 399 to 437), 4 (the
  informational list of what a mapping log carries, 496 to 545),
  REQ-12 to REQ-15 (546 to 604).
- `rfc/rfc4787.txt` (UDP): 4.1 (the three mapping behaviours, 300
  to 346), the pooling paragraph and REQ-1, REQ-2 (365 to 401), 4.2.1
  and REQ-3, REQ-4 (port preservation, overloading, parity, 436 to
  600), 4.3 REQ-5 and REQ-6 (the two-minute floor, five minutes
  recommended, outbound refresh, 636 to 710), REQ-7 (767), 5 (the
  three filtering behaviours and REQ-8, 780 to 870), 6 REQ-9
  (hairpinning with external source, 933 to 937), 7 REQ-10 (UDP ALGs
  off, 966 to 975), 8 REQ-11 (determinism, 1032 to 1035), 9 REQ-12
  (ICMP never terminates a mapping, 1071 to 1077), 10 and 11 REQ-13,
  REQ-14 (fragments, 1099 to 1150), 12 (the summary, 1183 to 1283).
- `rfc/rfc5382.txt` (TCP): REQ-1 to REQ-10 (lines 258 to 756; the
  6-second unsolicited SYN rule at 460 to 468, the 2 hours 4 minutes
  and 4 minutes floors at 577 to 583, FTP excepted from ALG-off at
  640 to 649), 8 (the summary, 767 to 834).
- `rfc/rfc5508.txt` (ICMP): 3.1 (ICMP Query mapping and the SHOULD
  for external-host independence, 320 to 356), 3.2 REQ-2 (the
  60-second floor, 410 to 414), 4 REQ-3 to REQ-6 (error validation,
  the inner header reverted with the outer destination rewritten,
  the type and code unchanged, errors never refresh or delete, 490
  to 850), 5 REQ-7 (hairpinned ICMP, 884 to 892), 6 REQ-8 (code 13
  when a session cannot be created, 936 to 941), 7 REQ-9 and REQ-10
  (the message support table, 959 to 1010), 9 (the summary, 1200 to
  1298).
- `rfc/rfc7857.txt` (the update): 2 (the TCP state machine of
  rfc6146 SHOULD be implemented, Figure 1, lines 192 to 286), 2.1
  (open and closing timeouts configurable separately, a default of 4
  minutes RECOMMENDED, 287 to 304), 2.2 (RST translated, the session
  kept 4 minutes, 305 to 326), 3 (port overlapping MAY, 327 to 363),
  4 (APP: drop when the anchoring address runs out of ports, soft-APP
  configurable, the CGN rule of one external address per internal
  address, SHOULD apply to TCP, 364 to 398), 5 and 6 (EIM and EIF
  protocol dependent by default, MUST, 399 to 436), 7 and 7.1
  (inbound packets that create no session do not refresh; outbound
  ICMP errors and RSTs do not refresh, 437 to 471), 8 (parity MAY be
  disabled, 472 to 493), 9 (rfc6056's obfuscation SHOULD, 494 to
  523), 10 (IP ID per rfc6864 5.3.1 SHOULD, 524 to 528), 11 (ICMP
  Query mappings MAY go with their last session, 529 to 538), 12
  (hairpinned ICMP needs address mappings, 539 to 566).
- `rfc/rfc6864.txt` (the IPv4 ID, fetched 2026-11-22 for vbng #456):
  4 (atomic against non-atomic datagrams, lines 316 to 344), 4.1
  (an atomic datagram's ID MAY be any value, 346 to 368), 5.3.1
  (a rewriter is the source of what it translates and MUST keep the
  ID of non-atomic datagrams unique as a source would; translated
  fragments already violate it without reassembly, 592 to 657).
- `rfc/rfc7422.txt` (deterministic): 2 (the two functions, the
  SHOULD for an administrator's test method, the variables I, O, C,
  D, M, A and R, the five algorithms, the five reservation steps with
  their MUSTs and SHOULDs, lines 197 to 376), 2.1 and 2.2 (efficiency,
  threshold alarms SHOULD, 377 to 403), 2.3 (the worked example, 404
  to 491), 3 (the configuration record MUST be generated, its fields,
  the daily log SHOULD, 492 to 522), 3.1 (failover needs no extra
  logging, 523 to 539).
- `rfc/rfc6598.txt` (shared address space): 4 (100.64.0.0/10's use:
  devices MUST translate identical ranges on two interfaces, packets
  MUST NOT cross provider boundaries, DNS rules, 214 to 260), 6 (the
  MUST NOTs restated, 370 to 419), 7 (the allocation, 420 to 426).
- `rfc/rfc6269.txt` (address sharing issues): 9 (ICMP under sharing,
  809 to 848), 12 (traceability: source port and timestamp in a legal
  request, accurate time, 6 to 12 months of retention, port groups
  reducing the volume, 903 to 971), 13.1 (abuse logging, 979 to 1021).
- `rfc/rfc7011.txt` (IPFIX protocol): 3.1 (the header: version 10,
  export time in seconds, the sequence number counting data records
  per stream and never templates, the observation domain, 791 to
  872), 3.4.2.1 (template ids 256 to 65535 per session and domain,
  1355 to 1362), 5.1 (export time against record time, 1771 to 1810),
  8 (template management: ids per session and domain, templates sent
  ahead of data, 2117 to 2211), 8.4 (UDP: periodic retransmission
  MUST with a configurable interval, several copies SHOULD before
  data, no withdrawals, reuse after three intervals, 2415 to 2485),
  10.1 (SCTP MUST be implemented, UDP and TCP MAY, port 4739 and the
  configurable port MUST, 2623 to 2661), 10.3 (UDP: dedicated links,
  loss tolerance MUST, the sequence number as the loss detector, the
  UDP checksum MUST, 512 octets when the PMTU is unknown SHOULD, no
  session, duplication to several collectors MAY, 2784 to 2862), 10.4
  (TCP: dropped records MUST be accounted, the exporter connects,
  reconnect not more often than once a minute MUST, 2863 to 2974).
- `rfc/rfc7012.txt` (information model): 3.1 (the abstract types,
  dateTimeMilliseconds among them, 467 to 628), 4 (identifiers 1 to
  32767 from IANA, enterprise-specific ids under a PEN, 702 to 738),
  5 (IANA is the normative registry; the post prefix, 739 to 804).
- `rfc/rfc8158.txt` (IPFIX NAT logging): 3 (deployment: binary and
  efficient, the collector distinguishes devices by address, port
  and domain, 268 to 308), 4 (events SHOULD be logged, several
  collectors MAY, the collector list preserved across reboots, the
  device MUST follow rfc7011, 309 to 328), 4.1 (destination logging
  SHOULD NOT, 329 to 349), 4.2 (the IE table with the IANA ids, 350
  to 583), 4.3 (Table 2: natEvent 3 to 18, historic 1 and 2 SHOULD
  NOT, 584 to 648), 4.6 (the mandatory IEs of a template MUST be
  supported, 752 to 760), 4.6.1 (NAT44 session template, SHOULD NOT
  send both BIB and session when destination is suppressed, 761 to
  812), 4.6.3 (NAT44 BIB template, 847 to 869), 4.6.5 and 4.6.6
  (addresses and ports exhausted, SHOULD be rate-limited, 903 to
  958), 4.6.7.3 (per-user quota exceeded, 1015 to 1035), 4.6.8.3 (per
  user threshold, 1146 to 1182), 4.6.10 (port block allocation and
  deallocation, portRangeStart MUST, 1223 to 1266), 5.1 and 5.2 (the
  collector MUST handle several devices by domain, exhaustion events
  SHOULD be rate-limited at the device, 1277 to 1303).
- `rfc/rfc7659.txt` (NATV2-MIB): 3.1.2 (the five notifications with
  thresholds and rate control: pool usage low and high, instance
  address map and port map entries high, subscriber port map entries
  high; disabled by default, 322 to 474), 3.1.4 (the counters:
  translations, address and port map creations, limit drops per
  kind, mapping failure drops, fragment drops, 487 to 560), 3.3.3
  (the subscriber table: internal address, realm, counters, 758 to
  798), 3.3.6 (the pool table: realm, port range, usage thresholds in
  percent of available ports, 857 to 906), 3.3.9 (the port map table
  indexed by instance, protocol, external realm, address and port,
  944 to 977).
- `cgnat/cgnat_logging.txt`: a 36-line vendor article (NFWare's
  marketing page on CGNAT logging: continuous logging against
  deterministic NAT, the privacy and jurisdiction caveats, the
  vendor's IPFIX, NetFlow, syslog and RADIUS collectors). Read; it
  is not a standard and nothing below cites it.

VPP 26.06 at source (`refs/vpp` at c3200b8, the study-only clone,
Apache-2.0, read and cited, never copied):

- `src/plugins/nat/FEATURE.yaml` (NAT44-EI, NAT44-ED, DET44, NAT64,
  NAT66, DS-Lite, 464XLAT, "MULTITHREAD"); `lib/lib.h` 48 to 66 (the
  default timeouts: UDP 300, TCP transitory 240, TCP established
  7440, ICMP 60, and the `nat_timeouts_t` struct), 42 to 46 (the
  error set: VALUE_EXIST, NO_SUCH_ENTRY, OUT_OF_TRANSLATIONS);
  `lib/alloc.c` 10 to 130 and `lib/alloc.h` 26 to 89 (the pool
  address with a 65535-bit busy bitmap per protocol and per-thread
  busy counts; `nat_alloc_ip4_addr_and_port_cb_default` picks a
  random port inside the thread's slice and tests the shared bitmap).
- `nat44-ed/nat44_ed_doc.rst` 1 to 120 (the 6-tuple flow router, the
  fast and slow path split, the structure list), `tcp_conn_track.rst`
  (the rfc7857 and rfc6146 state machine with the reopen-in-
  transitory relaxation); `nat44_ed.h` 26 to 36 (64-element frame
  queues, 10 allocation attempts, ports from 1024), 176 to 200 (the
  per-VRF session counter and the 16-byte 6-tuple key with a 24-bit
  fib index), 204 to 225 (the flow record: ops, match, rewrite, the
  two checksum deltas), 271 to 329 (the packed session: two flow
  records, LRU links, last heard, counters, the external host, TCP
  state, the owning thread index), 439 to 463 (per-thread data: the
  session pool, the LRU lists per protocol, the per-VRF session
  pool), 491 to 640 (the main struct: `port_per_thread`, one shared
  `flow_hash` bihash_16_8, the three handoff frame queues,
  `max_translations_per_thread`, the per-direction fast and slow
  path counters, `tcp_state_change_table`); `nat44_ed.c` 747 to 758
  (`get_thread_idx_by_port`: the owner from the outside port by
  arithmetic), 2106 to 2130 (`snat_set_workers` and `port_per_thread
  = (65536 - 1024) / n_workers`), 2937 to 3064 (the in2out owner: the
  flow hash first, then a hash of the inside address and fib over the
  worker vector), 3067 to 3212 (the out2in owner: the flow hash
  first, static mappings, unknown protocols stay on the current
  thread, ICMP errors by the inner tuple, else the port arithmetic);
  `nat44_ed_in2out.c` 91 to 138 (the port picked inside the owner's
  slice, random, 10 attempts, by adding the o2i key to the shared
  flow hash and reading the collision), 424 to 470 and 500 to 610
  (`slow_path_ed`: the per-thread session limit with one LRU reclaim
  attempt, the static mapping match, the hairpin check against the
  external static mappings, the two flow records, the IPFIX and
  syslog calls); `nat44_ed_inlines.h` 199, 254 to 304 (the flow hash
  add and delete, the session delete), 326 to 357 (`nat_lru_free_one
  _with_head`: the oldest of one LRU list freed when expired, else
  put back; constant work per create), 400 to 495 (the per-VRF
  session registration); `nat44_ed_handoff.c` 20 to 60 (the three
  counters: congestion drop, same worker, do handoff), 95 to 200 (the
  quad loop computing the target per packet), 263 to 270
  (`vlib_buffer_enqueue_to_thread`, drops counted as congestion);
  a grep of nat44-ed and lib for alg, ftp, pptp and sip finds nothing
  (VPP 26.06 ships no ALG for NAT44-ED).
- `det44/det44.h` 53 (1000 sessions per user), 81 to 110 (the
  session: in port, out key, state, expire; the map: in and out
  prefixes, `sharing_ratio`, `ports_per_host`, a flat sessions
  vector), 286 to 318 (`snat_det_forward` and `snat_det_reverse`:
  out offset = in offset / ratio, low port = 1024 + ports_per_host x
  (in offset mod ratio); the reverse the exact inverse), 361 to 398
  (sessions claimed by CAS on `in_port` and counted by atomic add);
  `det44.c` 127 to 128 (ratio = 2^(32 - in_plen) / 2^(32 - out_plen),
  ports per host = (65535 - 1023) / ratio), 152 to 178 (the timeouts
  from `lib.h`), 300 to 334 (a 10-second process on the main thread
  walking every map's session vector).
- `lib/ipfix_logging.h` 10 to 125 (natEvent values 3 to 13 only; no
  14 to 18; per-thread buffers and frames per template; three
  rate-limit spinlocks; template ids swapped by atomics); `lib/
  ipfix_logging.c` 18 and 28 (a NAT44 session record of 26 octets and
  8 fields), 134 to 220 (templates registered through VPP's
  flow_report with ids learned back), 248 to 270 (the NAT44 session
  template: observationTimeMilliseconds, natEvent, sourceIPv4Address,
  postNATSourceIPv4Address, protocolIdentifier, sourceTransportPort,
  postNAPTSourceTransportPort, ingressVRFID), 445 to 500 (the header
  built from exporter 0 alone, the sequence number by atomic
  fetch-add on the stream), 540 to 640 (one record appended per
  event into the thread's buffer, sent when the MTU would overflow or
  on flush), 1213 to 1227 (the flush of every template per thread),
  1621 to 1626 (the flush node, an interrupt input node).
- `src/vppinfra/bihash_16_8.h` 15 to 16 (4 key-value pairs per page).

v0 and its plugin (GPL, read for study; `git log --follow` on every
file; provenance under "v0 behavior and audited defects"):

- osvbng-vpp-plugin-cgnat at fb7323c (the subtree history behind
  osvbng-vpp b6fffe1): `AUDIT.md` (the nat44-ed parity audit, pairs 1
  to 9, findings 1 to 8, the revert log), `SUMMARY.md` (the shared
  pool architecture, the datapath, the node table, the state
  ownership table, the lessons, the binapi, the error counters, the
  open follow-ups), `osvbng_cgnat.api` 35 to 352 (the pool, inside
  prefix, outside address, outside fib, subscriber mapping with
  `sw_if_index`, bulk mapping, enable on session, outside interface,
  bypass, pool update and the dumps), `osvbng_cgnat.h` 1 to 97 (the
  ALG bits, the five timeout slots, the three-state TCP machine, the
  modes), 284 to 457 (the mapping with its `next_port`,
  `port_reuse_timestamps` and spinlock; the det params; the pool with
  outside prefixes and a DPO; the fixed 2^19 session pool; the main
  struct with `session_pool_lock` and two bihashes), 540 to 556 (the
  bypass check as a FIB lookup on the source address);
  `osvbng_cgnat_session.c` 235 to 282 (the port allocator: next port
  round robin under the lock, a 120-second reuse skip, no in-use
  tracking), 306 to 320 (the per-subscriber session cap), 537 to 565
  (the 10-second expiry walk under the worker barrier);
  `osvbng_cgnat_in2out.c` 240 to 270 (bypass on the source, the
  local-receive check, the mapping lookup); `osvbng_cgnat_out2in.c`
  222 to 240 (a miss goes to a slow path that drops); `osvbng_cgnat.c`
  268 to 290 (the det derivation at mapping add), 326 to 421 (mapping
  add and delete under the barrier), 631 to 670 (bypass as a drop
  route). Commits: caa8324 (2026-03-14 initial), 05ed6207 in osvbng
  (2026-05-31 "multi-worker datapath", #362) with the four plugin
  commits d0d9548, 6f089f3, 364fd63, 7a4f257 and their four reverts
  8cb947c, 973d1d4, 7b420b9, a177aae the same day, 2c1cbdc (the
  per-mapping spinlock), 5daa688 (2026-06-14, "hold worker barrier
  during session reap and mapping add/del", plugin issue #1),
  edc1d94 (2026-06-25, the shared pool create made thread-safe),
  c543b72 (2026-07-07, the reap by per-mapping list), 9d0e6d0,
  4680e97 and 1dad9d1 in osvbng-vpp (2026-08-27 and 28, the VRF
  refusals and the ICMP classification from the header).
- osvbng at bbcf9e00: `pkg/config/cgnat/cgnat.go` 1 to 260 (the
  pool: mode, inside prefixes per VRF, outside addresses, block size
  512, four blocks, 2000 sessions, reuse 120 s, ratio, pooling,
  filtering, exclusions, ALG, the timeouts 7200/240/300/60, the
  logging block with IPFIX collectors and syslog, the reconcile
  block; `Standalone` parsed by nothing), `pkg/config/servicegroup/
  servicegroup.go` 14 to 20 (`cgnat.policy` names a pool,
  `cgnat.bypass`), `pkg/config/subscriber/group.go` 106 to 108,
  `internal/cgnat/component.go` 405 to 460 (`classifySession`: the
  service group's policy or bypass, else the pool whose inside
  prefix matches, deterministic by the pool's mode), 952 to 962 (the
  mapping event the exporter consumed), `internal/cgnat/pool.go` 478
  to 553 and 608 to 648 (the allocator: a bitmap of blocks per
  outside address, paired pooling by the first block's address,
  first free address otherwise, block i at start + i x size),
  `internal/cgnat/lifecycle.go` (ADR 0013's one writer per key),
  `pkg/southbound/vpp/cgnat.go` 44 to 699 (the binapi wrappers, the
  mapping carrying `swIfIndex`), `pkg/ha/cgnat_sync.go` with
  `manager.go` 235 to 237 and 586 to 597 (mappings synced to the
  peer by event, bulk on heal), `docs/configuration/cgnat.md` (the
  v0.6.0 page: PBA functional, deterministic, ALG, IPFIX, HA sync and
  standalone "not yet available"), `docs/configuration/plugins/
  exporter-cgnat-http.md` (nicko170's exporter, read as a document
  only: see "Oracles" and defect 15); suites 08, 09, 10, 11, 12, 13,
  34, 53 and 54 (robot files, the 08 topology and its bngblaster
  configuration), `tests/skip-suites.txt` (09 and 11 skipped with no
  reason recorded), `tests/cgnat.robot`; GitHub: osvbng #242, #327,
  #399, #419, #478 to #489, osvbng-vpp #21 to #29, plugin repo #1
  (the commit trailer of 5daa688).
- osvbng-context at 22cc2bc: `design/cgnat-architecture.md` (the
  split, the component, persistence and HA), `design/cgnat-worker-
  model.md` (what ships, what the revert measured, the ten nat44-ed
  facts, the concerns answered, the candidate, the test plan),
  `design/cgnat-audit-2026-08.md` (the 37 findings verified, the fix
  order, the 17 found in verification), `decisions/0006-cgnat-port-
  block-allocation.md` (allocator identity, DPO steering, bypass as
  FIB entries, block-granularity logging, the authority chain, the
  2026-08-20 conformance note), `decisions/0013-cgnat-lifecycle-
  single-writer-per-subscriber-key.md`; the raw audit and its
  verification (`~/osvbng-dev/cgnat-audit.md`, `cgnat-audit-
  verification.md` 1095 to 1140 and 1222 to 1240).

The oracles:

- bngblaster 0.9.30 (the lab image, source at `~/osvbng-dev/
  bngblaster` f6831b0c): `docs/nat.html` (the NAT page: the `nat`
  stream option for bidirectional and upstream streams, the
  downstream flow waiting for the first upstream packet to learn the
  translated source address and port, `stream-info` showing the
  resolved addresses and the reverse flow id, `raw-tcp` for TCP
  through a NAT), `code/bngblaster/src/bbl_stream.c` 779 to 782 (the
  downstream destination from `reverse->rx_source_ip` and port), 2285
  to 2296 (`bbl_stream_rx_nat` recording the received source), 2407
  (called for upstream NAT streams), `bbl_config.c` 2840 to 2851 (the
  option refused on IPv6 and downstream-only streams).
- The osvbng lab: `tests/32-ipoe-qos/32-ipoe-qos.clab.yml` (the CP,
  redis, FreeRADIUS, two UPs on an access bridge, an FRR core with a
  link to bngblaster's network side), `tests/common.robot` 194 to 213
  (`Start Bridge Capture`: tcpdump on a host bridge),
  `tests/bngblaster.robot` 25 to 375 (the stream, session and ICMP
  client keywords), `tests/osvbng.robot` 33 to 340 (the CP and UP
  observations by name), `tests/06-dhcpv4-client` and
  `dhcpclient.robot` (a Linux subscriber), suites 32 and 33's case
  lists.

osvbng's own: ADR 0085 (the provenance rule), 0005 (the plugin `cgnat`
bare, a product deployable without BNG machinery), 0018 (the
unbundling, osvbng as the oracle), 0021 (resilience is not a phase),
0022 (intended state and resync), 0028 (the circuit's handover and
the Srg with typed prefixes), 0030 (the YANG shape; a `nat` root
after OpenConfig's as it arrives), 0032 point 5 (the capability
refusal pattern), 0034 and 0036 (no interface per session; the
input features and the encap DPO), 0038 (prefixes on the Srg with
per-state policy), 0045 (the CoA-mutable set and the services
re-run), 0047 (binapi idempotent), 0053 (the hardware hosts), 0060
(the owner worker, the handoff, the measured budgets),
`research/vpp-dataplane-performance.md` (the bar; "the exact class
of the v0 cgnat bug" at the first technique and the concurrency
doctrine's point 5), `research/porting-discipline.md`,
`vpp/plugins/CLAUDE.md` 34 to 96 and 189 to 212 (the worker-context
rules, the intersections, the anti-patterns), `vpp/plugins/bng_qos/
bng_qos.h` 446 to 456 (the owner rule's signature and semantics),
`api/proto/osvbng/up/v1/nat.proto`, `session.proto` 65 to 95 and 153
to 157, `capability.proto` 36 to 44 and 77 to 93, `sci.proto` 55 to
57, `design/up-contract.md` 76 and 145, `design/cp-admission-
pipeline.md` 19 to 80 (the stages; services at 5, install at 6),
`design/initial-plan-and-endgoal.md` 125 to 140, `design/v1-parity-
plan.md` 359 to 373 and 531 to 534, `internal/cp/qos/yang/osvbng-
qos.yang` 478 to 560 (the augment pattern), `internal/cp/pipeline/
yang/osvbng-subscriber-management.yang` 279 to 330 and 636 to 669,
`internal/cp/netinst/yang/osvbng-network-instances.yang` 150 to 200,
`internal/cp/aaa/radius/accept.go` 32 to 41 (the Veesix VSAs 1 to 3
under 66471), `design/qos.md` 480 to 540 (the measured budget table),
`research/qos.md` options 3 and 5 (the worker model this note
inherits).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| CGN-1 | A NAT pool MUST be dynamically allocated from the DBNG-CP to the DBNG-UP | TR-459.2 5.1 R-1 | done | TestPoolReconcilerProjectsToInstanceUPs; tests/36 "Both Members Converge And The Pool Reaches Both" |
| CGN-2 | NAT pool allocation to a DBNG-UP MUST be able to scale up or down with the number of subscribers | TR-459.2 5.1 R-2 | done | TestPoolReconcilerProjectsToInstanceUPs; tests/36 "Both Members Converge And The Pool Reaches Both" |
| CGN-3 | NAT pools no longer required MUST be made available for other DBNG-UPs to use | TR-459.2 5.1 R-3 | done | TestPoolReconcilerProjectsToInstanceUPs; tests/36 "Both Members Converge And The Pool Reaches Both" |
| CGN-4 | The DBNG-CP MUST be able to reserve a range of ports per outside address for static port forwarding | TR-459.2 5.1 R-4 | open | - |
| CGN-5 | A NAT policy MUST inform the DBNG-CP that the subscriber requires static port forwarding, and the DBNG-CP MUST ensure the assigned outside address has the port available | TR-459.2 5.1 R-5, R-6 | open | - |
| CGN-6 | The DBNG-CP MUST support both the CP-centric and the UP-centric model; the DBNG-UP MUST support either; the DBNG-CP MUST support the models the UP advertises and, when the UP advertises both, select one per UP and exchange only that model's IEs | TR-459.2 5.1 R-7 to R-10; 6.6.1 Table 8 | open | - |
| CGN-7 | NAT logging MUST be supported and include the subscriber's private IP, public IP, public port range and time of day; the log MUST contain enough to identify the subscriber (MAC address and circuit information where private addresses are duplicated) | TR-459.2 5.1 R-11 and the paragraph above it | done | TestAllocatorJournalsTheMapping; tests/36 "The Mapping And Its Counters Are In The Subscriber State" |
| CGN-8 | The DBNG-CP MUST manage the NAT pool allocated per DBNG-UP and MUST assign the initial public address and port range per subscriber | TR-459.2 5.2.1 R-12, R-13 | done | TestCommitEmitsNatMapping; tests/36 "Sixteen Subscribers Come Online Translated" |
| CGN-9 | The DBNG-CP MUST assign the NAT policy per subscriber in the SCi Session Establishment Request (the entity that creates the session carries the NAT service) | TR-459.2 5.2.1 R-14 | done | TestCommitEmitsNatMapping, TestReadAcceptNatPool; tests/36 "Sixteen Subscribers Come Online Translated" |
| CGN-10 | The DBNG-CP MUST be able to assign multiple NAT blocks, from different NAT pools, to a subscriber | TR-459.2 5.2.1 R-15 | done | TestAllocatorSecondBlockSameAddress, TestPortsExhaustedEventExtendsTheMapping; tests/36 "A Second Block Comes From The Same Address When The Pool Allows" |
| CGN-11 | The DBNG-CP SHOULD assign a public IP prefix per DBNG-UP to optimise routing advertisement, as a contiguous subnet; the CP must ensure minimum public address fragmentation | TR-459.2 5.2.1 R-16; 3.2.1; 3.3.3 | done | TestPoolVerifier, TestAllocatorPaired; tests/36 "Configuration With A Nat Pool Commits Over gNMI" |
| CGN-12 | The DBNG-CP MUST provide NAT logging capability, including for dynamic NAT block allocation | TR-459.2 5.2.1 R-17; 5.2.3 R-24 | done | TestAllocatorJournalsTheMapping (the allocation and release log lines; the IPFIX records are vbng #458's) |
| CGN-13 | In the UP-centric model the DBNG-CP MUST manage and assign pools per UP and configure the routes, manage NAT policies over the Mi, assign the policy per subscriber in the Session Establishment Request, and report block allocations and releases from the UP's Session Reports to the accounting or logging server | TR-459.2 5.2.2 R-18 to R-21 | open | - |
| CGN-14 | The DBNG-CP MUST monitor NAT pool usage per DBNG-UP, allocating additional addresses and reclaiming unused ones | TR-459.2 5.2.3 R-22 | done | TestPoolVerifier, TestAllocatorPaired; tests/36 "Configuration With A Nat Pool Commits Over gNMI" |
| CGN-15 | The DBNG-CP MUST be able to assign an outside IP subnet to the DBNG-UP where each outside address reserves some NAT blocks for dynamic allocation; every public address must reserve dynamic blocks, and a subscriber's additional blocks come from the same public address | TR-459.2 5.2.3 R-23; 3.3.3 | done | TestAllocatorSecondBlockSameAddress; tests/36 "A Second Block Comes From The Same Address When The Pool Allows" |
| CGN-16 | The DBNG-CP MUST be able to group subscribers that share both private and public prefixes and MUST control the resiliency state of both prefixes; the same SGRP id MUST advertise a subscriber's public and private prefix | TR-459.2 5.2.4 R-25, R-26; 6.4 | done | TestGroupPrefixesIncludeNatPools; tests/36 "A Switchover To up2 Keeps The Translated Source With Bounded Loss" |
| CGN-17 | The DBNG-CP MUST be able to assign public IP prefixes to the DBNG-UP for routing advertisement and MUST control the advertisement by the prefix's resiliency status; each member advertises on local policy | TR-459.2 5.2.4 R-27, R-28; 4.4 steps 1 and 5 | done | TestGroupPrefixesIncludeNatPools; tests/36 "A Switchover To up2 Keeps The Translated Source With Bounded Loss" |
| CGN-18 | The DBNG-CP MUST be able to assign a virtual MAC address for the private prefix for resiliency | TR-459.2 5.2.4 R-29 | done | TestGroupPrefixesIncludeNatPools; tests/36 "A Switchover To up2 Keeps The Translated Source With Bounded Loss" |
| CGN-19 | The DBNG-UP MUST support at least one NAT block per subscriber in the CP-centric model | TR-459.2 5.3.1 R-31 | done | TestCommitEmitsNatMapping, TestExhaustedPoolRefusesTheAdmission; tests/36 "Sixteen Subscribers Come Online Translated" |
| CGN-20 | In the UP-centric model the DBNG-UP MUST select the initial blocks by the policy the CP gave, MUST report every new block in a Session Report, SHOULD release blocks before session termination and report it, and MUST release every block on the Session Deletion Request | TR-459.2 5.3.2 R-32 to R-35 | open | - |
| CGN-21 | The DBNG-UP MUST be able to assign new NAT blocks to a subscriber that has fully utilised its current blocks, MUST be able to release blocks no longer used, and MUST report the current set of blocks to the DBNG-CP on every allocation or deallocation | TR-459.2 5.3.3 R-36 to R-38; 4.3 | done | TestPortsExhaustedEventExtendsTheMapping; tests/36 "A Second Block Comes From The Same Address When The Pool Allows" |
| CGN-22 | Where the DBNG-UP performs initial allocation the DBNG-CP MUST configure the NAT policies on each UP: the public addresses, block size, maximum blocks per private address and block aging time | TR-459.2 5.4 R-40 | open | - |
| CGN-23 | The DBNG MUST log NAT messages with the granularity of the 64-bit NTP timestamp of 6.6.9 (seconds and fraction since 1900, UTC), and both the DBNG-CP and the DBNG-UP MUST support NTP for the timestamp | TR-459.2 5.5 R-41 to R-43; 6.6.9 | done | TestAllocatorJournalsTheMapping (the CP's clock on the record; the 64-bit NTP rendering is vbng #458's) |
| CGN-24 | The SGRP MUST be supported for NAT DBNG-UP resiliency, with prefixes typed private (0x1) and public (0x2); a session's NAT state is established on the active and the backup member alike | TR-459.2 6.4 R-44; 4.4 steps 11 to 14 | done | tests/36 "A Switchover To up2 Keeps The Translated Source With Bounded Loss", "A Switchover Back To up1 Keeps It" |
| CGN-25 | The NAT apply action toward the access looks up existing mappings or port forwards and drops the packet on a miss; toward the network it checks for a mapping and may create one from the provided address and port range on a miss | TR-459.2 6.6.5 | done | tests/36 "Sixteen Subscribers Come Online Translated" (both directions; the plugin's in2out create and out2in drop on a miss) |
| CGN-26 | A port forward set replaces the subscriber's existing entries; an empty set deletes them all; the inside address, inside port, outside port and protocol are the quadruplet | TR-459.2 6.6.7 | open | - |
| CGN-27 | A session termination log event lists every NAT block the subscriber used; an IPoEv4-only termination releases the block and logs it while the session continues | TR-459.2 4.1.3 steps 1, 2 and 5 | done | TestNarrowReleasesTheMapping |
| CGN-28 | A CGN forwarding a transport protocol MUST fulfil that protocol's behavioural requirements: rfc4787 for UDP, rfc5382 for TCP, rfc5508 for ICMP (rfc5597 for DCCP) | rfc6888 3 REQ-1 | done | tests/36 "Sixteen Subscribers Come Online Translated" (the UDP and raw TCP streams) |
| CGN-29 | A CGN MUST have a default IP address pooling behaviour of Paired; it MAY let the administrator change it per application protocol; the same external address for every session of one internal address whatever the protocol | rfc6888 3 REQ-2; rfc7857 4 | done | TestAllocatorPaired, TestAllocatorSecondBlockSameAddress |
| CGN-30 | The CGN SHOULD NOT limit the size or contiguity of the external pool and MUST accept contiguous or non-contiguous external ranges | rfc6888 3 REQ-3 | done | TestPoolVerifier |
| CGN-31 | A CGN MUST support limiting the external ports (ICMP identifiers) assigned per subscriber; the limits MUST be administrator-configurable, MAY be per transport, and the CGN SHOULD rate-limit a subscriber's creation of new mappings | rfc6888 3 REQ-4 | done | tests/36 "An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing" (the per-subscriber limit beside it; the plugin's session_limit_drops) |
| CGN-32 | A CGN SHOULD support limiting state memory per mapping and per subscriber (sessions, filters), the limits SHOULD be configurable, and the allocation rate SHOULD be limitable | rfc6888 3 REQ-5 | done | the plugin's rate bucket on the owner (cgnat_in2out.c in2out_slow), its rate_limit_drops counter; tests/36 "An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing" |
| CGN-33 | It MUST be possible to administratively turn off translation for specific destination addresses and/or ports | rfc6888 3 REQ-6 | done | tests/39 "A Destination In The No-Translate Set Is Reached Untranslated" (the bypassed counter, the capture on the core's instance link); the bypass scenario of osvbng-vpp PERF.md |
| CGN-34 | A CGN is RECOMMENDED to use endpoint-independent filtering; address-dependent filtering MAY be used where it is known not to break the application | rfc6888 3 REQ-7; rfc4787 5 REQ-8; rfc5382 REQ-3 | done | TestPoolVerifier; tests/36 "Sixteen Subscribers Come Online Translated" (EIF: the downstream flow admitted to the open mapping) |
| CGN-35 | A deallocated external port SHOULD NOT be reallocated for at least 120 seconds, except where TCP is state-tracked (TCP ports MAY be reused at once), where ports are statically assigned per subscriber and constant across state loss, or where filtering was address- or address-and-port-dependent; the time and the number of ports in that state MUST be configurable; after a state loss ports in use SHOULD NOT be reallocated for 120 seconds | rfc6888 3 REQ-8 | done | TestAllocatorRestsAReleasedBlock, TestNatMappingRestsPortsAfterARestart; tests/36 "A Dataplane Restart Leaves One Mapping Per Subscriber, The Ports Resting Except For Their Own Flows" |
| CGN-36 | A CGN MUST implement a protocol giving subscribers explicit control over mappings, which SHOULD be PCP (rfc6887) | rfc6888 3 REQ-9 | open | - |
| CGN-37 | CGN equipment SHOULD be manageable, standards-based management RECOMMENDED | rfc6888 3 REQ-10 | done | tests/36 "Configuration With A Nat Pool Commits Over gNMI" |
| CGN-38 | When a dynamic mapping cannot be created for resource or quota reasons the CGN MUST drop the packet, SHOULD send ICMP Destination Unreachable code 1 (Host Unreachable) to the sender, SHOULD notify a management system, and MUST NOT delete existing mappings to make room | rfc6888 3 REQ-11 | done | tests/36 "An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing"; TestPortsExhaustedEventExtendsTheMapping |
| CGN-39 | A CGN SHOULD NOT log destination addresses or ports unless required administratively | rfc6888 3 REQ-12; rfc8158 4.1 | done | TestTemplatesCarryNoDestination; tests/41 "Every Block Allocation Is Recorded With Its Elements" |
| CGN-40 | The port allocation scheme SHOULD maximise port utilisation, SHOULD minimise log volume and SHOULD make port numbers hard to guess | rfc6888 3 REQ-13 to REQ-15 | done | TestPoolKeyGeneratedOnceAndJournaled; tests/36 the two switchover cases (the same outside port on the new member) |
| CGN-41 | A NAT MUST have Endpoint-Independent Mapping for UDP and for TCP; EIM mappings SHOULD be protocol dependent, with protocol-dependent EIM as the MUST default of any option | rfc4787 4.1 REQ-1; rfc5382 REQ-1; rfc7857 5 | done | tests/36 "Sixteen Subscribers Come Online Translated" (one outside port per inside port across destinations; the plugin's EIM table) |
| CGN-42 | A NAT MUST NOT have Port overloading as its port assignment for UDP or TCP; a source port in 0 to 1023 SHOULD map to that range and one in 1024 to 65535 to that range | rfc4787 4.2.1 REQ-3; rfc5382 REQ-7 | done | tests/36 "An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing" (the 17th flow refused; the plugin's per-block bitmap) |
| CGN-43 | Port parity preservation is RECOMMENDED by rfc4787 and MAY be disabled for dynamic mappings by rfc7857, which SHOULD leave a means to request it | rfc4787 4.2.2 REQ-4; rfc7857 8 | done | recorded in design/cgnat.md: parity is not preserved |
| CGN-44 | A NAT UDP mapping timer MUST NOT expire in less than two minutes (shorter per well-known destination port MAY), the value MAY be configurable, and a default of five minutes or more is RECOMMENDED | rfc4787 4.3 REQ-5 | done | TestPoolVerifier (a value below the floor refused by the schema's range) |
| CGN-45 | The mapping refresh MUST be outbound (a packet from inside to outside refreshes); inbound refresh MAY; an inbound packet that creates no session under EIF SHOULD NOT refresh; an outbound ICMP error or TCP RST answering an inbound packet SHOULD NOT refresh | rfc4787 4.3 REQ-6; rfc7857 7, 7.1 | done | the plugin's outbound refresh and inbound none (cgnat_in2out.c, cgnat_out2in.c); tests/36 the streams |
| CGN-46 | A NAT whose external interface may be configured dynamically MUST either keep its internal addresses from conflicting with the external network or translate between numerically conflicting internal and external nodes | rfc4787 REQ-7 | open | - |
| CGN-47 | The filtering behaviour MAY be configurable; EIF SHOULD be protocol dependent, with protocol-dependent EIF the MUST default of any option; the TCP filtering MAY differ from UDP's | rfc4787 5 REQ-8a; rfc5382 REQ-3a, 3b; rfc7857 6 | done | TestPoolVerifier (ADDRESS_DEPENDENT offered, address-and-port-dependent absent from the schema) |
| CGN-48 | A NAT MUST support hairpinning for UDP and for TCP, with the hairpinned packet carrying the external source address and port | rfc4787 6 REQ-9; rfc5382 REQ-8 | done | tests/40 "A Hairpinned UDP Flow Carries The Sender's Outside Address And Port"; the hairpin row on hw-x520 and hw-mlx5 |
| CGN-49 | ALGs for UDP-based protocols SHOULD be off; TCP ALGs other than FTP are RECOMMENDED off by default; an ALG, if present, SHOULD be administratively switchable per ALG | rfc4787 7 REQ-10; rfc5382 REQ-6 | open | - |
| CGN-50 | A NAT MUST have deterministic behaviour: it MUST NOT change its translation or filtering behaviour at any time or under any condition | rfc4787 8 REQ-11 | done | tests/36 "An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing" (the only load-dependent outcome a counted refusal) |
| CGN-51 | Receipt of any ICMP message MUST NOT terminate a NAT mapping or the TCP connection it was generated for; the default SHOULD NOT filter ICMP by source address; ICMP Destination Unreachable support is RECOMMENDED | rfc4787 9 REQ-12; rfc5382 REQ-10 | done | tests/40 "A Subscriber-Originated Port Unreachable Quotes The Outside Identity" and "Fragmentation Needed Reaches The Subscriber Through The NAT" (the mapping and the session intact after each) |
| CGN-52 | A packet from inside with DF set that exceeds the outgoing MTU MUST draw ICMP Fragmentation Needed to the host; with DF clear the NAT MUST fragment and SHOULD send the fragments in order | rfc4787 10 REQ-13 | done | tests/40 "Fragmentation Needed Reaches The Host Quoting The Outside Identity" (DF set) and "A Fragmented Datagram Reaches The Host And Comes Back" (DF clear, bng-pppoe-encap4 fragments) |
| CGN-53 | A NAT MUST receive in-order and out-of-order fragments and its out-of-order processing MUST be designed so that fragment floods do not compromise in-order processing | rfc4787 11 REQ-14 | done | tests/40 "A Fragmented Datagram Reaches The Host And Comes Back"; the fragments row on hw-x520 and hw-mlx5 (the reassembly's per-worker table and bound are VPP's) |
| CGN-54 | A NAT MUST support every valid TCP packet sequence for connections initiated inside or outside when permitted, the simultaneous open included; the rfc6146 state machine of rfc7857 Figure 1 SHOULD be implemented for tracking | rfc5382 REQ-2; rfc7857 2 | done | the plugin's rfc7857 machine (cgnat_session.h cgnat_tcp_advance); tests/36 the raw TCP streams across the switchover |
| CGN-55 | A NAT MUST NOT respond to an unsolicited inbound SYN for at least 6 seconds; an outbound SYN for the same connection in that window MUST silently drop the inbound one; otherwise the NAT SHOULD send ICMP Port Unreachable (3, 3) unless policy forbids it, in which case it MUST drop silently | rfc5382 REQ-4 | done | the machine's TRANS states; the unsolicited SYN is dropped silently for ever (REQ-4 a's policy, Brandon 2026-11-22: a ring of dropped SYNs on the worker is attacker-fillable), the 3,3 reply deferred by name in design/cgnat.md |
| CGN-56 | A TCP established-connection idle timeout MUST NOT be less than 2 hours 4 minutes (7440 s) and a transitory idle timeout MUST NOT be less than 4 minutes (240 s); both MAY be configurable; the open and closing transitory timeouts SHOULD be configurable separately with a 4-minute default RECOMMENDED | rfc5382 REQ-5; rfc7857 2.1 | done | TestPoolVerifier (the tcp-established floor) |
| CGN-57 | A TCP RST matching a mapping MUST be translated and the NAT SHOULD keep the session 4 minutes before deleting it if nothing else arrives; the RST's membership of the connection has to be verified | rfc7857 2.2 | done | the machine's CLOSING state on a RST (cgnat_tcp_advance); tests/36 the raw TCP streams |
| CGN-58 | A NAT translating TCP SHOULD translate ICMP Destination Unreachable (type 3) messages, Fragmentation Needed (3, 4) among them | rfc5382 REQ-9 | done | tests/40 "Traceroute Sees The UP As The First Hop And The Host As The Second", "A Subscriber-Originated Port Unreachable Quotes The Outside Identity", "Fragmentation Needed Reaches The Subscriber Through The NAT" |
| CGN-59 | A NAT MUST permit ICMP Queries from inside and their responses unless policy overrides; ICMP Query identifier mapping SHOULD be external-host independent; an ICMP Query session timer MUST NOT expire in less than 60 seconds and is RECOMMENDED configurable; query mappings MAY be deleted with their last session | rfc5508 3.1 REQ-1; 3.2 REQ-2; rfc7857 11 | done | TestPoolVerifier (the icmp floor); tests/40 "Both Subscribers Come Online Translated" (the Echo from the outside address with the mapped identifier); the icmp-echo row |
| CGN-60 | An ICMP Error with a failing ICMP checksum SHOULD be dropped; with a failing embedded IP checksum SHOULD be dropped; the NAT MUST traverse embedded IP options to the transport header, SHOULD NOT validate the embedded transport checksum, and MUST handle ICMP extensions | rfc5508 4.1 REQ-3 | done | the icmp-error rows on hw-x520 and hw-mlx5 (cgnat_icmp.h: a failing ICMP or inner IP checksum dropped and counted, the inner options traversed, the inner transport checksum untouched, the extension bytes carried); tests/40 the traceroute and Port Unreachable cases |
| CGN-61 | An ICMP Error from outside with no active mapping for the embedded packet SHOULD be dropped; with a mapping the NAT MUST revert the embedded IP and transport headers using the mapping, leave the type and code unchanged, and set the outer destination to the embedded packet's translated source | rfc5508 4.2.1 REQ-4 | done | tests/40 "Traceroute Sees The UP As The First Hop And The Host As The Second" (the hop 2 error from outside, reverted on the owner of the inner source port's block) |
| CGN-62 | An ICMP Error from inside with no active mapping for the embedded packet SHOULD be dropped; with a mapping the NAT MUST revert the embedded headers, keep the type and code, and translate the outer source | rfc5508 4.2.2 REQ-5 | done | tests/40 "A Subscriber-Originated Port Unreachable Quotes The Outside Identity" |
| CGN-63 | An ICMP Error about an ICMP Query MUST NOT refresh or delete the session of the embedded Query | rfc5508 4.3 REQ-6 | done | tests/40 "A Subscriber-Originated Port Unreachable Quotes The Outside Identity" (the session's idle time runs on through the error) |
| CGN-64 | All NATs MUST support traversal of hairpinned ICMP Error messages, the outer destination set to the embedded packet's translated source; this needs the external-to-internal address mapping held beside the query mapping | rfc5508 5 REQ-7; rfc7857 12 | done | tests/40 "A Hairpinned UDP Flow Carries The Sender's Outside Address And Port" (the receiver's Port Unreachable back through both halves) |
| CGN-65 | When a session cannot be created for resource or administrative reasons the NAT SHOULD send ICMP Destination Unreachable code 13 (Communication administratively prohibited) and drop the packet (rfc6888 REQ-11 chooses code 1 for a CGN) | rfc5508 6 REQ-8 | open | - |
| CGN-66 | The NAT MUST support Destination Unreachable, Time Exceeded and Echo Request and Reply, MAY support Redirect, Timestamp, Source Route, Address Mask, Parameter Problem and Router Advertisement, SHOULD NOT support Source Quench and Information Request, subject to a per-interface suppression policy | rfc5508 7 REQ-9, REQ-10 | done | tests/40 "A TTL-Limited Ping Reports Time Exceeded From The UP" and the traceroute case; the portless and icmp rows (type 3, 11 and 12 errors and the Echo pair pass, the rest drop and count) |
| CGN-67 | A NAPT SHOULD obfuscate the ephemeral port it assigns (rfc6056 section 4), only when the port must change if it preserves ports | rfc7857 9 | done | TestPoolKeyGeneratedOnceAndJournaled (the key never in state or a log line) |
| CGN-68 | A NAT SHOULD handle the IPv4 Identification field of translated packets as rfc6864 5.3.1 specifies | rfc7857 10 | done | the in2out row with DF clear (cgnat_ip_id_rewrite, the owner's sequence in the ID's low twelve bits); tests/40 "A Fragmented Datagram Reaches The Host And Comes Back" (the fragments keep their ID) |
| CGN-69 | A deterministic CGN SHOULD provide a method for administrators to test both mapping functions (external address and port to internal address, and the reverse) | rfc7422 2 | done | TestReverseInvertsForward, TestReverseAction; tests/38 "The Reverse Action Names The Subscriber From An Outside Address And Port" (gNMI and the CLI) |
| CGN-70 | A deterministic CGN SHOULD remove at least the system ports (0 to 1023) from the candidate list, allocates 1/(C+D) of the remaining ports per internal address by the configured algorithm, MUST use a subscriber's pre-allocated ports while any are available (for PCP reservations too), SHOULD allocate randomly within the subscriber's range, need not log translations inside it, and MUST log a dynamically assigned block from the overflow pool | rfc7422 2 steps 1 to 5 | done | TestDeterministicBlockFollowsTheAddress, TestDeterministicOverflowFromTheDynamicRange, TestPoolVerifierDeterministic; tests/38 "The Subscribers Come Online With Their Computed Blocks", "An Overflow Block Comes From The Dynamic Range And Is Logged" (the keyed choice within the range is the plugin's, in2out-range of PERF.md) |
| CGN-71 | Alarms SHOULD be configured on port utilisation thresholds of a deterministic CGN | rfc7422 2.2 | done | TestUtilisationAlarmCrossesOnce; tests/39 "The Utilisation Alarm Raised At The Threshold" (the leaf, the Warn once each way, the state leaf) |
| CGN-72 | A deterministic CGN MUST generate a record whenever its inside range, outside range, dynamic factor, maximum ports, algorithm or reserved ports change, SHOULD log it as a message and SHOULD repeat it daily; the record MUST carry at minimum the timestamp, I, inside mask, O, outside mask, D, M, A and R | rfc7422 3 | done | TestDeterministicRecordAtCommitAndDaily; tests/38 "The Configuration Record Was Logged At Commit", "A Changed Dynamic Factor Is Acknowledged And Logs The Record Again" |
| CGN-73 | Under deterministic allocation a failover needs no additional logging provided inside ranges are unique within the failover domain and the algorithm is known; overflow blocks are logged on whichever member allocates them | rfc7422 3.1 | done | tests/38 "A Switchover To up2 Keeps The Deterministic Source With Bounded Loss" (no record and no allocation written by the switchover), "A Switchover Back To up1 Keeps It" |
| CGN-74 | A device MUST be capable of translating when identical shared address space (100.64.0.0/10) ranges are used on two different interfaces | rfc6598 4 | done | TestPoolVerifierDeterministic (one prefix in two instances), TestDeterministicBlockFollowsTheAddress (disjoint blocks); tests/39 "One Subscriber Comes Online In Each Instance With The Same Address", "Traffic Flows Both Ways In Both Instances", "Releasing One Instance's Session Leaves The Other's Mapping" |
| CGN-75 | Packets with shared address space sources or destinations MUST NOT be forwarded across service provider boundaries and MUST be filtered on ingress links; routing information for the space MUST NOT be propagated across provider boundaries | rfc6598 4, 6 | done | recorded: the operator's export policy on the core peers (ADR 0038; design/cgnat.md, the third section); the pool advertises its outside prefixes alone |
| CGN-76 | A legal request names source address, source port and timestamp; the provider must store every mapping it creates for the retention period; pre-allocating port groups lets only the group allocation be recorded; accurate time keeping is vital | rfc6269 12 | done | TestReplayAfterReadsTheEventLogInKeyOrder, TestTcpReplaysAfterTheCollectorWasUnreachable; tests/41 "Every Block Allocation Is Recorded With Its Elements", "Events Replay After The TCP Collector Was Unreachable", "A CP Restart Resumes From The Cursor" |
| CGN-77 | A NAT device implementing IPFIX logging MUST follow rfc7011; each event of Table 2 SHOULD be logged unless administratively prohibited; a device MAY log to several collectors; the collector list and its addressing survive restarts | rfc8158 4 | done | TestGoldenMessages, TestLoggingVerifierAndDecode, TestLoggingReconcilerConfiguresTheExporter; tests/41 "Configuration With Collectors Commits Over gNMI", "Templates Arrive Ahead Of The Data Over UDP And Over TCP" |
| CGN-78 | A device implementing a NAT event MUST support that template's mandatory IEs; the Port Block Allocation and De-allocation events (natEvent 16 and 17) carry timeStamp, natEvent, sourceIPv4Address, postNATSourceIPv4Address and portRangeStart as mandatory, portRangeEnd and natInstanceID optional; consecutive blocks MAY be consolidated | rfc8158 4.6; 4.6.10 Table 21 | done | TestGoldenMessages, TestEveryEventKindHasItsTemplateAndUdpMessagesAreBounded; tests/41 "Every Block Allocation Is Recorded With Its Elements", "A Session's End Is Recorded As A De-allocation" |
| CGN-79 | The historic events 1 and 2 SHOULD NOT be used; when destination information is suppressed a session event carries what a BIB event carries and the device SHOULD NOT send both | rfc8158 4.3; 4.6.1 | done | tests/41 "No Session-Level Event Is Exported" (natEvent 1, 2, 4 and 5 never sent; the templates hold no destination) |
| CGN-80 | Addresses Exhausted (3, with natPoolID) and Ports Exhausted (12, per postNATSourceIPv4Address and protocol) events SHOULD be rate-limited by the device before export; the per-user quota event (13 with natQuotaExceededEvent 3 and maxEntriesPerUser) carries the subscriber's sourceIPv4Address | rfc8158 4.6.5, 4.6.6, 4.6.7.3, 5.2 | done | TestUdpTemplatesAheadRefreshedAndSequence (the rate limit), TestEveryEventKindHasItsTemplateAndUdpMessagesAreBounded; tests/41 "A Pool's Exhaustion Is Recorded And Rate-Limited", "A Subscriber's Exhausted Block Is Recorded Per Address And Protocol", "A Subscriber Over Its Session Limit Is Recorded As A Quota Event" |
| CGN-81 | A collector MUST accept several templates from one device and MUST distinguish devices by the Observation Domain ID; the exporter is RECOMMENDED to use a domain id unique per device | rfc8158 4.2, 5.1; rfc7011 3.1 | done | TestGoldenMessages (the domain id in every header); tests/41 "Configuration With Collectors Commits Over gNMI" |
| CGN-82 | The IPFIX header carries version 10, the export time in seconds since 1970, a sequence number that counts data records per stream modulo 2^32 and is not advanced by templates, and the observation domain id | rfc7011 3.1 | done | TestUdpTemplatesAheadRefreshedAndSequence; tests/41 "The Sequence Numbers Count Data Records Only" |
| CGN-83 | Template ids are 256 to 65535, unique per transport session and observation domain; templates SHOULD be sent ahead of the data they describe; a collector MUST NOT reuse templates across transport sessions | rfc7011 3.4.2.1, 8 | done | TestUdpTemplatesAheadRefreshedAndSequence, TestTcpReplaysAfterTheCollectorWasUnreachable; tests/41 "Templates Arrive Ahead Of The Data Over UDP And Over TCP" |
| CGN-84 | Over UDP the exporter MUST retransmit every active template periodically at a configurable interval, SHOULD send several copies before the first data record, MUST NOT send template withdrawals, and MAY reuse a template id only after three intervals | rfc7011 8.4 | done | TestUdpTemplatesAheadRefreshedAndSequence (two copies ahead, the refresh, no withdrawal); tests/41 "Templates Arrive Ahead Of The Data Over UDP And Over TCP" |
| CGN-85 | SCTP with PR-SCTP MUST be implemented by a compliant implementation; UDP and TCP MAY; the collector listens on 4739 (4740 secured) and both ends MUST allow another port | rfc7011 10.1 | deferred | design/cgnat.md, the fourth section (ADR 0062 point 17: SCTP waits for a collector that needs it; UDP and TCP are built) |
| CGN-86 | UDP MUST NOT be used unless the application tolerates loss; the collector SHOULD detect loss from the sequence number; a valid UDP checksum MUST be included; the message MUST fit the PMTU, 512 octets when unknown SHOULD; an exporter MAY duplicate to several collectors | rfc7011 10.3 | done | TestEveryEventKindHasItsTemplateAndUdpMessagesAreBounded (no message over 512 octets), TestVariableLengthAndBounds; tests/41 "The Sequence Numbers Count Data Records Only" |
| CGN-87 | Over TCP the exporter initiates the connection, MUST account for records it drops when its buffer is full, SHOULD reconnect after an abnormal close with configurable timeouts and MUST NOT retry more often than once a minute by default, and SHOULD shut the connection down cleanly | rfc7011 10.4 | done | TestTcpReplaysAfterTheCollectorWasUnreachable, TestRetentionDropsAndCounts, TestExporterSurvivesJournalFailures; tests/41 "Events Replay After The TCP Collector Was Unreachable", "Aged Events Are Dropped And Counted" |
| CGN-88 | Information Element ids 1 to 32767 are IANA's; an enterprise-specific element is an id in the same range under a registered PEN (Veesix's 66471) | rfc7012 4 | done | TestGoldenMessages (the enterprise bit and PEN 66471 in the field specifier) |
| CGN-89 | The NAT state vocabulary has four levels, instance, protocol, address pool and subscriber, with cumulative counters: translations, address and port map creations, limit drops, mapping failure drops and fragment drops; the subscriber table carries the internal address and its realm | rfc7659 3.1.4, 3.3.3 | done | TestNatBlockFollowsTheLastReport, TestPoolStateFollowsTheStatus, TestNatPoolStatusesFromTheDump; tests/36 "The Mapping And Its Counters Are In The Subscriber State" |
| CGN-90 | Pool usage high and low, instance address and port map entries high and subscriber port map entries high are threshold notifications with a rate control each, disabled by default; pool usage is a percentage of the pool's available ports | rfc7659 3.1.2, 3.3.6 | done | TestPoolStateFollowsTheStatus (usage-percent in the pool's state; the threshold notifications are vbng #458's) |
| CGN-91 | A port map entry is traceable from the external realm, address, port and protocol to the internal realm, address, port and subscriber | rfc7659 3.3.9 | done | TestNatBlockFollowsTheLastReport; the plugin's show cgnat mappings and sessions by address; tests/36 "The Mapping And Its Counters Are In The Subscriber State" |
| CGN-92 | Every piece of NAT dataplane state has exactly one writer: per-worker session tables and allocators owned by one worker, no lock on the packet path, no pool_get or pool_put on a shared pool from a worker, no barrier taken by a worker, no main-thread walk over worker state; a packet off its owner takes one bounded handoff and nothing else blocks | osvbng CLAUDE.md rule 4; research/vpp-dataplane-performance.md concurrency doctrine 1 to 6; ADR 0060 point 3; v0 incident 5daa688 (plugin #1) | done | the plugin's shape (cgnat.h, the affinity statement); perf/cgnat-baseline.sh churn and handoff rows on hw-x520 and hw-mlx5 |
| CGN-93 | No barrier from the dataplane and none on a churning path: a mapping add or delete reaches its owner by the per-worker interrupt pattern, expiry is lazy per thread on the owner, and the only barrier is a one-shot configuration change (a pool appearing or leaving) | vpp/plugins/CLAUDE.md Context B and anti-patterns; v0 audit C5, C6 and 5daa688 | done | tests/36 "No Barrier Was Taken For A Mapping"; the churn row (1000 mappings up and down five times, the barrier count unchanged, 20 ms on hw-x520) |
| CGN-94 | An ICMP echo through the NAT and an ICMP error about a translated flow are translated on the owner with no main-thread detour and no handoff of a packet already on its owner; the translated echo path has a Clocks/Packet budget row and a latency measurement at one packet per second on the hardware hosts, so a bimodal RTT or a periodic stall is a merge failure | ADR 0060 point 10; v0 AUDIT.md Finding #8 and audit C6 | done | the rtt row on hw-x520 and hw-mlx5 (one population, median 3 and 16 microseconds); the icmp-echo, icmp-error-out2in and icmp-error-in2out rows of vbng #456 (5 to 48 over the in2out row, on the owner, no handoff) |
| CGN-95 | The NAT plugin is a peer of bng_ipoe and bng_pppoe, not a dependent: its tables are keyed by inside address and VRF, never by a session; its nodes sit on the inside interface's arc and behind the outside prefixes' DPO; a standalone CGNAT user plane runs it with no session plugin loaded, its mappings from static configuration through the same NatPool and NatMapping entities | ADR 0005; ADR 0018; initial-plan-and-endgoal.md phase 4; v0 issue #242 | done | TestDataplaneProfileRefusedUnderACircuit, TestStaticMappingReconciler, TestStaticMappingRunsOnTheInstancesRoutedInterfaces; tests/42 "Both User Planes Restart Without The Session Plugins", "The Host Is Translated Both Ways With The Pinned Block Honoured", "A Session Plugin Is Never Needed"; osvbng-vpp perf/cgnat-standalone.sh |
| CGN-96 | No writable cache line is shared between workers on the packet path: sessions, LRU lists, port slices and counters are per worker; the shared flow lookup is read lock-free and written only by the owner's worker for its own entries; per-packet session fields are written by the owner alone | research/vpp-dataplane-performance.md technique 1; v0 audit C4 | done | the plugin's shape; the churn and handoff rows |
| CGN-97 | The out2in owner is found from the outside address and port with no shared lookup on the reverse path (the block-to-owner table read-mostly, or the port arithmetic), and the in2out owner from the mapping the inside address names; the handoff fraction under RSS and the cross-socket case are measured before the merge | research/vpp-dataplane-performance.md doctrine 4; ADR 0060 point 10; nat44_ed.c 747 to 758 | done | the handoff rows on hw-x520 and hw-mlx5 (the block owner table on out2in, the owner table on in2out) |
| CGN-98 | The in2out, out2in, handoff and ICMP paths each carry a Clocks/Packet budget stated from the 346-cycle baseline and ADR 0060's measured rows, measured on the hardware hosts in release builds at full vectors and at 10 million sessions per worker, with the per-packet cache footprint of the lookup stated; a number above budget fails the merge | osvbng CLAUDE.md rule 4; ADR 0060 point 10; design/qos.md 480 to 540 | done | the measured tables in design/cgnat.md As built (the create row amended by Brandon on 2026-11-21; the ICMP, hairpin, fragment and cross-socket rows of vbng #456) |
| CGN-99 | Every binapi add of a pool, mapping or bypass that exists succeeds and changes nothing, every delete of what is absent succeeds, an add naming an existing object is its new shape in that one handler, and the driver sends nothing for an unchanged re-assert; a mapping is one call | osvbng CLAUDE.md rule 12; ADR 0047 | done | TestApplyNatMappingIsOneUpsert, TestApplyNatPoolIsOneUpsert; tests/36 "A Pool CoA Moves A Session's Block" |
| CGN-100 | Nothing that names a pool, mapping, block or subscriber outside one UP is a node-local handle: the mapping is keyed by the network instance name and the inside address, the pool by its name, the block by outside address and port range; no sw_if_index, fib index or pool index crosses the SCi or is persisted | osvbng CLAUDE.md rule 5; v0 osvbng_cgnat.api 163 (sw_if_index on the mapping) | done | TestApplyNatMappingResolvesTheCircuit (no handle on the entity) |
| CGN-101 | The NAT entities for a session reach every member of its group identically, the backup installing the same mapping as the active; a switchover changes who forwards and nothing of what either holds; translation sessions are the UP's own and are re-created by traffic on the member that forwards; CP failover restores the blocks from the journal and the pools from the committed tree | osvbng CLAUDE.md rule 10; ADR 0021; TR-459.2 4.4; rfc7422 3.1 | done | tests/36 the two switchover cases; TestPoolReconcilerProjectsToInstanceUPs |
| CGN-102 | A restart of the CP, of the UP agent or of the dataplane converges the mappings against the journal with no duplicate, no orphan and no subscriber left untranslated or silently un-translated; the UP's intended-state resync covers mappings as it covers sessions | ADR 0022; v0 suite 34 and audit finding "nothing reconciles mappings" | done | TestAllocatorRebuildsFromJournal, TestRestoreReassertsAMappingWithoutItsEntity, TestAdoptionClaimsNatPoolsAndMappings; tests/36 the CP restart and dataplane restart cases |

## Options the spec leaves open, and the choice

Each option is stated with the choice this note recommends. ADR 0062
decided them on 2026-11-21, every one put to Brandon through the
question tool and every recommendation taken; nothing below is chosen
inline (rule 8a). The grill added two decisions the first draft had
not asked: the keyed port choice within the block (option 3, for the
switchover of option 6) and the pool's `max-sessions` with its resize
class (options 5 and 11). The paragraphs marked "Decided" record
where the first draft differed.

### 1. CP-centric against UP-centric block allocation

TR-459.2 3.3 offers two models. In the CP-centric one (3.3.1) the CP
manages the pools, assigns the initial block at session creation
and may reserve dynamic ranges on the UP; the UP allocates extra
blocks from the reserve and reports them (4.3). Its stated benefits:
the block is guaranteed before the session forwards, no extra SCi
messages for the initial block, only the SCi is needed, and the CP
holds the complete log record (3.3.1.1: addresses, block, MAC,
circuit, time) and can gate admission on pool exhaustion. In the
UP-centric one (3.3.2) the CP distributes pools and policies and the
UP picks the address and block itself, reporting each by Session
Report (R-32, R-33); its benefits are no reserved blocks and one
reporting path, its costs two extra messages per session, the Mi as
well as the SCi, and a session that can fail when the UP's pool is
empty. R-7 says the CP MUST support both; R-8 lets the UP support
either. v0 was CP-centric (ADR 0006: the Go allocator, the block
programmed with the mapping) and the capability enum carries both
modes with a comment deferring UP-centric to a later issue.

Choice: CP-centric, as the v0 draft and v0 chose, with the block on
the entity that creates the session (CGN-8, CGN-9, CGN-19). The
admission pipeline's services stage (cp-admission-pipeline.md stage
5) resolves the pool from the service profile or RADIUS, the address
stage has already given the inside address, so the allocator can
pick the block before install (stage 6) and the UP never forwards an
untranslated packet of a NAT subscriber (TR-459.2 4.1.1 step 3: the
CP knows both addresses before the session creation request). The
log record is complete on the CP (option 7). The UP-centric model
stays in the capability enum and is not built: no UP advertises it,
the entity shape admits it (a NatMapping the UP reports instead of
receives), and CGN-6 and CGN-13 close as deferred with that reason.
Dynamic additional blocks (CGN-10, CGN-15, CGN-21) are the CP's too
in this model: the UP reports block exhaustion for a subscriber as a
status event and the CP allocates the next block from the same
address (3.3.3's paired rule) and re-asserts the mapping; the UP
never allocates. This keeps every allocator in one place with one
writer per key (ADR 0013's lesson) and the HA projection trivial
(option 6). Decided (ADR 0062 point 1): the reserved dynamic ranges
on the UP that 3.3.1 describes are not built; a second block is a CP
round trip, which TR-459.2 Appendix I says to keep rare by sizing
the first block for the whole session.

### 2. PBA and deterministic together at M2, or PBA first

rfc7422 makes a deterministic CGN an algorithm the CP can run as
easily as the UP: `(outside, range) = f(inside)` and its inverse
(CGN-69, CGN-70). TR-459.2 3.1.2 names rfc7422 as the logging model
and the CP-centric model assigns the block per subscriber (CGN-8),
so a deterministic pool is the CP computing the block instead of
picking one from a bitmap; the UP sees an identical NatMapping.
v0 configured it, never programmed a mapping for it, skipped both
suites with no reason recorded, and ADR 0006's conformance note
admits "does not pass traffic" (defect 12 below). The parity plan
lists suites 09 and 11 in WP9's exit.

Choice: both at M2, deterministic as an allocator mode of the CP
with no UP code of its own. The pool's `mode` is PBA or
DETERMINISTIC; a deterministic pool carries rfc7422's variables
(the inside range I per network instance, the outside range O, the
dynamic factor D, the maximum ports M, the algorithm A limited to
SEQUENTIAL at M2, the reserved ports R as the port range's start),
the verifier derives C and the ports per subscriber and refuses a
pool whose ratio leaves fewer ports than one block (the v0 crash
loop of audit item 1), the allocator computes the block for the
session's inside address (CGN-70 step 2), and the overflow blocks of
D > 0 come from the dynamic range by the PBA allocator and are logged
as PBA blocks are (CGN-70 step 4). The deterministic record of
CGN-72 is the committed pool configuration, emitted as an IPFIX
options record and a log line at commit and daily (option 7). The
reverse function is a gNMI action and CLI command on the CP (CGN-69)
and a unit test proves the inverse on every algorithm offered.
det44's formula (det44.h 286 to 318) is the same arithmetic as
rfc7422's sequential algorithm and is cited, not linked: det44's
sessions are a flat vector claimed by CAS with a main-thread walker
(det44.c 300 to 334), which fails the bar, so nothing of det44 runs
on the UP. Decided (ADR 0062 point 2): STAGGERED, ROUND_ROBIN and
INTERLACED (rfc7422 algorithms 1 to 3) wait for a customer who
names one.

### 3. The block lifecycle

What the sources fix: a block is a range of ports from one outside
address (TR-459.2 2.3), the usable range is 1024 to 65535 (Appendix
I; rfc7422 step 1 reserves the system ports), a subscriber's
additional blocks come from the same outside address (3.3.3,
rfc6888 REQ-2's paired rule), the CP may give several blocks from
different pools (R-15), a released port SHOULD rest 120 seconds
except for state-tracked TCP (CGN-35), the per-subscriber limit of
ports MUST be configurable (CGN-31), exhaustion drops the packet,
SHOULD answer ICMP code 1 and MUST NOT evict (CGN-38), and the
scheme SHOULD maximise utilisation, minimise logs and resist
guessing (CGN-40). v0: 512-port blocks, four blocks per subscriber
of which only the first could ever be allocated, 2000 sessions per
subscriber, a 120-second reuse hardcoded, no in-use tracking so a
live port was handed out again at the 513th flow and PORT_EXHAUSTED
never fired, and a sustainable rate near one new flow per second per
subscriber (audit "the port budget", osvbng-vpp #27).

Choice, each leaf on the pool with the operator stating it (rule
8a, no derived defaults beyond the standards' numbers):

- `block-size` (ports per block, mandatory; the verifier refuses a
  size that does not divide the port range).
- `max-blocks-per-subscriber` (default 1, TR-459.2 Appendix I's
  "allocate a block adequate for the entire session"; a value above
  1 enables the CP's dynamic second block of option 1 on the UP's
  exhaustion report, always from the same address).
- `max-sessions-per-subscriber` (CGN-31, mandatory), enforced on the
  owner per mapping with the drop counted; a `session-rate-limit`
  per subscriber (CGN-31c, CGN-32) as a token bucket on the owner,
  optional.
- `port-reuse-timeout` (default 120 s, CGN-35; the TCP exception of
  REQ-8a taken: a TCP port whose session closed through the state
  machine is reusable at once, a UDP or ICMP port rests). The in-use
  state is a bitmap per mapping on the owner (one bit per port of
  the block, 64 bytes for 512 ports) and the rest timer a per-port
  timestamp ring the owner writes; the v0 defect of no in-use
  tracking cannot recur because allocation tests the bitmap.
- Port choice inside the block. The first draft said random within
  the free ports (rfc7422 step 3 and rfc7857 9's obfuscation,
  CGN-40, CGN-67). Decided otherwise (ADR 0062 point 7): the outside
  port is a keyed function of (inside port, protocol) within the
  block, linear probe on a collision, the key a 64-bit secret per
  pool generated by the nat component at the pool's first commit,
  journaled as a pool record, carried on the NatPool entity and
  never shown in state. The reason is option 6: a backup member
  holds the mapping but no session and no EIM entry, so only a
  deterministic choice both members compute gives an established
  flow the same outside port after a switchover; a random choice
  would break every established flow. rfc6056's obfuscation is met
  within the block by the key. Parity is not preserved (CGN-43's
  rfc7857 allowance; nothing of ours negotiates RTP pairs). The
  source-port-range rule of CGN-42 (a source in 0 to 1023 keeps that
  range) is n/a inside a block that starts at 1024 or above;
  recorded.
- `max-sessions` (ADR 0062 point 11): the translation sessions the
  pool may hold on one UP, divided across that UP's workers at enable
  into fixed per-worker pools; exhaustion a counted refusal shown in
  the pool's state. A resize is a one-shot barrier that allocates the
  new pools and clears the old; the block survives and every flow
  resumes on its next packet with the same outside port; the leaf is
  entity-disruptive in the datastore (acknowledged with a warning
  saying so) and a shrink below the live session count is refused by
  the UP at apply with the count in the reason. A hitless chunked
  migration on the owner is deferred by name.
- Exhaustion of the block: the packet dropped, counted per subscriber
  and per pool, ICMP Destination Unreachable code 1 sent to the
  subscriber at a rate limit (CGN-38), a quota event to the CP for
  the IPFIX quota record (CGN-80), and no eviction. Exhaustion of the
  pool at admission: the CP refuses the session with the reason
  logged (TR-459.2 3.3.1.1's "halt subscriber state creation") and
  an Addresses Exhausted event (CGN-80).
- The pool's outside addresses are prefixes in the outside network
  instance, contiguous or not (CGN-30); a per-pool `excluded`
  address list replaces v0's blacklist; the usable block count per
  address is derived from the range and the size and shown in state.

### 4. Mapping and filtering behaviours

The MUSTs: EIM for UDP and TCP (CGN-41), no port overloading
(CGN-42), paired pooling by default (CGN-29), determinism (CGN-50),
hairpinning (CGN-48). The SHOULDs with a choice: EIF by default,
ADF allowed where it is known not to break the application (CGN-34,
CGN-47); EIM and EIF protocol dependent by default (rfc7857 5, 6);
inbound refresh off (CGN-45). nat44-ed implements address-and-port-
dependent mapping and filtering (nat44_ed_doc.rst 11 to 27: a flow
is a 6-tuple, which is what "endpoint dependent" means) and its
EIM-shaped tables are the older nat44-ei; v0 stored a filtering enum
it never read and keyed everything by the 5-tuple, so it was
symmetric NAT in practice (audit F1) and could neither hairpin nor
accept an inbound packet to an open mapping.

Choice: EIM with EIF by default and ADF as the pool's other
`filtering` value; APDF is not offered (it is what v0 had by
accident and what the RFCs discourage for a CGN). Protocol-dependent
mapping and filtering, no option for protocol-independent (the MUST
default of rfc7857 5 and 6; the option waits for a need). Paired
pooling only (`address-pooling` ARBITRARY is deleted from the v0
draft: a CGN's rule is the same address per subscriber, rfc7857 4,
and the block already pins the address; soft-APP of rfc7857 4 is
the dynamic second block of option 1, which keeps the address, so
a subscriber whose address has no block left is refused a second
block, counted, and never moved). The tables this needs on the
owner: a mapping table keyed by (inside VRF, inside address,
protocol, inside port) giving the outside port, the EIM half; a
session table keyed by the 5-tuple plus VRF for the per-flow state
(timers, TCP state, counters); and the reverse keyed by (outside
address, protocol, outside port) for EIF, which under EIF admits an
inbound packet to an open mapping and creates its session on the
owner (CGN-25's "network" half for inbound traffic is bounded by the
mapping existing; a packet to a port with no mapping is dropped and,
for TCP, answered per CGN-55 after 6 seconds at a rate limit).
Hairpinning (CGN-48, CGN-64) is in2out finding the destination
inside a pool's outside prefixes: the packet is handed to the
destination mapping's owner (option 5) and takes the out2in path
there with the source already translated, so the hairpinned packet
carries the external source. Inbound and outbound refresh per
CGN-45; a TCP RST or an outbound ICMP error does not refresh (the
state machine of option 4's TCP tracking marks them). Determinism
(CGN-50) is a property of the design: no behaviour changes with
load; the only load-dependent outcome is a refused new session.

### 5. The worker model

The doctrine (research/vpp-dataplane-performance.md 1 to 6) and ADR
0060 point 3 fix the shape: one owner worker per subscriber chosen
by bng_qos's rule in the access port's NUMA-local set, handoff only
off-owner, no lock on the packet path, no shared pool written by a
worker, no walker. nat44-ed's model (cgnat-worker-model.md's ten
facts, verified at source above): per-thread session pools and LRU
lists, one shared `flow_hash` whose value names the owner, in2out
owner by a hash of the inside address, out2in owner by port
arithmetic over per-thread port slices (`port_per_thread`,
`get_thread_idx_by_port`), handoff only when the target differs,
lazy expiry on create, no barrier calls of its own, nothing
NUMA-aware. Two of its choices fail our bar: the single shared
bihash is written by every worker (a bucket lock per write; reads
spin while a writer holds the bucket), and every API handler runs
under VPP's barrier, which at per-subscriber mapping churn is the
barrier-on-a-churning-path anti-pattern. v0 reverted its per-worker
attempt after measuring a handoff of every packet on a KVM guest
(defect 2 below) and ended with a shared pool, a spinlock on the
create path, unlocked per-packet writes and a 10-second walk under
the barrier (defects 1 and 3).

Options for the owner and the reverse path:

- (a) nat44-ed's rule as written: the CP ignorant of workers, the
  out2in owner `workers[(port - 1024) / port_per_thread]`, which
  requires every block to lie inside one worker's slice: either the
  CP learns each UP's worker count and slices (an SRG pair then
  needs identical layouts, cgnat-worker-model.md's open decision),
  or the owner is derived from the block the CP chose (owner = block
  index modulo the worker count) with no NUMA-local choice.
- (b) The block-to-owner table: at mapping add the plugin chooses
  the owner by bng_qos's rule (the inside circuit's port, seed the
  block's index) and writes it into a read-mostly array per outside
  address indexed by block (two bytes per block; 128 entries per
  address at 512-port blocks, 64 KB for a /24 pool, cache resident).
  The entry is written by the owner itself when the interrupt of
  option 15 delivers the mapping, never under the barrier (CGN-93):
  one aligned two-byte store per block, which readers race benignly
  because a packet to a block whose mapping is not yet installed is
  dropped as unmapped on whichever worker reads the stale entry and
  the entry is cleared by the owner only after the mapping's
  sessions are gone. out2in derives the block index from
  the destination port by arithmetic and reads the owner from the
  table: one L1 load and no shared lookup, no CP knowledge of
  workers, NUMA-local owners kept, and the CP's allocator untouched.
  ICMP errors read the inner header's port the same way; a hairpin
  reads the destination's block.
- (c) A flow-hash first as nat44-ed: rejected for the reverse path,
  since the owner must be known before any per-worker table can be
  consulted and a shared flow hash is what (b) removes.

Choice: (b), decided (ADR 0062 point 5): (b) replaces the division
by a table load to keep ADR 0060's NUMA-local owner and the CP's
ignorance of worker layouts; (a)'s variant without CP knowledge
(owner = block index modulo the worker count, the cross-socket cost
measured rather than avoided) was rejected. The in2out side: the mapping
table is per worker and keyed by inside address, so the first node
on the inside arc must find the owner before the lookup: a
read-mostly table from (inside VRF, inside address) to owner is the
same shape as (b) and is written at mapping add; a packet on its
owner continues, one off it is enqueued once (`vlib_buffer_enqueue
_to_thread`, drops counted as congestion, nat44_ed_handoff.c 263).
The session's QoS owner (ADR 0060 point 3, seeded by the session
index) and the NAT owner are chosen by the same rule with different
seeds, so a subscriber's upstream may take two hops today (policer
on one worker, NAT on another); the fix is one seed, decided (ADR
0062 point 5, amending ADR 0060 point 3): bng_ipoe and bng_pppoe
seed the QoS owner with a hash of the session's IPv4 address and
network instance when it has one (the index seed stays for a session
without one), so that the NAT mapping, seeded the same way, lands on
the same worker and the upstream takes one hop at most; built in the
second implementation issue. Downstream the port tree's owner
(ADR 0060 point 5) stays where it is: out2in translates on the NAT
owner and the encap node shapes on the tree's owner, two directions
and two owners, the doctrine's third resolution.

Per-worker state on the owner: the mapping (block, bitmap, in-use
ring, counters), the EIM table, the session pool with per-protocol
LRU lists, the reverse table for EIF, all in that worker's pools and
bihashes, allocated fixed at enable from the pool's `max-sessions`
divided across the UP's workers (option 3; vpp/plugins/CLAUDE.md:
never pool_get on a shared pool from a worker; a fixed pool never
moves). Expiry is nat44-ed's lazy rule
(nat44_ed_inlines.h 326 to 357): on each session create the owner
looks at the oldest entry of the protocol's LRU list and frees it if
expired, so there is no walker, no barrier and constant work per
create; a per-worker interrupt node sweeps the lists when a pool is
deleted or a mapping is withdrawn, bounded by the mapping's session
list (v0's c543b72 shape without the barrier). Counters are per
thread per mapping and per pool, summed off the path for the state
tree.

### 6. What the UP keeps, what the CP holds, what HA carries

TR-459.2 4.4 establishes the resilient NAT session on both members
with one SGRP carrying the private and the public prefix (CGN-16,
CGN-24), each member advertising on its local policy (CGN-17), the
virtual MAC on the private side (CGN-18). ADR 0028 and ADR 0038
already give the Srg typed prefixes with per-state policy and the
virtual MAC. rfc7422 3.1 says a deterministic failover needs no
extra logging; a PBA block survives a failover because the CP holds
it. v0 synced mappings to the peer by event and bulk on heal (pkg/
ha/cgnat_sync.go), restored them through the activation path, and
its HA suites stopped every session before the switchover and
re-established them on the new active (suites 12 and 13), which is
not hitless and did not test what a backup holds; osvbng #399
records a graceful switchover after which restored sessions with
CGNAT mappings did not forward.

Choice: the CP holds the block (the mapping entity, journaled with
the session as a supporting entity, restored on CP failover like
every entity) and projects it to every member the placement names
exactly as the session (rule 10, CGN-101): the backup installs the
mapping and its owner tables and holds no translation session until
it forwards. Translation sessions are the UP's own (nat44-ed's
`snat_session_t`, our per-worker pool) and are never synced: on a
switchover the new active receives the subscriber's next outbound
packet, finds the mapping and creates the session; an established
TCP connection survives because the keyed port choice of option 3
gives it the same outside port from the same block (the mapping and
the key are identical on both members; the first draft said "EIM
gives it the same port", which EIM alone does not: EIM keeps a
mapping stable once made and says nothing about which port a fresh
one gets), the state machine picks the flow up mid-stream (an
outbound non-SYN segment creates an established session), and EIF
admits the server's next segment to the open mapping; the flows that
break are those whose first-choice slot collided on the new member,
and the exit suite measures that loss as a bound (ADR 0062 point 7;
UP-to-UP session sync deferred by name); an inbound
packet that arrives before any outbound one on the new active is
admitted under EIF to the mapping and its session created there
(CGN-54's simultaneous-open shape is this case). A UDP flow likewise.
The exit suite proves it: streams running through a switchover both
ways with the translated address and port unchanged and bounded
loss, bngblaster's NAT streams reporting the same resolved source
(Oracles). The pool's outside prefixes are the Srg's public prefixes
(CGN-17) advertised by the active, the inside prefix the private one
with the virtual MAC (CGN-18); the pool names its network instances
and the Srg carries the prefixes with `advertise_when_backup` as ADR
0038 projects them. CP failover: the blocks are in the journal and
the pools in the committed tree; the allocator's bitmap is rebuilt
from the journal's mappings at startup (ADR 0022's intended state),
and the UP keeps translating meanwhile (ADR 0003). Restart and
resync (CGN-102, v0 suite 34): the UP's intended-state mirror and
adoption cover mappings as entities; a dataplane restart re-asserts
every mapping from the agent's mirror; the port-reuse rest after a
state loss (CGN-35's last sentence) is honoured by the owner
starting every block's rest ring at the restart time, so no port is
handed out for 120 seconds after a dataplane restart; and the
journal's mapping record is what a mapping-level reconcile diffs
against the UP's dump, which v0 never had (audit "nothing
reconciles mappings").

### 7. Logging: IPFIX per block event, which plane exports

TR-459.2 says the CP-centric model gives the CP the complete record
(3.3.1.1) and that the CP triggers the log event after the Session
Establishment Response and at termination (4.1.1 step 5, 4.1.3 step
5; R-17), in the form of syslog or RADIUS accounting (5.1). rfc6888
REQ-14 and rfc6269 12 want block-granularity logging; rfc8158 gives
the IPFIX templates (CGN-77 to CGN-81) over rfc7011's transport rules
(CGN-82 to CGN-87). VPP's `lib/ipfix_logging.c` logs per session (4
and 5), knows no port block events, builds every message from
exporter 0, takes three spinlocks for rate limiting and an atomic
per message for the sequence number; usable as a reference for the
template encoding, not as a library. v0 logged a block event to the
bus at Debug level, its `logging:` block with IPFIX collectors and
syslog had no consumer (audit F5, osvbng #487), and the community
HTTP exporter POSTed one JSON object per allocate and release from a
bounded in-memory queue with at-most-once delivery (its doc:
"a BNG process crash or a sustained portal outage will lose
events"). The HTTP exporter is nicko170's contribution and is
not ported; what it did is recorded in "Oracles" for
the operators who ran it.

Choice: the CP exports IPFIX; the UP carries no exporter. The
`nat` component owns an exporting process per configured collector
(`nat/logging/collectors/collector[name]`: address, port 4739
default, transport UDP or TCP, source network instance, the
`template-refresh` interval for UDP, the observation domain id per
CP instance, CGN-81, CGN-84, CGN-85), sends the Port Block
Allocation and De-allocation records (natEvent 16 and 17, CGN-78)
with observationTimeMilliseconds (323) from the CP's clock at the
allocation (CGN-23's NTP is the node's; the CP's `system` clock
state shows synchronisation), sourceIPv4Address (8),
postNATSourceIPv4Address (225), portRangeStart (361), portRangeEnd
(362), natInstanceID (463, the pool's numeric `id` leaf) and an
enterprise element under PEN 66471 carrying the inside network
instance name (CGN-88; the IANA ingressVRFID is a node-local table
number and would break rule 5), and the Addresses Exhausted, Ports
Exhausted and per-user quota records from the UP's status events,
rate-limited at the CP (CGN-80). The template set is sent before
data and refreshed on the interval over UDP (CGN-83, CGN-84); the
sequence number counts data records per collector (CGN-82). Session
events (4 and 5) are not exported: rfc8158 4.6.1 says a session
event without destinations carries what a block carries and the
UP has no exporter. SCTP (CGN-85's MUST) is deferred with its
reason: no collector in our labs or at a customer has asked for it
and Go's SCTP is not in the standard library; CGN-85 closes as
deferred. The deterministic configuration record (CGN-72) is an
IPFIX options record and a log line at commit and daily. Beside
IPFIX, syslog is offered for the same events (TR-459.2 3.1.2's
other form) by the system module's syslog target; RADIUS accounting
carrying the block (3.1.2's Accounting Update) is deferred: no
standard attribute carries it and the vendor attributes were not
read for this note. Decided (ADR 0062 point 12): the exporter in the
CP rather than the UP; the argument that settled it is a CP away for minutes
losing nothing because the block changes only at admission and
termination, which the journal records with their times, so a
replay on reconnect carries the events with the original timestamps
(the collector sees the export time later than the record time,
which rfc7011 5.1 allows); the events are therefore at-least-once
from the journal, which the HTTP exporter never was.

### 8. ALGs and ICMP error translation

rfc4787 REQ-10 wants UDP ALGs off and rfc5382 REQ-6 TCP ALGs off
except FTP, whose default it leaves open (CGN-49). VPP 26.06 ships
no ALG for NAT44-ED (the grep above). v0 configured six ALG bits
that no packet path read (audit F2). TR-459.2 3.1 names FTP, ICMP
and SIP as the typical cases. ICMP error translation (CGN-58, CGN-60
to CGN-64) is what v0 got wrong twice (defects 6 and 7) and suite 54
proved.

Choice: no ALG at M2; the pool's `alg_bitmask` leaves the v0 draft
and the YANG carries no ALG leaf until one is built, so nothing
parses and changes nothing (audit G's rule). FTP active mode is the
first candidate when a customer names it, as its own capability bit.
ICMP errors are translated on the owner in both directions per
rfc5508 4: the inner header reverted with the mapping, the type and
code untouched, the outer destination set to the inner's translated
source, the inner transport checksum left alone and the outer ICMP
checksum recomputed, an error about an ICMP query never refreshing
its session (CGN-63), an error with no mapping dropped and counted;
ICMP echo identifiers are the ICMP "port" of the mapping (CGN-59)
with a 60-second floor; the error path's owner is found from the
inner header's outside port (option 5) so the v0 class of wrong
worker (AUDIT.md finding 2) cannot occur; the time-exceeded the
UP itself generates for a TTL=1 probe is classified from the
packet's own header, never from reassembly metadata (v0 C7). PMTUD:
the encap's MTU is on the session (ADR 0043's MSS clamp precedent),
so a DF packet over the access MTU draws Fragmentation Needed from
the encap path with the translated source already reverted, which
the ICMP suite proves against a real stack (Exit).

### 9. Hairpinning

CGN-48 and CGN-64 are MUSTs v0 never met (its DPO caught the packet
and dropped it with a counter it never incremented, audit B6). The
design of option 4 gives it: the in2out node tests the destination
against the pool's outside prefixes (a per-pool prefix set, read
mostly), and a hit becomes an out2in on the destination's owner
with the source already translated. Choice: built in the first
implementation issue; the suite sends from one subscriber to
another's translated address and asserts the receiver sees the
sender's outside address and port.

### 10. The inside and outside VRFs, and the bypass

ADR 0006 made the allocator identity (inside VRF, inside address)
and suite 53 proved two VRFs sharing an inside prefix and one
outside pool; v0 hardcoded VRF 0 on every programming path until
2026-08-28 (defect 10). rfc6598 4 requires translation across
identical shared ranges on two interfaces (CGN-74). The bypass
rfc6888 REQ-6 asks for is destination-based: "turn off translation
for specific destination addresses and/or ports" (CGN-33); v0's
bypass was source-based (a subscriber exempted from NAT, keyed by
its /32, implemented as a drop route that blackholed the subscriber,
defect 11), and its `cgnat.bypass: true` on a service group meant
"this subscriber is not translated", which is a different thing.

Choice: a pool names its inside network instances through its
inside prefixes (each prefix with a network instance name) and one
outside network instance (`nat/pools/pool/config/outside-network-
instance`), the mapping is keyed by (inside network instance, inside
address) on the CP and (fib index, address) on the UP after the
driver resolves the name, and the out2in DPO is installed on the
outside prefixes in the outside instance's FIB with the translated
packet continuing in the inside instance's FIB (v0's shape, ADR
0006's second decision, kept). The bypass is rfc6888's: a pool's
`no-translate-destinations` list of prefixes (and optional ports)
in the inside instance; an in2out packet to one of them continues
untranslated (the ISP's own servers reachable by routing). A
subscriber that is not translated is a service profile without a
`nat` container; nothing else exempts a subscriber. The v0
`NatBypass` entity stays as the destination prefix set per pool,
projected to the UP, and the name is kept.

### 11. The tree

ADR 0030 point 3 names a `nat` root after OpenConfig's model as it
arrives and point 4 forbids inline policy on a subscriber. The
openconfig-nat model is not on disk and is not fetched for this
note (the structure rule applies, the vocabulary is TR-459.2's).

Choice: a `osvbng-nat` module:

- `nat/pools/pool[name]`: `id` (the IPFIX natInstanceID), `mode`
  (PBA, DETERMINISTIC), `outside-network-instance`, `inside-prefixes/
  inside-prefix[prefix, network-instance]`, `outside-prefixes/
  outside-prefix[prefix]` with `excluded` addresses, `port-range`
  (start, end; default 1024 to 65535), `block-size`,
  `max-blocks-per-subscriber`, `max-sessions-per-subscriber`,
  `session-rate-limit`, `max-sessions` (option 3; entity-disruptive
  on change), `port-reuse-timeout`, `filtering` (ENDPOINT_
  INDEPENDENT, ADDRESS_DEPENDENT), `timeouts` (udp 300, tcp-
  established 7440, tcp-transitory 240, icmp 60: the rfc floors of
  CGN-44, CGN-56, CGN-59 are the schema's minimums and VPP's defaults
  the defaults), `deterministic` (the rfc7422 variables of option 2),
  `no-translate-destinations`, and a `state` container with the
  rfc7659 pool counters (option 13).
- `nat/static-mappings/static-mapping[network-instance, inside-
  address]`: `pool`, optional `circuit` (the access circuit whose
  port picks the owner's NUMA set), optional `outside-address` and
  `port-block` for an operator-pinned block; the standalone path
  (option 16). A static mapping and a session for the same inside
  address in one instance is refused at commit.
- `nat/logging` as option 7 states.
- The service profile gains a `nat` container: `pool` (leafref), and
  nothing else; the `osvbng-qos` augment of the service profile is
  the pattern (osvbng-qos.yang 478 to 490).
- RADIUS: Veesix-Nat-Pool (26/66471/4), a string naming a pool,
  overriding the profile's for that session, on the context's AAA
  layer; it joins the CoA-mutable set (ADR 0045 point 8) and a CoA
  naming it re-runs the services stage, which for NAT means a new
  block from the new pool, the old released and both logged
  (option 7), the entity re-asserted as one upsert per member. No
  other vendor's NAT attribute is read (rule 8a).
- The subscribers state tree gains a `nat` block under counters:
  the pool, the blocks (outside address, start, end) and the
  per-mapping counters from the forwarding member's last report,
  keyed by session, never by a handle (QOS-43's shape).
- `network-instances` is untouched: a pool references instances by
  name.

### 12. The entities on the SCi against the v0 draft

The v0 draft has `NatPool` (with `alg_bitmask`, `address_pooling`,
`outside_interface_ids`, `inside_vrf_id` and `outside_vrf_id`),
`NatMapping` (one block with `session_id` and `ac_id` back
references), `NatBypass` and, on the ServiceBundle, `nat_pool_id`
and a `NatBlock`. Rule 5's test on each: `outside_interface_ids`
names interfaces (dropped: the outside is the network instance and
the UP installs the DPO on the prefixes); the VRF ids are the
network instance names already (kept, renamed `_instance`);
`session_id` on the mapping is a CP identity and portable (kept as
observability only, as the draft says); `ac_id` likewise; nothing
carries a sw_if_index, which v0's binapi did on every mapping
(osvbng_cgnat.api 163). The question the standalone requirement
decides: does the block ride the session entity (the ServiceBundle's
`NatBlock`, one call with the session as QoS does, ADR 0060 point 2)
or is it its own entity (`NatMapping`) emitted beside the session?

Options:

- (a) The block inline on the ServiceBundle: one call per session,
  the QoS pattern, but the UP's plugin API would then receive the
  mapping from the session add of bng_ipoe or bng_pppoe, which makes
  cgnat a dependency of both session plugins and leaves the
  standalone path with a second, different route into the same
  table.
- (b) `NatMapping` as the only mapping entity, emitted by install as
  a supporting entity of the session (cp-admission-pipeline.md stage
  6: "the session entity and any supporting entities") and by the
  static mapping reconciler for the standalone path; the UP's driver
  converts both into the one cgnat binapi call keyed by (fib index,
  inside address); the session entity carries nothing about NAT and
  the session plugins know nothing of it. The cost is a second
  entity per NAT session on the SCi and a second binapi call on the
  UP, in the same Apply batch and generation as the session.

Choice: (b), deleting `nat_pool_id` and `NatBlock` from the
ServiceBundle and the `address_pooling`, `alg_bitmask` and
`outside_interface_ids` fields from `NatPool`; `NatMapping` gains
`network_instance`, `pool_id`, the block (one or more `NatBlock`
messages, CGN-10) and keeps `session_id` and `ac_id` as
observability; `NatBypass` becomes the pool's destination set. This
is a contract minor version with deletions of draft fields nothing
sets, checked by `make proto-breaking` and decided in the ADR.
Decided (ADR 0062 point 8), two calls over one for a session with
NAT against rule 12's "fewest calls": the second call
is on the same worker-barrier-free interrupt path as the first and
the independence it buys (CGN-95) is the M3 product.

### 13. The counters and the state tree

rfc7659 gives the vocabulary (CGN-89 to CGN-91): per instance, per
protocol, per pool and per subscriber, cumulative translations,
mapping creations, limit drops by kind, mapping failure drops,
fragment drops; pool usage thresholds in percent of available ports
with high and low notifications; a port map traceable from the
external tuple to the subscriber. TR-459 4.2.2 has the UP collect
per-subscriber statistics and 4.5.46 the CP poll them.

Choice: per-worker counters on the UP summed in the plugin's dump
(per pool: translations per protocol and direction, sessions
created and expired, port exhaustion drops, session limit drops,
fragment drops, hairpinned, handoffs and congestion drops; per
mapping: active sessions, ports in use, exhaustion drops), carried
in the session stats report for a NAT session and in a pool status
report; the CP's `nat/pools/pool/state` shows the pool's addresses,
blocks allocated and free, subscribers, and the usage percentage,
the subscribers tree the mapping's block and counters (option 11),
and the thresholds of CGN-90 are per pool with a rate control each,
raising a NETCONF notification and an IPFIX threshold record. A
`show nat translations` by outside address and port (CGN-91) is a
CP action that dumps the owner's session table on the forwarding
member by name; the reverse function of option 2 answers without
the UP for a deterministic pool.

### 14. The Clocks/Packet budgets and the perf scenarios

The bar: 346 cycles per packet at line rate with 74 of them for a
lean feature (research/vpp-dataplane-performance.md); ADR 0060's
measured rows on hw-x520 (design/qos.md 480 to 540): bng-ipoe-input
unpoliced 36.6 to 40.4 clocks, policed on the owner 54.0 to 60.9,
the owner under a saturated handoff 84.0 to 92.6, a sender 44.5 to
52.8, so the policer cost 16 to 21 clocks and the handoff per
handed-off packet stayed inside its 150-clock budget; DRAM is 190 ns
(418 cycles at 2.2 GHz), more than the whole baseline, L3 is 13 ns.
The NAT lookup at scale: a 16-byte key in a bihash_16_8 (4 pairs per
64-byte page) and a session of about 200 bytes (nat44-ed's packed
session, v0's at 192 bytes after bc1d290) are three or four cache
lines per packet (the bucket, the page, the session's first line,
the flow record); at 10 million sessions per worker that is some
2.5 GB per worker, so every lookup is a DRAM miss on every line it
touches and the budget is met only by overlapping misses across the
vector (the dual loop with prefetch of the bucket for packet n+2 and
the session for n+1, the bar's third technique), not by cycles
alone. The ICMP path adds the inner header parse and the owner
derivation from the inner port.

Budget rows, each measured release-build at full vectors on hw-x520
and hw-mlx5 with the cross-socket layout (CGN-98):

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| in2out on the owner, session hit, over the untranslated forward of the same run | at most 80 (the EIM and session lookups and the rewrite) |
| out2in on the owner, session hit, over the same | at most 80 |
| the first packet of a flow (session create on the owner, the port picked from the bitmap) | at most 400 |
| the handoff per handed-off packet, enqueue plus dequeue plus the owner's second pass, either direction | at most 150 (ADR 0060's row) |
| an ICMP echo through the NAT on the owner, over a UDP packet of the same size | at most 40 over the in2out row |
| an ICMP error about a translated flow, inner header reverted, over the in2out row | at most 120 |
| a session of a NAT-less subscriber on a build with cgnat loaded, over the build before it | at most 5 (the loaded compare of the owner table) |
| the lazy expiry per create, amortised | inside the create row |
| the lookup's cache footprint at 10 million sessions per worker | stated: lines touched per packet and the miss rate from perf stat, not a clock budget |

The scenarios `make vpp-perf` needs, written fresh to ADR 0060 point
10's method (pg-sourced, paced and saturated, mixed frame sizes,
Clocks/Packet compared within one profile): (1) in2out and out2in
at 1, 1000 and 10 million sessions per worker, 64-byte and IMIX,
against worker count; (2) the handoff fraction under RSS with the
NIC hashing the 5-tuple on both ports, with and without symmetric
hashing on the outside interface, where symmetric hashing gives a
flow's two directions the same RX queue but not the subscriber's
owner, so it buys nothing for in2out (the owner is per subscriber,
not per flow) and nothing for out2in (the owner is per block); the
measurement records the fraction, expected (N-1)/N in both
directions; (3) the cross-socket case on hw-mlx5 (return traffic on
the far NIC); (4) churn at 1000 mappings per second up and down
during (1), pricing the interrupt-delivered mapping add against v0's
barrier; (5) one subscriber at one packet per second on the
multi-worker box, the RTT distribution over a minute, the v0
incident's shape (CGN-94); (6) a subscriber at line rate beside a
thousand at low rate, the thousand's latency; (7) a pool deleted
and re-added under (1), the one-shot barrier priced.

### 15. The deadlock and the latency, answered by construction

The v0 record (defects 1 to 3 below): the dataplane wedged in a
spinlock livelock or crashed on a freed mapping's lock because the
main-thread expiry process mutated the shared session pool and the
bihashes while workers created sessions (5daa688, plugin repo #1);
the fix held the barrier around the reap and every mapping add and
delete, which put a full-table walk under the barrier every ten
seconds (audit C6: a forwarding outage of 50 to 150 ms every 10
seconds at the 512 k ceiling, by memory-access counting) and a
barrier on every mapping add and delete at subscriber churn (C5);
and the one per-worker attempt handed every packet to the session's
owner and measured a bimodal 1 ms and 35 ms RTT on a 12-vCPU KVM
guest at one packet per second because the owner's vCPU was
descheduled between packets (AUDIT.md finding 8). Brandon's recall
of 200 ms and more for ICMP through the NAT is not a number in the
record; the record's figures are the 35 ms outliers of the handoff
revert and the estimated 50 to 150 ms periodic stall of the
barrier'd walk, either of which produces that symptom under load.

The answer, each item a ledger row the design doc maps to a test:

- No lock any worker takes (CGN-92): the session pool, the LRU, the
  bitmap and the counters are the owner's; nothing else writes them;
  the only shared structures are read-mostly owner tables written
  under a one-shot barrier or by interrupt, and the per-worker
  bihashes written by their owner alone.
- No pool_get on a shared pool from a worker (CGN-92): every pool is
  per worker and fixed-size at enable.
- No barrier from the dataplane and none on a churning path
  (CGN-93): a mapping add or delete is enqueued to the owner's list
  with an interrupt on a per-worker input node and the owner installs
  it in its own tables (vpp/plugins/CLAUDE.md's periodic-process
  pattern); expiry is lazy on the owner; the barrier is taken only
  for a pool appearing or leaving, a configuration change.
- The handoff only off-owner and bounded (CGN-92, CGN-97): a packet
  on its owner takes no hop, one off it takes exactly one frame-queue
  enqueue, congestion is a counted drop, and nothing waits for
  another worker. On bare metal with dedicated cores a polling worker
  is never descheduled, which is the deployment the UP assumes (ADR
  0048's placement); the scenario of option 14 (5) measures the
  one-packet-per-second RTT on the hardware hosts and a bimodal
  result fails the merge (CGN-94).
- The ICMP path on the owner with no main-thread detour (CGN-94): an
  echo is a mapping like any other, its error translation runs in the
  same node on the same worker, and no process node is in the path.

### 16. Standalone CGNAT and the plugin as a peer

ADR 0005 named the plugin `cgnat`, bare, because it is a product
deployable without BNG machinery; ADR 0018 returned the standalone
thesis to M3; v0's standalone was a parsed boolean and an open issue
(#242). The question is what the UP needs to translate with no
session plugin loaded and how one entity set serves both.

Choice: the plugin owns its position on the graph and its own
tables. Inside: `cgnat-in2out` is a feature on `ip4-unicast` of any
interface in a pool's inside network instance, enabled by the pool's
inside prefixes being bound to the instance (the driver enables it
on the instance's interfaces, which for a BNG are the access
circuits' interfaces whose arc already carries bng-ipoe-input and
bng-pppoe-input ahead of it, and for a standalone UP are the static
attachment circuits' interfaces); the node keys on (rx fib index,
source address) in the owner table and the mapping table and knows
no session. Outside: the `cgnat-outside` DPO on the pool's outside
prefixes in the outside instance's FIB (ADR 0006's shape). The
owner rule is bng_qos's (ADR 0060 point 3), resolved at init through
`vlib_get_plugin_symbol` as the plugin guide prescribes for a
library; without bng_qos the plugin reports `nat_modes` empty and
refuses enable, honestly. A standalone UP therefore loads bng_punt,
bng_srg, bng_qos and cgnat and no session plugin; its `NatMapping`
entities come from `nat/static-mappings` through the nat component's
reconciler, identical on the wire to the pipeline's; its attachment
circuits are the access module's static circuits (ADR 0028) in the
inside instance; its resilience is the Srg's prefixes exactly as the
BNG's. The CP side is one component (`internal/cp/nat`: the module,
the verifier, the allocator, the pool and static-mapping
reconcilers, the exporter) used by the pipeline's services and
install stages and by the static path; no pipeline code is needed
for a standalone deployment and no nat code is needed by the
pipeline beyond the services stage's call to the allocator. The
exit suite 42 runs the standalone topology (option 18) with the
session plugins absent from the UP's startup configuration.

### 17. The consequences of multi-hundred-gigabit scale

Stated as rows so the design doc maps each to a measurement:

| Consequence | Where it comes from | What the design does |
| --- | --- | --- |
| No writable cache line shared between workers | technique 1 (57x measured) | per-worker sessions, LRU, bitmaps, counters; owner tables read-mostly (CGN-96) |
| The reverse path finds its owner with no shared lookup | nat44-ed's port arithmetic | the block-to-owner table indexed by the destination port's block (option 5) |
| Owners NUMA-local to the access port | ADR 0060 point 3 | bng_qos's rule with the inside circuit's port; the core NIC on the other socket crosses once (cgnat-worker-model's bound) |
| The lookup is DRAM-bound at scale | 10 M sessions per worker is 2.5 GB | the dual loop prefetching the bucket and the session ahead; the miss count per packet measured (CGN-98) |
| Per-worker counters | technique 1 | per-thread per mapping and pool, summed in the dump |
| Lazy per-thread expiry, no walker | nat44-ed inlines 326 to 357; v0 C6 | one LRU look per create; a per-worker interrupt sweep on mapping withdrawal |
| The handoff fraction is (N-1)/N under RSS | doctrine 4 | measured both directions; symmetric hashing on the outside interface buys nothing for a per-subscriber owner |
| nat44-ed's shared bihash bucket locks | nat44_ed.h 510, bihash_template.h | per-worker bihashes written by the owner alone |
| nat44-ed's barrier per API handler | api_shared.c 545 to 565 via cgnat-worker-model fact 8 | mapping add and delete by per-worker interrupt; the barrier for a pool change only |
| The port allocator needs no lock | the block is the owner's | a bitmap and a rest ring per mapping on the owner |
| Session memory is bounded and fixed | plugin guide: fixed pools | per-worker pools sized from the pool's configured maximum at enable; exhaustion is a counted refusal, never a realloc |

### 18. Provenance of v0's CGNAT code

`git log --follow` on every v0 file read: the plugin's twelve files
in osvbng-vpp-plugin-cgnat (48 commits by BSpendlove, one by
Brandon), the three osvbng-vpp commits on it, `internal/cgnat/*.go`,
`pkg/config/cgnat/*.go` and `pkg/southbound/vpp/cgnat.go` in osvbng,
and the three design notes and two ADRs in osvbng-context are
Brandon's alone. The one external contribution is nicko170's
`plugins/community/cgnat-http-exporter` (osvbng #284, 2026-04-22,
with its documentation page), which is not ported; its code was not
opened for this note and its behaviour is recorded from its page
only. The co-author trailer on 5daa688 is a model, not an author.

Choice: none of v0's plugin is ported (the parity plan already says
rewrite); what the rewrite takes from v0 is behaviour and the
suites' intent: the DPO steering of out2in, the (VRF, address)
identity, block-granularity logging, the ICMP error cases of suite
54, the VRF case of suite 53, the restart case of suite 34, and the
one-writer-per-key lifecycle of ADR 0013, which the pipeline's key
lock already gives.

### 19. Idempotency and the fewest calls

v0's pool add refused a duplicate (osvbng #340 made it idempotent in
May), its mapping add had a "three-state duplicate contract"
(b607bac), and its reconcile did delete-then-re-add on drift (the
reach of osvbng-vpp #21). Choice (CGN-99): the cgnat binapi is three
upserts and three deletes (pool, mapping, destination set), each
idempotent, a mapping add that names an existing (fib, address)
being its new block in that one handler on the owner (the old
block's sessions ended on the owner, the new installed, no gap where
the mapping is absent), and the driver sends nothing for an
unchanged re-assert; a pool's shape change that cannot be applied in
place (its network instance) is entity-disruptive for its mappings
and classified so in the datastore.

## v0 behavior and audited defects

What v0 did (osvbng bbcf9e00, the plugin at osvbng-vpp ff25936 with
its history in osvbng-vpp-plugin-cgnat fb7323c):

- Config: `cgnat.pools` keyed by name with inside prefixes per VRF,
  outside prefixes, PBA or deterministic mode, block size 512,
  four blocks per subscriber, 2000 sessions, reuse 120 s, pooling,
  filtering, exclusions, ALG bits, timeouts; a service group's
  `cgnat.policy` naming the pool or `cgnat.bypass`; otherwise the
  pool whose inside prefix matched the session's address.
- Session path: the component subscribed to lifecycle events,
  classified the session, allocated a block from a per-address bitmap
  (paired pooling by the first block's address), programmed
  `add_del_subscriber_mapping` with the session's sw_if_index,
  enabled the feature on the session interface, persisted the mapping
  in OpDB, synced it to the HA peer by event, and published a block
  event the HTTP exporter consumed.
- The plugin: a mapping pool and a shared session pool, two bihashes
  for the two directions, in2out as a feature on the session
  interface, out2in behind a DPO on the outside prefixes, a slow
  path creating sessions under a per-mapping spinlock and a pool
  lock, a 10-second expiry process under the worker barrier, no ALG,
  no hairpin, no EIF, ICMP error translation in both directions
  after fixes, fragments by an aux table.
- Suites 08, 10 (PBA with bngblaster NAT streams, UDP and raw TCP
  both ways, a flap under traffic, the session dump and filter, the
  arc order against the MSS clamp and a clamped SYN captured on the
  core), 09 and 11 (deterministic, skipped), 12 and 13 (HA: sessions
  released, a switchover, sessions re-established on the new active),
  34 (a daemon restart with identical config leaves one mapping per
  subscriber and no replace, orphan or degraded restore; a soft
  drift keeps mappings), 53 (two VRFs sharing an inside prefix and a
  pool: mappings keyed by VRF, disjoint blocks, release under the
  same key), 54 (a Linux subscriber: traceroute's first hop, a
  TTL-limited ping, a subscriber-originated Port Unreachable quoting
  the outside identity, captured on the core).

The defects, each proven in the record, none of which the rewrite
may reproduce:

1. The deadlock. The expiry process on the main thread walked the
   shared session pool and bihashes with `pool_put` while workers
   created sessions with `pool_get` and bihash adds; VPP pools and
   `clib_bihash_foreach` are not safe under concurrent writes, so
   the dataplane "wedged on a spinlock livelock or crashed in
   cgnat_session_delete on a freed mapping's NULL lock" (commit
   5daa688, 2026-06-14, plugin repo issue #1; vpp-dataplane-
   performance.md names it "the exact class of the v0 cgnat bug"
   and doctrine point 5 "the v0 cgnat wedge"). The fix held the
   worker barrier around the reap and every mapping add and delete,
   and edc1d94 added a lock on the shared create; the per-worker
   pools and handoff that would have removed the shared state were
   "tracked separately" and never built (osvbng-vpp #29). Root cause
   as the record states it: a shared session pool mutated from a
   worker and from a main-thread walker. osvbng: option 15, CGN-92,
   CGN-93.
2. The latency of the handoff attempt. The one per-worker build
   (d0d9548, 6f089f3, 364fd63, 7a4f257 on 2026-05-31) handed every
   packet to the session's owner; on the 12-worker QEMU production
   deployment a single subscriber pinging at one packet per second
   saw a bimodal RTT of about 1 ms and 35 ms because KVM had
   descheduled the owner's vCPU between packets; one worker removed
   the pattern; the four commits were reverted the same day
   (AUDIT.md finding 8, "BUG-HIGH (caused 30ms RTT outliers in
   production)"; the worker-model note's "what the revert actually
   measured": it priced an all-packets handoff on a hypervisor, not
   the off-owner handoff the rules prescribe). osvbng: handoff only
   off-owner, measured on bare metal at one packet per second with a
   bimodal result a merge failure (option 15, CGN-94), and the
   deployment assumption of dedicated cores stated.
3. The periodic stall. After defect 1's fix the 10-second expiry
   walk ran under the barrier over the whole session table (audit
   C6: two cache-miss streams, "plausibly 50 to 150 ms of all-worker
   stall at the 512 k ceiling", "a forwarding outage every 10
   seconds at high occupancy", unmeasured; verification 1222 to
   1240), and every mapping add and delete took the barrier, the
   delete across up to 2000 session deletes and the bulk handler
   10 k barriers on a 10 k-subscriber restore (C5). osvbng: lazy expiry
   on the owner, mappings by interrupt, no barrier on a churning path
   (CGN-93).
4. Unlocked per-packet writes to shared sessions: `last_active`,
   the counters, `tcp_flags` and `tcp_state` written by whichever
   worker had the packet; the CLOSING transition zeroing both
   direction bytes could be resurrected by a late `|=` and promote a
   closed flow back to the 7440-second bucket, holding its port for
   two hours (C4, verification 1095 to 1140); the cache-line
   ping-pong per packet with no race needed. osvbng: CGN-96.
5. The port allocator tracked no in-use ports: the only skip was the
   120-second rest of a freed port, so a live port was handed out
   again at the 513th concurrent flow and PORT_EXHAUSTED was
   unreachable (A3, osvbng-vpp #27); with the defaults the budget
   was about one new flow per second per subscriber, and
   `max-blocks-per-subscriber` 4 could never allocate a second block
   (the audit's "port budget"). osvbng: option 3's bitmap and the CP's
   second block.
6. ICMP errors: the in2out inner rewrite wrote the outside port into
   the inner `src_port` instead of `dst_port`, the inner UDP checksum
   was not updated, the branch order differed between directions
   (B7, osvbng-vpp #24, landed 1dad9d1); the out2in slow path
   classified errors from stale reassembly metadata after
   `ip4-lookup` clobbered it, so a subscriber's traceroute had no
   first hop (C7, osvbng-vpp #23, landed); earlier, the handoff
   build routed ICMP errors by content hash to the wrong worker
   (AUDIT.md finding 2) and non-echo ICMP types allocated degenerate
   sessions (finding 4). osvbng: option 8, the owner from the inner
   header's port.
7. Translated packets left the arc for `ip4-lookup` directly, so the
   MSS clamp's order against cgnat-in2out was a solver tie and
   `ip4-not-enabled` was skipped, which is what left restored PPPoE
   sessions forwarding off an interface with no IPv4 after a
   switchover (B5, osvbng-vpp #25, osvbng #510). osvbng: the session
   plugins' nodes run before the NAT feature by constraint and every
   path leaves through `vnet_feature_next`.
8. Hairpinning dropped with a counter never incremented (B6) and EIF
   origination was deferred, so the NAT was symmetric in practice and
   the stored filtering enum was never read (F1). osvbng: options 4 and 9.
9. Fragments: the aux table keyed per remote delivered fragments to
   the wrong subscriber behind a shared outside address (A1,
   osvbng-vpp #26), the fragment pool had no capacity check and
   aborted VPP (osvbng-vpp #22), unknown-protocol sessions collided
   on one key (A2). osvbng: fragments through VPP's shallow virtual
   reassembly with the session key from the first fragment per
   rfc4787 REQ-14 (CGN-53), a bounded per-worker fragment table, and
   portless protocols refused with a counter until a decision names
   a dedicated address per subscriber for them (the audit's open
   decision, carried into the ADR as a question).
10. The inside VRF was hardcoded to 0 on every programming path until
    2026-08-28 (B2, osvbng #481, landed 86ef3443 with the plugin's
    fallbacks removed in 9d0e6d0), so translation worked only in the
    default VRF; suite 53 proved the fix. osvbng: CGN-74, option 10's
    identity from the first commit.
11. Bypass installed a `PRIORITY_HI` drop route that won the FIB
    against the subscriber's /32 and never enabled the feature it
    marked, with VRF 0 hardcoded, so a bypass subscriber was
    blackholed (B8, osvbng #483, osvbng-vpp #28); and it was
    source-based, which is not rfc6888 REQ-6. osvbng: option 10.
12. Deterministic mode was accepted by config and programmed no
    mapping; the datapath had no derivation on a miss; suites 09 and
    11 were in `skip-suites.txt` with no reason recorded (B3, osvbng
    #482; ADR 0006's conformance note "does not pass traffic").
    osvbng: option 2, suite 38.
13. Lifecycle races: the PPPoE teardown published a Released event
    without the address, so no PPPoE mapping was ever released (B1,
    osvbng #479, landed 86ef3443); a reused block committed without
    programming the dataplane; activate and release for one key ran
    on separate goroutines until ADR 0013 (D1, D2, osvbng #484,
    landed bbcf9e00); nothing reconciled mappings against VPP so a
    leaked mapping lived until restart (osvbng #480); the HA sync
    dropped silently and the receiver stored protobuf the component
    decoded as JSON, so synced mappings were never restored (D4,
    osvbng #485, #489). osvbng: the pipeline's key lock, the entity
    model, the resync of CGN-102, no HA sync path at all (option 6).
14. Config validation: a ratio dividing to a block size of zero
    crash-looped the daemon at boot, a reversed port range allocated
    256 MiB of bitmap, no pool overlap check, enum typos silently
    selected PBA (D5, osvbng #478, landed 9bd7938b). osvbng: the
    verifier refuses each at commit with its own unit test.
15. Logging: the block event was Debug-level and the `logging:` block
    with IPFIX collectors had no consumer, so a disclosure request
    could not be answered from the BNG (F5, osvbng #487); the
    community HTTP exporter was at-most-once from a memory queue. osvbng:
    option 7.
16. Dead knobs: `port_reuse_timeout` (hardcoded 120), `alg_bitmask`,
    `filtering`, `max_blocks_per_sub`, `exhaustion-behavior`,
    `ports-per-subscriber`, `LoggingConfig`, `standalone` all parsed
    and changed nothing (G, osvbng #486), and the TCP established
    default was 7200 where rfc5382 requires 7440 (F6). osvbng: option 11's
    leaves exist only when read; the schema's minimum is the RFC's.
17. The four node functions asserted `thread_index == 0` for a
    single-worker invariant that was reverted, and the cascade delete
    ran under no barrier (C1, C2, osvbng-vpp #21). osvbng: no assert, a
    stated affinity block, the barrier for a pool change only.
18. The HA suites were not hitless: sessions were released before the
    switchover and re-established after, so what a backup held was
    never tested; osvbng #399 found a switchover after which restored
    sessions with mappings did not forward. osvbng: option 6's switchover
    with streams running.
19. v0's binapi carried `sw_if_index` on every mapping and pool
    interface message and its OpDB record kept it, which is rule 5's
    leak (the interface was reused by the next session, B9). osvbng:
    CGN-100.

## Oracles and real equipment

- bngblaster 0.9.30: a stream with `"nat": true` must be bidirectional
  or upstream; its downstream flow waits for the first upstream
  packet to arrive at the network interface and takes that packet's
  received source address and port as its destination
  (`bbl_stream_rx_nat`), so a NAT stream verified in both directions
  proves the translation end to end and `stream-info` shows the
  resolved source address and port, which is the outside address and
  the port inside the block; `raw-tcp` sends TCP-headed datagrams
  with SYN set through the same path. The v0 suites used both at one
  packet per second per session, `expected_flows` doubled for the
  two directions. A switchover case reads the resolved source before
  and after and asserts it unchanged with the flow's loss bounded.
  bngblaster's ICMP clients (`tests/bngblaster.robot` 99 to 134) give
  an echo through the NAT; its TCP stack (the http clients used by
  v0 suite 10 for the clamped SYN) gives a real handshake.
- The core side: in the osvbng topology the FRR core container has a
  link to bngblaster's network interface, so a capture in the core
  container (`Docker Exec` with tcpdump, as v0's `capture.py` in the
  core router) sees the translated packets' outside address and
  port and an ICMP error's quoted header; `Start Bridge Capture`
  covers the access bridge. The CP's session dump by name (option
  13) is the second observation, never the only one.
- A Linux subscriber (`tests/06-dhcpv4-client`'s shape) is needed for
  rfc5508's cases exactly as v0 suite 54 argued: traceroute and a
  Port Unreachable come from the subscriber's own stack; PMTUD from
  a reduced MTU on the access link.
- The IPFIX collector: a container running an open collector that
  writes decoded records (the lab's choice is the implementation
  issue's; it must decode templates, show the sequence numbers and
  the natEvent values), fed over UDP and over TCP in separate cases.
- Throughput, the handoff fraction, the DRAM-bound lookup at 10
  million sessions and the one-packet-per-second RTT are not
  measurable on the af-packet rig; they run on the hardware hosts
  (ADR 0053) as option 14's scenarios.
- Real CGN equipment and real collectors: none read for this note;
  the vendor article in the corpus names IPFIX, NetFlow, syslog and
  RADIUS as the collectors operators run.

## No-lock-in and resilience answers

Rule 9:

- A second access protocol: the pool is resolved by the pipeline
  core's services stage from the service profile and the AAA layer,
  the block allocated by the nat component from the session's inside
  address and network instance, and the NatMapping emitted by
  install beside whatever session entity the frontend produced; IPoE
  and PPPoE take one path and L2TP's LNS session would take the same.
  No frontend file is touched and no session plugin on the UP knows
  the mapping (option 12, option 16).
- A second transport: the mapping is keyed by inside address and
  network instance and the in2out feature sits on the inside
  interface's arc whatever encapsulation the circuit arrived in; the
  owner is chosen from the circuit's parent port, which a VXLAN
  terminator or pseudowire headend is a kind of (ADR 0028); the
  outside side is a FIB DPO in a network instance, which an MPLS or
  SR core already feeds (ADR 0057).
- A non-VPP UP: the contract carries the pool's behaviours in the
  RFCs' vocabulary (EIM, EIF or ADF, paired pooling, the timeouts,
  the block) and the mapping as addresses and port ranges; the
  owner, the tables and the DPO are this driver's; the capability
  gates the mode and the behaviours.
- Hardcoded policy: none. The pool, the block size, the limits, the
  filtering, the timeouts, the collectors are the operator's; the
  pool a subscriber gets is the profile's or RADIUS's; the algorithm
  of a deterministic pool is named; the defaults are the RFCs'
  numbers with the section cited in the schema; the worker owner is
  the plugin's and never a policy.
- The standalone product: the same `nat` module, component,
  entities, plugin and suites with static mappings in place of a
  session and static circuits in place of a subscriber; the UP runs
  cgnat with no session plugin loaded (option 16, CGN-95).

Rule 10 (the resilience contract): the NatPool and NatBypass
entities reach every UP the pool's instances are on; the NatMapping
of a session reaches every member placement names, the backup
installing it exactly as the active with its owner tables (CGN-101,
TR-459.2 4.4); the translation sessions are per member and
re-created by traffic, EIM and EIF making the re-creation
transparent to an established flow; a switchover changes who
forwards and which member's prefixes are advertised (the Srg's
per-state policy) and nothing of what either holds; a CoA naming a
pool changes what both hold through the services re-run; CP failover
restores the blocks from the journal and the pools from the
committed tree, and the UP keeps translating without the CP. A
deterministic pool's failover needs no logging and a PBA block's
log record was written at allocation on the CP, so a switchover
emits no event. The exit suites switch a two-UP group both ways
with NAT streams running and the resolved outside address and port
unchanged.

## Exit

- Unit: `internal/cp/nat` (the module and verifier, the PBA
  allocator with paired pooling, the deterministic functions and
  their inverse on every algorithm offered, the reconcilers for pools
  and static mappings, the IPFIX encoder with golden messages for
  each template and the sequence rule, the rate limits),
  `internal/cp/pipeline` (the services stage resolving the pool, the
  mapping emitted by install, released by terminate, re-run by a
  CoA), `internal/cp/aaa/radius` (Veesix-Nat-Pool in an Accept and a
  CoA), `internal/dataplane/vpp` (the conversions, the upserts, the
  capability refusals, the owner resolution of a circuit's port).
- Plugin: cgnat's unit rig for the bitmap allocator, the rest ring,
  the TCP state machine's transitions and timeouts, the ICMP inner
  rewrite and checksums, the owner tables; `make vpp-perf` with
  option 14's seven scenarios on the hardware hosts before the
  implementation issues close, each budget row recorded in the
  design doc.
- Labs, continuing the numbering after 35:
  - tests/36-cgnat-ipoe (v0 08, 12 and 34's intent): the tree
    commits over gNMI, sixteen IPoE subscribers under a PBA pool on
    a two-UP group, NAT streams UDP and raw TCP verified both ways
    with the resolved source inside the block, the mapping in the
    subscribers tree by session with its counters, both members
    holding the same mapping, a flap under traffic leaving exactly
    one mapping, exhaustion of a small block counted with the ICMP
    code 1 reply and no eviction, a second block from the same
    address when the pool allows it, a pool CoA moving a session's
    block with both logged, a switchover to up2 and back with the
    streams running and the resolved source unchanged, a CP restart
    and a dataplane restart leaving one mapping per subscriber and no
    orphan, the port-reuse rest after the dataplane restart.
  - tests/37-cgnat-pppoe (v0 10 and 13's intent): the same on PPPoE
    with the virtual MAC, the arc order against the MSS clamp read
    back and a translated SYN carrying the clamped MSS on the core
    side, the switchover both ways.
  - tests/38-cgnat-deterministic (v0 09 and 11's intent, never run
    there): a deterministic pool for IPoE and PPPoE, the block
    computed and the reverse action naming the subscriber from an
    outside address and port, traffic both ways, the overflow block
    from the dynamic range logged, the configuration record at commit,
    a switchover.
  - tests/39-cgnat-vrf-bypass (v0 53's intent): two network instances
    sharing an inside prefix and one pool, mappings keyed by instance
    with disjoint blocks, traffic both ways in both, release under
    the right key, a no-translate destination reached untranslated,
    a subscriber without a nat container forwarding with its own
    address.
  - tests/40-cgnat-icmp (v0 54's intent, plus hairpinning): a Linux
    subscriber's traceroute with the UP as first hop, a TTL-limited
    ping, a subscriber-originated Port Unreachable quoting the
    outside identity on the core side, Fragmentation Needed through
    the NAT with a reduced access MTU, an echo through the NAT with
    the identifier mapped, a hairpinned UDP flow between two
    subscribers carrying the sender's outside address and port, an
    inbound packet to an open mapping admitted under EIF and refused
    under ADF.
  - tests/41-cgnat-ipfix: a collector container over UDP and over
    TCP, the templates ahead of the data and refreshed, the block
    allocation and de-allocation records with the right elements and
    timestamps, the sequence numbers continuous, the exhaustion and
    quota records rate-limited, the deterministic configuration
    record, the events replayed from the journal after the collector
    was unreachable.
  - tests/42-cgnat-standalone: a UP started without bng_ipoe and
    bng_pppoe, static circuits in an inside instance, static mappings
    from the tree, a Linux host behind a circuit translated both ways,
    the same resilience group switchover, the same IPFIX records.
  - tests/03, 10, 18, 32 and 33 green on the same images.
- The implementation issues, four in order (decided, ADR 0062 point
  16; the first draft had three with the first carrying both
  protocols, ICMP and hairpinning), each one plugin increment with
  its measurement and suites inside:
  1. The plugin core with PBA for IPoE: the `osvbng-nat` module's
     pools and the profile's container, the nat component with the
     PBA allocator and the keyed port choice, the services and
     install stages, Veesix-Nat-Pool in Accept and CoA, the contract
     change of option 12, the cgnat plugin with the owner tables, the
     per-worker tables, EIM and EIF, the handoff, the lazy expiry,
     the TCP state machine, `max-sessions` and the resize class, the
     counters and the state tree, the driver's upserts, suite 36,
     scenarios (1), (2), (4), (5) and (7). Closes CGN-1 to CGN-3,
     CGN-7 to CGN-12, CGN-14 to CGN-19, CGN-21, CGN-23 to CGN-25,
     CGN-27 to CGN-32, CGN-34, CGN-35, CGN-37, CGN-38, CGN-40 to
     CGN-45, CGN-47, CGN-50, CGN-54 to CGN-57, CGN-67, CGN-89 to
     CGN-93, CGN-96 to CGN-102; defers CGN-4, CGN-5 and CGN-26 (port
     forwarding), CGN-6, CGN-13, CGN-20 and CGN-22 (UP-centric),
     CGN-36 (PCP), CGN-46 (no dynamic external interface), CGN-49 (no
     ALG), with their reasons in the design doc.
  2. PPPoE with the one-seed owner (the bng_qos minor and both
     session plugins' seed), ICMP queries and errors, hairpinning,
     fragments, the portless refusal, suites 37 and 40, the ICMP
     budget rows and scenarios (3) and (6). Closes CGN-48, CGN-51 to
     CGN-53, CGN-58 to CGN-66, CGN-68, CGN-94.
  3. Deterministic mode, the VRFs and the bypass: the deterministic
     variables and the allocator mode, the reverse action, the
     configuration record, the multi-instance identity, the
     destination set, suites 38 and 39. Closes CGN-33, CGN-69 to
     CGN-75 (CGN-75's filter is the routing policy's, recorded).
  4. IPFIX logging and the standalone path: the collectors, the
     exporter, the templates and the journal replay, the static
     mappings and circuits, the standalone UP image, suites 41 and
     42. Closes CGN-39, CGN-76 to CGN-84, CGN-86 to CGN-88, CGN-95;
     CGN-85 deferred (SCTP).
  Each row closes with the test the design doc names, not with the
  ADR.
