# Porting discipline: v0 is the oracle, not the template

Fixed with Brandon 2026-08-08. v0 contains a lot of sub-optimal code, and
the single biggest rewrite risk is a session "helpfully" carrying v0
structure into osvbng because it is there and it works. The stance:

**v0 answers "what must the behavior be" (robot suites, bngblaster, field
experience). The TR-459 specs in `specs/` and the osvbng contract answer "how
is it built". Code is ported only when it survives review against both.**

## Port review checklist

Before importing any v0 code, all four:

1. Provenance: `git log --follow`, so authorship is recorded; a file
   with an external contributor's work keeps its GPL-3.0-or-later
   header and that contributor's credit (ADR 0085 point 2).
2. Architecture: does it fit contract-first CUPS, or does it smuggle in
   monolith assumptions (in-process southbound calls, shared state,
   handler-reaches-past-abstraction)?
3. Structure: is it code we would write today? Sub-optimal v0 code gets
   redesigned, not transplanted.
4. Spec: does it implement the TR-459 behavior, or just what v0 happened
   to do? Cite the spec section in the design doc or comments.
5. Performance and concurrency (VPP plugins): passes the review bar in
   `vpp-dataplane-performance.md`: single-writer ownership per state,
   no locks on the packet path, documented flow-to-worker affinity
   assumption, per-worker counters, branch hints, prefetch discipline,
   O(shapes) classification, and measured Clocks/Packet (release
   build) in the PR.

## Known do-not-port list (from v0 experience)

- **The combined LAC/L2TP/LNS plugin.** v0 fused LAC forwarding, L2TPv2
  encap/decap and LNS termination into one plugin. The osvbng import under
  ADR 0005's `bng_l2tp` must be a restructure, not a copy; whether it
  stays one well-factored plugin with capability flags or splits
  (LAC vs LNS) is an open question in `../questions.md`.
- **The main Go entrypoint and component wiring.** v0's monolithic
  cmd/component bootstrapping is exactly the deployment model osvbng removes.
  CP components are controllers over the contract; wiring is designed
  fresh.
- **The component code layout.** pkg/handlers-style layering grew
  organically around the monolith. osvbng layering derives from the contract
  and the controller model, not from v0's directory shapes.
- **Monitoring surface.** v0 is Prometheus-only with no gNMI or NETCONF.
  osvbng's management interface (TR-459 Mi) is standards-based from the
  design stage: gNMI telemetry and NETCONF/YANG config alongside
  Prometheus, not bolted on later.
- **Session establishment coverage.** v0 implements the flows it needed,
  not the TR-459 packet-triggered establishment methods. osvbng session
  design starts from the TR-459 call flows and control-packet-triggered
  models (see `specs/tr-459.md` sections on CPRi and session steering)
  and treats v0 behavior as one supported subset.
- **fib-control** (already excluded by ADR 0005): dead code.

The list grows: when v0 code fails the checklist during porting, add it
here with one line on why, so the next session does not re-attempt it.

## Spec copies

`specs/tr-459.md` (Issue 2, April 2023, base MS-DBNG CUPS architecture,
SCi/CPRi/Mi, PFCP extensions) and `specs/tr-459.2.md` (Issue 2, January
2025, integrated CGNAT: CP-centric and UP-centric NAT models, dynamic
block allocation, logging, call flows) are full markdown conversions of
the Broadband Forum PDFs for greppable citation. Cite section numbers in
ADRs, design docs and code comments. TR-459.2's CP-centric vs UP-centric
NAT split is directly load-bearing for the standalone CGNAT product
design.
