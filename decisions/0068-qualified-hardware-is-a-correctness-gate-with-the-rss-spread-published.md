# ADR 0068 - Qualified hardware is a correctness gate, with the RSS spread published

- Status: Accepted
- Date: 2026-11-27
- Deciders: Brandon

## Context

M2 ships a qualified-hardware list and nothing said what "qualified"
means. research/vpp-dataplane-performance.md asked for a per-NIC
matrix of RSS facts and called it the qualified list; ADR 0052 kept
those facts out of the model (DPP-28) and qualified one driver,
net_ixgbe_vf, by a hardware suite (tests/23-hw-x520).

vbng #506 measured the hosts we have
(research/nic-qualification-matrix.md). As VPP configures it, the
X520 (82599) hashes a frame with no tag or one 0x8100 tag across its
queues, and delivers every QinQ frame and every PPPoE session frame
unhashed on queue 0, on the PF and on a VF. The 82599's extended VLAN
mode makes the PF hash QinQ for one outer TPID a port; nothing makes
it hash PPPoE. A VF has four queues. The ConnectX-5's device facts
were read and no traffic could be sent to it.

No plugin depends on what a NIC hashes: every plugin's affinity block
either acts on whichever worker a frame arrives on or hands off to an
owner worker. An unhashed shape costs worker spread, never behaviour.
A gate that required QinQ and PPPoE hashing would leave the list
empty.

## Decision

Decided by Brandon on 2026-11-27 through the question tool, four
questions, every recommendation taken.

1. **A NIC and driver is qualified when a hardware suite on a host of
   ours proves it, nightly.** The suite proves every circuit shape,
   the virtual MAC filter, the link events and a switchover on that
   NIC and driver. Qualification is per driver, as ADR 0052's
   amendment of 2026-11-10 point 2 already has it: a PF and its VF
   are two rows.
2. **These rows block a NIC:** a circuit shape VPP cannot receive on
   it, no room for a group's virtual MAC, a link event not reported
   within the poll, a failed switchover.
3. **These rows are published and block nothing:** which frame shapes
   the NIC hashes, whether its hash is symmetric, its RETA size, and
   its queue maximum, which is the port's worker cap. The X520's
   unhashed QinQ and PPPoE upstream is its documented degraded mode:
   one worker carries those shapes for a port. The rate one worker
   carries is measured by hw.yml's perf job on the next `v*` tag and
   joins the row.
4. **The ConnectX-5 is listed as not qualified**, with its device
   facts, until its traffic rows are measured and a hardware suite
   runs on it (vbng #509, which waits for the two ports of the mlx5 host
   to be cabled to each other).

Made in Brandon's place, for him to overrule:

5. The list is design/qualified-hardware.md, one row per NIC and
   driver, with the research note as its evidence.
6. A NIC nobody has measured is "not measured", which is a different
   word from "not qualified": iavf, i40e and ice are absent from the
   list until a host has one.
7. `linux-modules-extra` joins tests/hw/host-setup.sh, since DPDK's
   mlx5 driver needs mlx5_ib and ib_uverbs and the cloud image has
   neither.

## Consequences

- The list starts with two qualified rows, the X520's PF and VF, both
  already proven nightly, and one not qualified row.
- An operator reads the worker cap and the degraded mode before
  buying. An X520 access port carrying QinQ or PPPoE has one worker's
  upstream whatever the worker count; downstream, which arrives on
  the core port as IP, spreads.
- Qualifying a NIC is a hardware suite and a host, not a document
  edit. That is slower and is what makes the word mean something.
- No leaf, no patch and no node is added. DPP-28 stands.

Reopened when: the measured one-worker upstream rate is below what a
deployment needs (then the software spread below is the next step,
since it covers every shape on every NIC); or a NIC with a PPPoE
parser (ice with a DDP package) reaches a host.

## Alternatives considered

- **Require QinQ and PPPoE hashing to qualify:** the 82599 never
  hashes PPPoE, so nothing measured would pass.
- **A list with no gate:** a record of what was tried gives an
  operator nothing to hold us to.
- **A VPP patch turning the 82599's extended VLAN mode on:** fixes
  QinQ on the PF for one outer TPID a port, does nothing for PPPoE or
  a VF, and leaves a mode in the NIC that outlives the driver (a VF
  under a PF left in it received no 0x8100, 0x8100 frame).
- **A software spread node on the access port:** fixes every shape on
  every NIC at the cost of a handoff on every upstream packet. Not
  built without a measured need (rule 1); it is the reopening's first
  candidate.
- **The ConnectX-5 qualified on its device facts:** nothing proves a
  circuit shape or a hash on it.
