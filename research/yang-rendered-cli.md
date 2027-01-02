# Research note: a CLI rendered from the YANG model (management plane, the osvbng CLI)

- Date: 2026-12-19
- Issue: none yet (Brandon, 2026-12-19, in session: "why have we never
  allowed the ability to render it like a real CLI", after the first
  run of tests/70-reconfiguration)
- Phase 1 step or work package: outside the M2 queue, opened by Brandon
- Feeds ADRs: 0121

## Question

The osvbng CLI takes a datastore path and a value: `osvbng set
'/network-instances/network-instance[name=default]/interfaces/interface[id=ci-lo-1]/config/mtu'
1400`. An operator expects `set network-instances network-instance
default interfaces interface ci-lo-1 mtu 1400`, completion on Tab, `?`
for what may come next, and a shell that holds the candidate open.
What would it take to render that from the YANG modules the CLI
already carries, what do the CLIs that do it look like, and what has
to be decided first.

## Sources read

- osvbng main at tests/70-reconfiguration's merge (#752):
  `internal/cli` (2,330 lines), `internal/cp/config` (the schema, the
  path parser, the tree), `api/proto/osvbng/mi/v1/mi.proto`.
- ADR 0019 (the datastore, "the CLI is a frontend, not a second
  config path"), ADR 0044 point 10 ("the CLI is a gNMI client"),
  research/gnmi-listener.md (GL-15, the candidate per principal).
- osvbng v0, `cmd/osvbngcli` on the `v0` branch: shell.go, tree.go,
  completion.go, cli.go, contract.go (file list, sizes and the
  declarations; not read line by line).
- Clixon, "CLI" (clixon-docs.readthedocs.io/en/latest/cli.html), read
  2026-12-19: the autocli.
- Netgate TNSR, "Using the AutoCLI"
  (docs.netgate.com/tnsr/en/latest/basics/autocli.html), read
  2026-12-19: a product shipping Clixon's autocli.
- YumaWorks yangcli-pro, "Config Mode"
  (docs.yumaworks.com/en/latest/yangcli/config-mode.html), read
  2026-12-19.
- gnmic, "prompt" (gnmic.openconfig.net/cmd/prompt/), from its
  summary in search results only; the page itself and its source were
  not read.
- Not read, and named because they are the obvious references: Junos'
  and Nokia SR OS MD-CLI's configuration modes, Nokia SR Linux's CLI,
  Cisco NSO's (tail-f) CLI and its YANG extensions, klish. Adtran's
  SDX CLI, which Brandon recalled as rendered from YANG over NETCONF:
  nothing public was found that says what it is built on.

## What the CLI is today

One binary, one-shot commands, no shell. It carries the CP's YANG
modules compiled in (goyang) and uses them for two things: `show` lays
a Get's answer out as a table or a tree from the schema, and `set`
types a bare leaf value into JSON before it is sent. The configuration
verbs are the mi service's transaction RPCs one to one (Enter, Edit,
Delete, Diff, Validate, Commit, Discard); the candidate lives in the
CP under the connection's principal, which is how separate shell
invocations share it. The grammar is not generated: the operator types
the path.

What an operator met in the first ten commits of tests/70's manual
run:

