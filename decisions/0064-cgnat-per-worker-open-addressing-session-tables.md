# ADR 0064 - The cgnat session tables are per-worker open-addressing tables sized from the pools, not bihashes

- Status: Accepted (2026-11-25; the lever Brandon named on 2026-11-21
  when he amended the create row's budget, filed as vbng #461)
- Date: 2026-11-25
- Deciders: Brandon
- Issue: vbng #461
- Amends: ADR 0062 point 5 (the session tables' structure and sizing)

## Context

ADR 0062 point 5 gave every owner worker its sessions "in that
worker's pools and bihashes": the inside 6-tuple and the outside
5-tuple each mapped to the session by a `bihash_16_8`, the shape
nat44-ed uses and the known quantity when the plugin was written. The
hardware rows of the first four builds (design/cgnat.md, every "As
built") read the hit rows inside their budgets and the create row
outside its 400: 897 and 956 clocks cold on hw-x520 and hw-mlx5, 1870
and 2040 with a million sessions held on the worker. Brandon amended
the budget on 2026-11-21 to the measured class (at most 1000 cold, at
most 2100 at a million) and named the lever rather than build it in
that session; the cold row has read over the 1000 since 1.1 (1030,
1100; 946 and 1000 on the final 1.3 build).

The cost is the bihash's shape, not the plugin's: a create adds to two
tables and the expiry it runs frees two entries, and each of the four
is a bucket word on a line the worker last touched a million sessions
ago, a compare-and-swap on the bucket lock, and a key-value page on a
second such line. The lock and the two-level indirection exist so
that readers on other threads can search while one writer changes a
bucket. Here there is no second thread: every session of a mapping
lives on its owner (ADR 0062 point 5), the owner alone writes and
reads its session tables, and the CLI and the dump walk the session
pools, not the tables. The bihash also sizes itself from the startup
knob `cgnat { max-sessions }`, a bound it grows into page by page,
while the session pools it indexes are sized from the pools' own
`max-sessions` at the pool's enable and never grow.

## Decision

**Each worker's two session tables are open-addressing hash tables of
32-byte slots (the two key words, the packed pool and session index,
the hash), two to a cache line, written and read by the owner alone
with no lock, probed linearly from the slot the key's crc32c names,
and deleted from by backward shift so no tombstone ever accumulates
and no rebuild is ever needed. A table's size is a power of two at
least twice the capacity it serves, and that capacity is the sum of
the worker's shares of every pool's `max-sessions`: the table is made
under the barrier the pool paths already take (a pool appearing,
leaving or resizing), the live sessions of the worker's other pools
reinserted from their own fields, and never grows on the data path.**

1. One line per entry. A hit is the key's slot and at most the next
   few, a miss the same, an add the first empty slot after it, a
   delete the slot and the shift of what follows it. The node
   prefetches the next packet's in2out slot as it prefetched the
   bucket; the create prefetches the oldest session's two slots when
   it reads that session and the new flow's out2in slot when the EIM
   entry gives it the port, so the four table lines of a create are
   on their way while the expiry and the session's writes run.
2. The capacity bound makes overflow impossible: a create is refused
   at the pool's per-worker capacity before any slot is written, so
   a table at twice the summed capacity is never more than half full.
3. The memory is an anonymous mapping the kernel hands over zeroed,
   so an empty slot is a zero slot, with every page written once at
   init under the pool change's barrier and transparent huge pages
   asked for (`madvise`). As first written this point left the pages
   to their first touch, as the bihash arena does; measured on the
   dev box (2026-11-25, "As built" in design/cgnat.md), the cold
   create then read 1180 clocks against the bihash's 912, since the
   hash scatters a cold run's first touches over every page of the
   table and each is a page fault on the create row. The init pass
   is 64 MB a table at a million sessions of capacity, 128 MB per
   worker, written at a pool's create, delete or resize and never on
   the data path; against the 2 GB the four bihashes populated at a
   million flows.
4. The keys are unchanged (the inside 6-tuple with the table index,
   the outside 5-tuple), and carry no pool index: a mapping belongs to
   one pool and a pool's outside prefixes are its own through the DPO,
   so both are unique across a worker's pools and one table per
   direction serves them all. The value packs the pool index and the
   session index as the bihash value did.
5. The EIM table and the reverse table stay bihashes: one entry per
   inside endpoint, hot at any flow count, off the create's critical
   lines; the startup knob `max-sessions` keeps sizing them.
6. The rows this restores (design/cgnat.md "The measurement"): the
   create with a million sessions held under 1000 clocks on hw-x520,
   the cold create under it, the hit rows unmoved, and the budget row
   back to one figure.

## Consequences

- A pool appearing, leaving or resizing rebuilds the worker's two
  tables under the barrier it already took, reinserting the other
  pools' live sessions: bounded by the summed capacity, one shot per
  change, the barrier count unchanged (CGN-93). The pool-flap row
  prices it.
- The plugin's session memory follows the pools' `max-sessions`,
  which the control plane sets, rather than a startup knob an
  operator must size to them.
- `cgnat_table16.c` stays for the EIM table's bihash; the session
  tables need no template unit.
- Nothing on the API or the contract changes (cgnat.api stays at
  1.3); the lab's view of a session is the session pool's, as before.

## Alternatives considered

- **A table per (worker, pool), sized at the pool's share, no
  rebuild:** the in2out node would know the pool only after the owner
  table's lookup and the mapping's line, so the slot could not be
  prefetched a packet ahead from the header alone, and the hit row at
  a million flows would pay a dependent miss. Rejected for the hit
  path.
- **Keep the bihash and raise the bucket count:** fewer collisions,
  the same bucket word, lock and page per operation; the create's
  cost is the four lines and the lock, not the chain length.
- **Tombstones on delete with a periodic rebuild:** a rebuild is a
  walk of a million slots on a worker, a stall the backward shift
  avoids for the cost of a few moves per delete.
- **A fixed table from the startup knob, the pools refused past it:**
  turns a sizing hint into a hard limit the control plane cannot see
  and the rig and the lab would have to configure; the pools already
  carry the number.
