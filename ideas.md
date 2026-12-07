# Ideas

Quick capture, no commitment. Promote to research/ when explored, to an ADR
when decided.

- Publish the protobuf UP contract as the implement-your-own-UP spec; a
  TR-459 PFCP adapter for driving other vendors' UPs.
- Upstream selected genericized plugins to fd.io for credibility once stable.
- Per-SRG knob for pre-programmed vs on-failover standby state (memory vs
  failover-time tradeoff).
- Conformance suite that runs any third-party UP against the contract
  (v0-style robot topologies as the harness).
- "Per-subscriber service insertion from RADIUS/API, no SDN controller in
  the dataplane" as a headline story once SteeringPolicy lands
  (up-contract.md open items): move a sub behind a scrubbing/firewall
  chain via CoA.