- `set <leaf-list> <value>` is refused ("not a leaf: give its value as
  a JSON document"); `jsonValue` types a bare value for a leaf only.
- One entry of a leaf-list cannot be removed. `Edit` with a document
  merges, and a leaf-list merges as a union, so setting the shorter
  list is "no changes"; `delete path[.=value]` is refused by the path
  parser ("unterminated key", a `/` inside the value). The list is
  deleted and set again in one candidate.
- A commit with no changes makes a generation.
- Every path is quoted for the shell because of `[` and `]`.

## What v0 had

An interactive shell: readline (chzyer/readline), a command tree of
space separated tokens with typed arguments, Tab completion, `?`-style
help, `configure`, `commit`, `discard`, a `| format` pipeline. The
tree was registered by hand per command (tree.go AddCommand) beside a
generated contract. The rewrite kept the transaction model and the
schema and dropped the shell and the token grammar; no ADR records
that as a decision, the ADRs only say the CLI is a thin client.

## How the others do it

**Clixon's autocli (and TNSR, which ships it).** The CLI syntax is
generated from YANG at start: a container or a list is a keyword, a
list's key is a variable after it, a leaf is a keyword and a value.
`set`, `merge` and `delete` each take the generated tree: `set
interfaces interface eth9 type ex:eth`, `delete interfaces interface
eth9`. For a leaf and a leaf-list `set` and `merge` are the same; for
a container `set` replaces and `merge` merges, and both projects tell
the operator to prefer `merge`. Pressing return on a container or list
enters it as an edit mode with the prompt showing the place (`up`,
`top`). Values complete from the datastore (existing list keys,
leafref targets). `validate` and `commit` act on the candidate.
Clixon's own standards page lists "Set leaf-list" among its
limitations without saying more, and neither page shows one leaf-list
entry being removed.

**yangcli-pro.** A NETCONF client whose config mode makes every
configuration node's name a command: `interfaces`, then `interface
eth0`, then `mtu 9000`, or the whole path on one line. Deletion is a
`no` prefix: `no interfaces interface test1 description`. A leaf-list
takes values after its name and loses them the same way: `color blue
green`, `no color red`. Completion offers the children valid here, and
after a leaf the values of a boolean, an enumeration, bits or an
identityref; a range or pattern is shown when a value is refused. When
edits are applied is a setting (per line, per level, manual, or to the
candidate with `commit`).

**gnmic's prompt.** An interactive mode in a Go gNMI client with path
suggestions from loaded YANG, the nearest thing to ours in language
and transport; known here only from its description.

What they share: the grammar is the schema walked from the root; a
list entry is named by its key values in key order; completion comes
from the schema for node names and enumerated values, and from the
datastore for keys and leafrefs; the transport underneath is the
device's own transactional interface (NETCONF for both), never a
second configuration path.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| YCLI-1 | The CLI remains a frontend of the one datastore: every command is the mi service's or gNMI's own RPC, and nothing is computed or stored in the CLI that the CP does not have | ADR 0019; ADR 0044 point 10 | open | - |
| YCLI-2 | The command grammar is generated from the YANG modules built into the binary, so a new module's nodes are commands with no CLI code | this note; ADR 0044 point 10's rule for `show` | done | TestEveryConfigurationLeafIsReachedByItsWords (osvbng #763) |
| YCLI-3 | A configuration node is addressed by its names and its list keys' values, space separated, with no quoting an ordinary shell or the CLI's own prompt needs | this note, the operator's first ten commits | done | TestEveryConfigurationLeafIsReachedByItsWords; observed: tests/27-cli-config "Words Name The Same Node As Its Path" (osvbng #763) |
| YCLI-4 | A leaf-list takes a bare value, and one entry of it can be added and removed without naming the others | this note, tests/70 "An Address Removed From A Live Interface Leaves Both" | done | TestWordsBecomeTheVerbsPaths; TestALeafListTakesOneBareEntry; observed: tests/27-cli-config "Words Name The Same Node As Its Path" (osvbng #755, #763) |
| YCLI-5 | Completion offers the node names valid at the cursor, a list's existing keys, and the values of a boolean, an enumeration and an identityref; help shows the node's YANG description, type and range | Clixon cli.html; yangcli-pro config-mode.html | open | - |
| YCLI-6 | The path form the CLI takes today keeps working, so scripts, the suites and the documentation's examples are not broken by the new grammar | tests/27-cli-config, tests/70-reconfiguration, docs/manage | done | TestAskAndTheWordFormOverTheWire; TestConfigureVerbs; observed: tests/27-cli-config, the path-form cases unchanged (osvbng #763) |
| YCLI-7 | A commit that changes nothing says so and makes no generation | this note | done | TestACommitWithNoChangeMakesNoGeneration; observed: tests/70 "A Commit That Changes Nothing Makes No Generation" (osvbng #755) |
| YCLI-8 | The grammar's output for every built-in module is checked in a test, so a YANG change that makes two commands ambiguous fails the build | this note | done | TestNoWordNamesTwoNodes (osvbng #763) |
| YCLI-9 | A show of a large list is bounded: paged or streamed, with filtering done in the CP, and never a whole list built in the CP or the CLI to print its first screen | Brandon, 2026-12-19 ("large show commands that may show tens of thousands of subscribers will not slow down the CLI and most importantly never slow down the UP/CP"); OS-35 | done | TestRowsReadsAListInPages; TestRowsAsCells; TestCellsOfEveryRowAreSentInOrder; TestAShowAsCellsIsTheShowOfItsEntries; TestAShowOfAListIsBounded; TestAShowOfAListIsNarrowedInTheCP; observed: tests/19-reconnect-storm "The First Wave Establishes Every Session" (osvbng #785) |
| YCLI-10 | Completion and help never cost the CP more than a bounded read: a list's keys are offered only up to a stated count, read with that limit, and a keypress never reads a list whole | Brandon, 2026-12-19; ADR 0121 point 8 | open | - |
| YCLI-11 | No CLI command starts a user plane show that pauses forwarding without saying so and being confirmed (a dataplane's `show runtime` stops its workers) | Brandon, 2026-12-19; osvbng CLAUDE.md, the load rig's rule | open | - |
| YCLI-12 | With tens of thousands of sessions up, a full show of the subscribers and a completion on their list move neither the CP's admission latency nor any session's traffic, measured on the scale rig | Brandon, 2026-12-19; tests/55-scale-mlx5 | open | - |

## Options the spec leaves open, and the choice

No standard governs a CLI's grammar; these are choices, each Brandon's.

1. **Grammar style.** (a) Verb first, the path as tokens: `set
   network-instances network-instance default ... mtu 1400`, `delete
   ...` (Clixon, Junos). (b) The node names as commands with `no` for
   deletion (yangcli-pro, IOS). Recommendation: (a). Our verbs are
   already `set` and `delete` and map one to one onto Edit and Delete,
   so the token form is the same command with the path spelled
   differently, and YCLI-6 costs nothing: a first argument that starts
   with `/` is a path, anything else is tokens.
2. **`config` and `state` containers.** Our modules follow the
   OpenConfig shape, every node's leaves under `config`. Spelling it
   is noise (`interface ci-lo-1 config mtu 1400`). Recommendation: the
   grammar elides `config` when writing and `state` when showing, as
   the `show` tables already print state leaves without it. Needs the
   ambiguity test of YCLI-8, since a node could have a child and a
   config leaf of one name.
3. **One-shot, a shell, or both.** Today's one-shot form is what
   scripts and the suites use. A shell (`osvbng` with no arguments, or
   `osvbng configure` staying open) is where completion, `?` and a
   prompt showing the candidate live. Recommendation: both, the shell
   being the same commands read from a line editor, and shell
   completion for bash generated from the same grammar so one-shot use
   completes too.
4. **Edit modes** (`edit interfaces interface ci-lo-1`, then `set mtu
   1400`, `up`, `top`). Recommendation: not in the first cut. It is
   the largest piece of shell state and nothing is blocked without it.
5. **Leaf-list semantics** (YCLI-4). `set ... ipv4-address
   10.0.0.1/32` adds the entry; `delete ... ipv4-address 10.0.0.1/32`
   removes that entry; `delete ... ipv4-address` removes all. That is
   yangcli-pro's behaviour with our verbs. It needs the CP's Delete to
   take a leaf-list entry, which the path parser refuses today for a
   value with `/` in it: a change to the datastore's path handling,
   not only the CLI.
6. **Where the grammar lives.** In `internal/cli` over
   `internal/cp/config`'s schema, generated at start from the modules
   compiled in. No generated file to commit and no second schema.
7. **The line editor.** v0 used chzyer/readline. Not chosen here; a
   dependency to pick with the implementation.

## v0 behavior and audited defects

v0's shell is the precedent that operators of this product have had a
token grammar and completion. Its defect, for our purpose: the tree
was registered by hand, command by command, so the CLI knew every
feature and a new one needed CLI code. That is what ADR 0044 point 10
removed for `show`, and YCLI-2 keeps removed.

## Oracles and real equipment

- Clixon's autocli is open source and runs against any YANG; it can
  be given our modules to see what its generated grammar makes of the
  `config`/`state` shape and of our leaf-lists. Not done for this
  note.
- yangcli-pro and yangcli (yuma123, in Debian) are NETCONF clients and
  our CP speaks NETCONF (ADR 0061): either can be pointed at a lab CP
  as a comparison of what a generic rendered CLI gives an operator of
  this model today, with no work on our side. Not done for this note,
  and worth an hour before the grammar is fixed.

## No-lock-in and resilience answers

- A second access protocol, a second transport: untouched. The grammar
  is the schema's, so their modules render as the others do.
- A non-VPP user plane: untouched, the CLI speaks to the CP.
- Policy: none is decided in the CLI. What a commit may do stays the
  CP's verifiers'.
- Resilience: the CLI holds no state the CP does not; a CP failover
  drops a candidate as it does today (GL-15), which the shell has to
  say plainly when it happens.

## Exit

Brandon's answers to options 1 to 5, then the ADR and the design, then
code. YCLI-4's datastore half (deleting one leaf-list entry) and
YCLI-7 are defects with or without a new grammar and can land first.

Answered 2026-12-19 (ADR 0121): verb first; `config` and `state`
elided; one-shot and a shell; edit modes in the first version, against
this note's recommendation to leave them for later; a leaf-list edited
an entry at a time; the two defects fixed first.

## What a show costs, to be measured before the grammar (2026-12-19)

Brandon's requirement after the ADR: a show that prints tens of
thousands of subscribers must not slow the CLI, and above all never
the CP or a user plane. Read so far, and not measured: `show` makes
one Get of the whole list and lays it out (internal/cli/show.go has
no page, limit or stream); OS-35 says a state provider is never called
under a lock a packet path waits on, which is the rule and not yet a
measurement at this size; a user plane's own shows are relayed as the
dataplane answers them, and some of VPP's stop its workers while they
run. The new grammar makes it worse if it is careless: ADR 0121 point
8 reads the datastore on Tab, which on the subscriber list is the
whole list a keypress. YCLI-9 to YCLI-12 are the requirements; the
first work is YCLI-12's measurement on today's CLI, since the cost may
already be there.

Measured 2026-12-19 (design/cli-grammar.md has the tables): 0.63 s and
0.43 CPU-seconds at 4,000 rows on the dev box, with no effect on a
reconnect wave; on hardware 12.5 s, 20 CPU-seconds, 9.4 MB and about
480 MiB of resident memory a show at 50,000 IPoE rows, worse than
linear in the rows. The cost is in today's CLI, so YCLI-9 is work to
do whatever the grammar, and YCLI-12 stays open until the bounded show
is read at that size with a wave running.
