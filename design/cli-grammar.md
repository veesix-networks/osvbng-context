# The CLI's grammar, rendered from the model

Living design for ADR 0121, built from research/yang-rendered-cli.md
(ledger YCLI-1 to YCLI-12). The problem it solves: an operator of this
product types a datastore path, quoted for the shell, where every
router they know takes words: `osvbng set
'/network-instances/network-instance[name=default]/interfaces/interface[id=lo-subs]/config/ipv4-address'
10.1.1.1/24` for `set network-instances network-instance default
interfaces interface lo-subs ipv4-address 10.1.1.1/24`. It lands in
the order of the last section; each step extends this document with
what it closes.

## The pieces

| Piece | Where | Ledger | State |
| --- | --- | --- | --- |
| One leaf-list entry set and deleted alone, a key that holds a slash, a commit of nothing | osvbng `internal/cp/config/tree.go`, `schema.go`, `datastore.go`; `internal/cli/configure.go` | YCLI-4 (path form), YCLI-7 | done (osvbng #755) |
| What a show of the whole subscriber list costs the CP | osvbng `tests/lib/show-cost.py`, tests/55-scale-mlx5 `Show Cost` | YCLI-12 | measured at 4,000 rows on the dev box and at 5,000 to 50,000 on hardware; under admission, with the bounded show, still to read |
| Words to a path: the resolver, and the word form of `set`, `delete` and `show` in one-shot commands | osvbng `internal/cli/grammar.go` (`offers`, `resolve`, `setTarget`, `deleteTarget`, `showTarget`), `cli.go` parse | YCLI-2, YCLI-3, YCLI-4, YCLI-6 | done (osvbng #763) |
| No two writable nodes of one name at a node, over every built-in module | osvbng `internal/cli/grammar_test.go` `TestNoWordNamesTwoNodes` | YCLI-8 | done (osvbng #763) |
| What may come next from the schema: `?` as a last word | osvbng `internal/cli/grammar.go` (`candidates`, `ask`) | YCLI-5 | done for the schema's half (osvbng #763); values from the datastore, Tab and bash are the next two rows |
| A list's keys, read with a limit | osvbng `api/proto/osvbng/mi/v1`, `internal/cp/mi` | YCLI-10 | open |
| The shell: the line editor, the prompt, edit modes, a script on standard input | osvbng `internal/cli/shell.go` | YCLI-5, ADR 0121 points 4 and 5 | open |
| Completion for bash | osvbng `internal/cli/complete.go` (`completion bash`) | YCLI-5 | open |
| A show of a large list is bounded | osvbng `internal/cp/config` (`EntryLister`), `internal/cp/gnmi/rows.go` (the mi service's `Rows`), `internal/cli/show.go` (`pages`, `-where`, `-all`) | YCLI-9 | done (osvbng #785) |
| No show that pauses forwarding without a confirmation | osvbng `internal/cp/show.go`, `internal/cli/show.go` | YCLI-11 | open |
| Every action of the model as a command: `request` | osvbng `internal/cli/request.go`; `TestEveryActionIsRequestedByItsWords`, `TestRequest`; tests/73 and tests/74 | YCLI-2, ADR 0121's third amendment | done (osvbng #768) |
| Packs of aliases: install, list, show, remove, the expansion before the resolver | osvbng `internal/cli/pack.go`; `TestAPackIsInstalledKeptAndUsed`, `TestTwoPacksThatGiveOneWordAreRefused`, `TestAPackIsCheckedBeforeItIsKept`; tests/27 | ADR 0121's fourth amendment | done (osvbng #771) |
| The lab cases | osvbng tests/27-cli-config; the guides' engineer suites | all | open |

## What a show costs today (YCLI-12)

Measured before any of the grammar, as ADR 0121's amendment asks.

On the dev box, tests/19-reconnect-storm with 4,000 sessions up:

| Reading | Value |
| --- | --- |
| `show subscribers` with no session | 0.33 s wall, the CLI's own start; no CPU in the CP |
| `show subscribers` with 4,000 rows | 0.63 s wall, 0.43 CPU-seconds in the CP process, 775,762 bytes |
| CP resident memory over ten such shows | 351 to 419 MiB; whether it is given back was not read |
| Reconnect waves with no show running | 1165 and 1256 sessions a second |
| The same wave with one show loop | 1207 |
| The same wave with four show loops | 1205 and 1203 |

On hardware (tests/55-scale-mlx5 on a ConnectX-5 node, hw.yml run
50436352880): after each wave holds, three shows of the whole list,
their mean. IPoE:

| Rows | Wall | CPU in the CP, a show | Output | CP resident memory, before and after the three |
| --- | --- | --- | --- | --- |
| 5,000 | 1.85 s | 1.42 s | 0.93 MB | 264 to 461 MiB |
| 10,000 | 2.93 s | 2.86 s | 1.87 MB | 341 to 602 MiB |
| 20,000 | 5.13 s | 6.94 s | 3.74 MB | 441 to 1,012 MiB |
| 50,000 | 12.5 s | 20.1 s | 9.39 MB | 756 to 2,192 MiB |

The other protocols read the same shape at 50,000 rows: PPPoE 13.9 s
and 24.3 CPU-seconds, L2TP 11.3 and 16.7, VXLAN 14.1 and 23.2, relay
and proxy 12.7 to 13.9 and 19.3 to 22.9, and IPoE with a NAT mapping
the dearest at 17.5 s and 30.2 CPU-seconds, 944 to 2,727 MiB.

What the figures say:

- **The cost is there today, before any grammar.** One operator
  typing `show subscribers` on a box with 50,000 sessions takes more
  than one and a half of the CP's cores for twelve seconds.
- **It is worse than linear.** 0.28 ms of CPU a row at 5,000 rows,
  0.40 ms at 50,000: ten times the rows cost fourteen times the CPU.
- **Memory is the sharper edge.** Three shows grew the CP's resident
  memory by 1.4 GiB at 50,000 rows, about 480 MiB a show for 9.4 MB
  of output. Whether the runtime gives it back was not read; a box
  sized for its sessions does not have that to lend either way.
- On the dev box at 4,000 rows the same show cost 0.1 ms a row and
  moved a reconnect wave by nothing measurable, which is why it had
  not been seen: the cost appears with size.

The shows here ran after a wave, never during one, so what a show does
to admission at this size is inferred from the CPU it takes and not
yet measured. tests/55 now records the show's cost at every wave
(`show` in scale-results.json), which is where the bounded show is
measured against these rows.

## Words to a path

One function is the whole grammar: `resolve(schema, place, verb,
words)` returns the datastore path and, for `set`, the value. Every
verb then does what it does today with that path, so the token form
and the path form cannot behave differently (YCLI-6): an argument that
begins with `/` skips the resolver and is read as now.

The walk starts at the root, or at the shell's place (below), and
takes one word at a time against the schema node it stands on:

- **A container** is its name. **A list** is its name followed by its
  keys' values in the order the list's `key` statement gives them, one
  word each: `network-instance default`, `tag 1`.
- **`config` and `state` are never typed** (ADR 0121 point 3). At a
  node, the names offered are its child containers and lists other
  than `config` and `state`, and the leaves of its `config` container
  for `set` and `delete`, of its `state` container for `show`. A node
  that holds leaves of its own, outside that shape, offers them as
  they are.
- **A key's own leaf is not offered**: `name` under `user-plane up-1`
  is already said. An entry with nothing but its keys is made by the
  words that end at it: `set user-planes user-plane up-1`.
- **A leaf** takes one word, its value, typed against the schema as
  the path form's bare value is. **A leaf-list** takes one word, the
  entry: `set ... ipv4-address 10.1.1.1/24` adds it, `delete ...
  ipv4-address 10.1.1.1/24` is the path with `[.='10.1.1.1/24']`, and
  `delete ... ipv4-address` removes them all (point 6, YCLI-4).
- **A container or a list entry given a JSON document** as the last
  word merges it, as the path form does. `set / {...}` stays the way
  to load a whole configuration.
- **A view keeps its name.** `show subscribers`, `show pools` and the
  rest are single words and are looked up first, as today;
  `show user-planes` is the view, and `show user-planes user-plane
  up-1` is the entry's tree.

A word the node does not offer is refused before anything is sent,
naming the node and what it does offer, the first few names and a
count. A value the leaf's type refuses is the schema's own error, as
today.

**The ambiguity test (YCLI-8).** For every node of every built-in
module, the names offered for `set` are unique. A child container
named as a `config` leaf of the same node fails the build with the
node in the message, and the module's author renames one. To show, a
child node keeps its word over a `state` leaf of the same name (ADR
0121's second amendment): the test's first run found a user plane's
`dataplane`, a state leaf since 1.0.0 and the launch settings'
container, and neither is renamed. The same test walks every configuration
leaf of the schema, writes its words, resolves them and compares with
the leaf's path, so the resolver is proven over the whole model and
not over examples.

## What may come next

`candidates(schema, place, verb, words, partial)` is the other half of
the grammar: the names a node offers that begin with what is typed,
each with what it is (container, list, leaf, value), its YANG
description, and for a leaf its type and range or pattern. Where the
next word is a value:

- a boolean offers `true` and `false`; an enumeration and an
  identityref offer their values (YCLI-5);
- a list's key and a leafref offer the keys that exist, read from the
  CP when asked and never kept (ADR 0121 point 8), within the bound
  below;
- anything else shows its type and range and offers nothing.

It is reached three ways and is the same answer each time: a last word
of `?` in a one-shot command (`osvbng set network-instances ?`), `?`
and Tab in the shell, and bash's completion through `osvbng complete`,
which the script from `osvbng completion bash` calls.

**Keys with a limit (YCLI-10).** gNMI's Get has no limit, so reading a
list's keys with it reads and encodes the list. The mi service gains
one RPC, `Keys(path, prefix, limit)`, answered from the caller's
candidate when one is open and else from running: the keys of the
list at the path that begin with the prefix, at most `limit`, and
whether there were more. It walks the entries the tree already holds
and encodes nothing but the keys it returns. The CLI asks for 50 and,
when there are more, offers none and says how many letters more would
narrow it. It is configuration only: a state list (the subscribers)
has no keys to offer until YCLI-9 gives it a bounded read, and
completion there shows the key's name and type.

## The shell

`osvbng` with no command opens it. It is the one-shot commands read a
line at a time over one connection: the same dispatcher, the same
output, the same exit code for the last command.

- **The line editor** is `golang.org/x/term`: history, the usual line
  editing, and a callback on every key, which is where Tab and `?` are
  taken. It is the Go project's own and the smallest that does this;
  chzyer/readline, v0's, is larger and no longer maintained. ADR 0121
  left the choice to this design.
- **Words** are split on spaces; a word in double quotes may hold
  them, and a backslash keeps the next character. A JSON document is
  the rest of the line as typed.
- **The prompt** says where the operator stands: `osvbng>` with no
  candidate, `osvbng#` with one open, and the place in between when
  there is one: `osvbng [network-instances network-instance default]#`.
  Whether a candidate is open is asked of the CP when the shell starts
  (a candidate opened by a one-shot command earlier is the same
  principal's) and after every command that can change it. A candidate
  the CP dropped, on a failover or because running moved, is said in
  those words at the next command, never discovered by a refusal that
  does not explain itself.
- **Edit modes** (point 5). `edit <words>` checks the words name a
  container or a list entry and makes it the place; `set`, `delete`
  and `show` are then relative to it; `up` steps one node out (a list
  entry and its list together), `top` leaves it. The place is a list
  of words in the shell and nothing else: every RPC carries the full
  path. `edit` on an entry that does not exist yet is allowed and
  creates nothing; the first `set` under it does.
- **A script.** When standard input is not a terminal the shell reads
  it line by line with no editor: `osvbng < changes.txt` is one
  connection for the lot. It stops at the first command that fails and
  exits 1, since a commit after a set that was refused is not what the
  script meant. Lines that begin with `#` are skipped.

Not in this design, by rule 1: pipes to filters (`| match`), command
aliases, abbreviations of unique prefixes. Each is a request to answer
when an operator makes it.

## A show that is bounded (YCLI-9, YCLI-11)

The figures above set what it has to do: the CP must never assemble a
large list whole, and neither must the CLI.

Where the cost is. A Get of the list has every state provider under
it fill a tree with all of it (each leaf set through the schema's
parser), then encodes that tree as one JSON value, then the CLI
decodes it and lays out every row to size the columns. Fifty thousand
entries of about forty leaves are two million leaf writes and one
9 MB document, built whole at each of the three steps. Nothing in
that path can stop early. Which step holds the 480 MiB is read with a
profile when this piece is built, before anything is changed.

The shape of the answer:

- **A ranged read in the provider contract.** A provider of a list
  may serve `after` a key and at most `limit` entries, in key order.
  The subscribers provider does: it walks its sessions from the key
  and fills that many. A provider that does not is small by nature
  (the pools, the user planes) and is read whole as today.
- **One streamed RPC on the mi service**, `Rows(path, columns,
  where, limit)`: the CP reads the list a page at a time through the
  ranged read, keeps the rows the filter matches and the columns
  asked for, and sends each page as it is ready. It holds one page,
  never the list. `where` is a leaf of the entry and a value it
  equals or begins with, evaluated in the CP (YCLI-9: "filtering done
  in the CP").
- **The CLI prints as pages arrive**, with column widths from the
  first page, and stops at a count: `show subscribers` prints the
  first 1,000 and says how many more there are and how to narrow or
  ask for all (`show subscribers where circuit olt1`, `show
  subscribers all`). `all` streams the lot with one page in memory at
  either end.
- **gNMI's Get is untouched.** A collector that asks for the whole
  list gets it, as the specification says it must, at the cost above;
  what changes is that the operator's own tool no longer does that by
  accident. The same ranged read can later serve a Get of one page if
  a client needs it.

Each of the page size, the default count and the filter's grammar is
settled when this piece is built, against the rows above: the test is
the same three shows in tests/55 at 50,000 sessions, and a wave
started while they run.

### As built (osvbng #785)

The profile first, as asked above. A synthetic 50,000 IPoE sessions
behind the real provider, tree and encoder, on the dev box:

| Step in the CP | Time | Allocated | Held when the step ends |
| --- | --- | --- | --- |
| Providers fill the state tree | 650 to 740 ms | about 1.2 GB | about 200 MiB |
| The tree encoded to a value | 194 ms | 520 MiB | 92 MiB |
| The value marshalled to JSON | 194 ms | 536 MiB | 70 MiB, a 25 MB answer |

The three are alive together until the answer is sent, about 370 MiB,
and the runtime lets the heap double before it collects: that is the
480 MiB a show of the hardware run. The fill is two thirds of the
time and of the allocation, and more than half its CPU is the
collector. Two causes inside it were cheap. `SessionID` built a string
replacer on every call, 9 KB a row and a punt (fixed, osvbng #1105).
The merge copies a path for every leaf, about a third of the fill's
allocation; that is the configuration tree's own code and was left,
since the CLI no longer fills a large list whole.

What was built, and where it differs from the shape above:

- **The ranged read is a listing, not an `after` and a `limit`.** A
  provider that pages a list implements `config.EntryLister`: the key
  of every entry, in order, with nothing rendered. The reader then
  makes a read narrowed to a page of those entries, which every
  provider under the list already serves (a read of one entry is as
  old as the contract). So one method on one provider pages the
  subscribers, and the block providers of each access protocol and of
  NAT are untouched. Listing 50,000 ids is 10 ms and 28 MiB, once a
  read; a provider asked `after` a key would sort its sessions for
  every page.
- **The re-export pass runs once an assembly.** A read narrowed to
  an entry re-exported the configuration above the list each time: a
  read of one subscriber cost five times its own state. An assembly
  of several prefixes now renders each anchor once. (A page no longer
  goes through an assembly at all, below.)
- **`Rows(path, where, limit)` has no `columns`.** The CP fills an
  entry whole whatever is printed, so leaving leaves out of the page
  saves part of the encoding of a page and nothing else. The field
  is an addition if a reader needs it.
- **A page is 500 entries.** An entry that went between the
  listing and its page is left out. A list no provider pages is read
  whole through the assembly, once, and cut into pages.
- **The CLI prints the first 1,000 rows** and a line under them: how
  many the list holds, and that `-where <leaf> <value>` narrows it
  and `-all` prints every row. They are flags, as `-over` is, and not
  the words `where` and `all` of the sketch above: a word after a
  list is a key's value in the grammar, and an instance may be named
  `all`.
- **`-where` is one leaf and one value**, equal or, with a final
  `*`, a prefix, applied in the CP a page at a time. The CP still
  fills every entry to test it: narrowing costs the list's CPU and a
  page's memory.
- **Only the list that is read is bounded.** A list inside another's
  entries is read with its parent, whole, and `-where` is refused
  there. A tree of a container above a large list is still one Get.
- **A CP without `Rows`** answers `Unimplemented` and the CLI reads
  the list with one Get, as before.

That much made a first screen cost a page and held the CP's memory
flat, and on hardware the show was still slow: 1.09 s for the first
screen at 5,000 sessions and 1.15 s at 50,000, with the CP spending
0.29 to 0.61 CPU-seconds on a thousand rows, and 10 s and 20
CPU-seconds for every row of 50,000. Three causes were found under
it, each by a profile, and each is fixed.

- **The schema was built forty-one times at every start.** The
  loader asked goyang for each module's entry through
  `Modules.GetModule`, which runs `Process` again on every call:
  the entry cache is dropped and every module converted anew. With
  forty modules, 300 ms and 310 MB of allocation before the CLI did
  anything, `help` included, and as much at every start of the CP.
  The loader takes the entries the one `Process` made: 29 ms and
  22 MB. It was most of the first screen's second.
- **A row went through a tree.** A provider renders an entry as
  objects; the assembly made a node for every leaf of it and put
  each value through its type, and the encoder turned the tree back
  into the objects it had started from, which `encoding/json` then
  walked by reflection: about 70 KB of garbage a subscriber for 190
  bytes printed. A page of rows is now the providers' objects
  themselves (`config.Component.Rows`: the view's writes land in a
  set of rows in place of a tree), written by an encoder of exactly
  those shapes (`config.AppendJSON`). A page of 500 went from 9.3 ms
  and 23 MB to 1.7 ms and 5 MB on the dev box. A value is not put
  through its leaf's type on this path, so OS-20 is held by State,
  which gNMI, NETCONF and a show of one entry still read; each
  provider under the subscriber list has a test that holds its rows
  to the tree's encoding (`rowsAreTheTree`).
- **The collector.** With 50,000 sessions the CP holds about 1 GiB,
  and every cycle marks all of it. The CP's profile over shows of
  every row at that size had `runtime.gcBgMarkWorker` at 57 percent:
  the per-row work was flat in the list's size and the rest was the
  garbage a row made. That is what the two changes above cut, and
  what is left of a row's cost is the providers building an object
  for every block of every subscriber, about 18 KB a row, the lease
  block a quarter of it.

Measured on the lab's hardware (tests/55-scale-mlx5, IPoE, the CLI in
the CP's container, three shows each):

| Sessions | First screen: wall, CP CPU | Every row: wall, CP CPU | CP resident memory over the six |
| --- | --- | --- | --- |
| 5,000, before | 1.09 s, 0.29 s | 1.79 s, 1.35 s | 263 to 299 MiB |
| 5,000 | 0.24 s, 0.05 s | 0.40 s, 0.32 s | 237 to 271 MiB |
| 20,000, before | 1.14 s, 0.35 s | 4.45 s, 6.5 s | 481 to 541 MiB |
| 20,000 | 0.24 s, 0.05 s | 1.06 s, 1.83 s | 429 to 498 MiB |
| 50,000, before | 1.15 s, 0.61 s | 9.99 s, 20.6 s | 767 to 851 MiB |
| 50,000 | 0.25 s, 0.07 s | 2.19 s, 4.05 s | 1,110 to 1,149 MiB |

"Before" is the paged read through a tree, the first thing built
here; main's one Get of 50,000 was 12.5 s, 20.1 CPU-seconds and 1.4
GiB of growth over three shows. The first screen no longer depends on
the list. Every row still costs the CP more a row at 50,000 than at
5,000 (81 against 63 microseconds), which is the collector again.
tests/55 records both shows and the CP's CPU profile over shows of
every row at each wave. A wave started while the shows run (YCLI-12)
is still to take.

### As built (osvbng #1110)

#785 left a show of every row at 2.2 s for 50,000 sessions. The bar
set for it afterwards is 200 ms (Brandon, 2027-01-02), and what it
took is a different read, not a faster one of the same kind.

- **The CP sends the table, not the entries.** `Rows` takes `cells`,
  the `columns` wanted and a `where_column`, and answers with a
  `header` and pages of text: a line a row, a tab between cells
  (`config.AppendCell`; a tab, a newline and a backslash inside a cell
  are escaped). The columns are chosen in the CP by the CLI's own rule
  (`config.Component.CellColumns`), so a reader needs no schema.
- **A provider writes a row's leaves from its record.** A provider
  that can is a `config.CellProvider`: it is asked for the leaves the
  columns name and hands each row over as string headers and numbers
  (`config.CellRow`), with no object made. The pipeline answers every
  leaf directly under a subscriber's state so
  (`internal/cp/pipeline/state.go`, `contextTextLeaves`, which the
  tree's rendering reads through as well, so the two cannot differ;
  `TestTheCoresCellsAreItsEntries`). A column no cell provider answers
  (a counter) is read through the entries' objects for that read, and
  the two ways give the same bytes (`TestCellsAreTheEntriesText`).
- **The pages of a read of every row are rendered at once**
  (`gnmi.cellsOfEvery`): four readers, each a page of 2,000, sent in
  the list's order, no more than eight pages rendered and not yet
  sent. They take the pipeline's lock as readers (`Pipeline.mu` is a
  `sync.RWMutex` for this one read), so a show holds no other show up
  and holds a writer up for one row at a time, as before. A read with
  a limit (the first screen) stays one reader: it is 30 ms.
- **The CLI prints a page as it arrives and loads no schema to do
  it** (`internal/cli/cells.go`, `cli.Run` with the schema's loader).
  A show by a view or a path asks for cells before anything else; a
  list the CP does not answer so, or a CP from before cells, is read
  as entries as #785 built it.
- **A row is kept by its leaf's text as a table prints it** on both
  reads, so `-where established-at '2027-01-02T*'` is a date.

Where the time was, in the order it was found, each by the CP's
profile at 50,000 sessions on the lab's hardware:

1. An object a block a row, 18 KB of garbage a row, and the collector
   marking 1 GiB for it. Gone with the cells.
2. The CLI building the schema before it asked anything: 95 ms of
   every command on that hardware. Not built for a show of cells.
3. Listing: a reference made for each session and a sort of 50,000
   ids on one core. The ids are now read straight off the index and
   sorted in four parts.
4. What was left was memory, not instructions. A session's record is
   a dozen places nothing else has read since it was established; at
   that size a lookup of one session in the index was 750 ns and a
   cell's first read of its string was a miss. One reader spent 110 ms
   on the rows and the benchmark on the same machine, whose sessions
   sit together in memory, 45. Several readers overlap those waits,
   which is what the four are for.

Two things about the measurement, both learned the slow way:

- **A lab image is not rebuilt by `make lab`.** Two runs measured a CP
  from before the change they were for, and read as "no difference".
  `tests/build-images.sh` first, and the profile says which binary it
  was: a function the change deleted was still in it.
- **A lab image is built with coverage** (ADR 0027), and its counters
  are memory every reader writes: the instrumented CP reads 50,000
  rows in 110 ms where a release build reads them in 79. Figures for
  a reader are taken on an image built without `GOFLAGS=-cover`.

Measured on the lab's hardware (tests/55-scale-mlx5, IPoE, a release
build, three shows each; "direct" is the CLI run in the CP's network
namespace with its output discarded, "docker" is `docker exec` in the
CP's container, where any command at all takes 74 ms):

| Sessions | First screen: direct, docker | Every row: direct, docker | CP CPU for every row |
| --- | --- | --- | --- |
| 5,000 | 22 ms, 86 ms | 29 ms, 93 ms | 13 ms |
| 50,000 | 29 ms, 93 ms | 79 ms (82 at most), 159 ms (168 at most) | 128 ms |

The CP's resident memory was 1,103 MiB before the six shows at 50,000
and 1,104 after. Of the 79 ms, about 20 is the CLI starting and
connecting, about 30 the listing and the four readers, and the rest
the CLI laying 9 MB out and the transfer, which overlap the readers.

Not built, and known:

- A show of a container above the list is still one Get.
- A show by the model's words resolves them through the schema first,
  so it pays the schema's 95 ms before the same read.
- A wave started while the shows run (YCLI-12) is still to take.
- The CP's tick reads every session and lease whether or not anything
  is due, about 6 percent of a core at 50,000 idle sessions and more
  than the shows cost (osvbng #1111). A show that meets it waits for
  it, which is the spread between a show's mean and its slowest.

## Actions

`request <words> <action> [<input> <value>]... [-m text]` (ADR 0121's
third amendment). The words are walked as `show` walks them, state
included, and stop at the first word the node does not offer as a
container or a list: that word is the action, looked up in the
schema's own list of the node's actions. What follows is the action's
input, a leaf and its value at a time, each typed by the schema as a
`set`'s value is. `?` after a node lists its actions and the words
below it under which an action lies, so `request ?` shows the parts of
the model that can be asked to do something and nothing else; `?`
after an action lists its input leaves. The four short verbs of
action.go are unchanged and are the same RPC.

## Packs

ADR 0121's fourth amendment. What other systems do, read for it:
SR Linux's `environment alias "<name>" "<command>"` makes a name stand
for a whole command, with `{}` as an unnamed and `{name}` as a named
optional argument, and keeps aliases with the rest of the CLI
environment in `~/.srlinuxrc` for a user and
`/etc/opt/srlinux/srlinux.rc` for everyone, the second loaded first
(Nokia SR Linux System Management Guide 25.7, "CLI interface":
"Configuring command aliases" and the environment sections). It has
no notion of a pack; the unit of sharing there is the rc file.

Here an alias is narrower and a pack is a unit:

- `alias <word> [{argument}...] = <words>`, one word, its arguments
  required and in order. `expandAlias` replaces a first word that is
  an alias, with the arguments after it, by what it stands for, in
  `Run` before `?`, the resolver or a request reads the words. Nothing
  downstream knows.
- A pack is `name`, an optional `description` and its aliases, a
  line each. `check` holds it to the model at install and at every
  load: no alias is a command of the CLI, a view or a top word of the
  model, and what each stands for resolves, to write or to show.
- The user's directory is the operating system's configuration
  directory under `osvbng/packs`, or `OSVBNG_PACKS` (a container
  mounts one); the site's is `/etc/osvbng/packs`. A pack is the file
  `<name>.pack` there.
- Two packs with one alias, and a pack that no longer fits the model
  after an upgrade, stop every command that takes words with the
  reason, and no other command. `?` at the top lists the aliases with
  their pack.

Left for the shell, when it is built: an alias as the first word of
`edit`, and Tab over alias names.

## Found, and not in this design

- `validate`, the candidate checked without committing, is an RPC the
  CP has and the CLI has no verb for.

## Rule 9 and rule 10

Nothing here knows an access protocol, a transport or a dataplane: the
grammar is the schema's, and a module added to the built-in list
renders with no CLI code (YCLI-2). No policy is decided in the CLI.
The CLI holds nothing the CP does not, so a CP failover costs a
candidate, as today (GL-15), and the shell says so.

## Order of work

1. The resolver, the token form of `set`, `delete` and `show` in
   one-shot commands, `?` as a last word, the ambiguity test.
   tests/27-cli-config gains the token cases.
2. The `Keys` RPC and the candidates from the datastore; `complete`
   and `completion bash`.
3. The shell: the editor, the prompt, edit modes, a script on standard
   input.
4. The bounded show, after its section is written. Done (osvbng
   #785), before the `Keys` RPC and the shell of steps 2 and 3.
5. The guides' engineer suites, in the token grammar: each guide's
   configuration built a step at a time with detours from a seed, and
   the result compared with the same guide committed whole.
6. docs/manage/cli.md and configuration.md rewritten around the token
   form, the path form kept as the scripted one.
