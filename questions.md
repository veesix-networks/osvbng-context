# Open questions

Questions that block or shape ADRs. Move the answer into an ADR and delete
the entry once decided.

- **Plugin suite naming**: the neutral prefix and suite name, avoiding
  upstream VPP collisions (pppoe, nat44-ed, det44 taken).
- **L2TP plugin factoring**: v0 fused LAC/L2TP/LNS into one plugin (a
  known do-not-port). Does osvbng keep one well-factored `bng_l2tp` with
  LAC/LNS capability flags, or split into two plugins? May amend the
  ADR 0005 map. Answered by Brandon on 2026-12-01 (research/l2tp.md,
  D5): one `bng_l2tp` with a mode per session and two capability
  flags, the map unchanged. The entry goes when the bng_l2tp
  dataplane ADR lands.
- **CGNAT model per TR-459.2**: CP-centric vs UP-centric NAT (or both,
  capability-advertised)? Shapes the cgnat plugin API and the contract's
  NAT desired-state.
- **Session store**: what backs the CP session state (grow v0's OpDB model,
  etcd-style KV, or a proper distributed store), and how it shards.
- **CPRi wire format**: gRPC stream vs TR-459-style VXLAN tunnel for punt,
  and whether wire-level TR-459 CPRi compat matters for interop.
- **v0's future**: how long does v0 stay maintained beside osvbng, and what
  does its `v0` branch receive after publication (ADR 0085 point 4)?
