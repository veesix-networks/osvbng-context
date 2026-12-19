# ADR 0121 - The CLI's grammar is rendered from the YANG model: verb first, a shell with edit modes, the path form kept

- Status: Accepted (2026-12-19, Brandon through the question tool on research/yang-rendered-cli.md: five recommendations taken, edit modes moved into the first version)
- Date: 2026-12-19
- Deciders: Brandon

## Context

The osvbng CLI is a thin client of the CP (ADR 0019, ADR 0044 point
10). It carries the CP's YANG modules and uses them to lay out `show`
and to type a leaf's value, and it takes a configuration change as a
datastore path and a value: `osvbng set
'/network-instances/network-instance[name=default]/interfaces/interface[id=ci-lo-1]/config/mtu'
1400`. The grammar is not generated; the operator types the path,
quoted for the shell.

v0 had an interactive shell with a token grammar and completion,
registered by hand a command at a time. The rewrite kept the
transaction model and dropped the shell, and no decision recorded
that. The first run of tests/70-reconfiguration, a lab driven from the
CLI one commit at a time, met the cost in ten commits: a leaf-list
takes no bare value, one entry of a leaf-list cannot be removed, and
every path needs quoting (research/yang-rendered-cli.md).

Clixon's autocli, TNSR and yangcli-pro all render a CLI from YANG over
the device's own transactional interface. That is the shape here too:
the CLI already has the schema and the transaction RPCs, and lacks
only the generated grammar and a shell.

## Decision

**The CLI's command grammar is generated from the YANG modules built
into the binary. It stays a frontend of the one datastore: every
command is an RPC the CP already has, and the CLI computes and keeps
nothing the CP does not (YCLI-1, YCLI-2).**

1. **Verb first, the path as tokens.** `set network-instances
   network-instance default interfaces interface ci-lo-1 mtu 1400`,
   `delete ...`, `show ...`. A container and a list are keywords, a
   list entry is named by its key values in key order after the
   list's keyword, a leaf is a keyword and a value. The verbs are the
   ones the CLI has, and map onto Edit, Delete and Get as they do
   today (YCLI-3).
2. **The path form keeps working.** An argument that begins with `/`
   is a datastore path, read as today; anything else is tokens.
   Scripts, the suites and the documentation's examples are not
   broken, and the two forms name the same node (YCLI-6).
3. **`config` and `state` are not typed.** The modules follow the
   OpenConfig shape; the grammar writes into a node's `config` and
   shows from its `state` without the operator spelling either. A test
   over every built-in module fails the build when that leaves two
   commands of one name at a node (YCLI-8).
4. **One-shot and a shell.** Every command stays a one-shot invocation
   for scripts and the suites. `osvbng` with no command opens a shell
   that reads the same commands from a line editor, with completion
   on Tab, `?` for what may come next with the node's description,
   type and range, and a prompt that says when a candidate is open.
   Completion for bash is generated from the same grammar, so one-shot
   use completes too (YCLI-5).
5. **Edit modes, in the first version.** `edit <path>` steps into a
   container or a list entry; `set`, `delete` and `show` are then
   relative to it, the prompt shows the place, and `up` and `top`
   leave it. The place is the shell's own and is nothing to the CP:
   every command it sends carries the full path.
6. **A leaf-list is edited an entry at a time.** `set ... ipv4-address
   10.0.0.1/32` adds that entry, `delete ... ipv4-address 10.0.0.1/32`
   removes it, `delete ... ipv4-address` removes them all. The CP's
   datastore takes a leaf-list entry in a path for it, in both the
   token and the path form (YCLI-4).
7. **Two defects are fixed first, whatever the grammar.** One entry of
   a leaf-list cannot be deleted today (the path parser refuses a
   value with a `/` in it), and a commit with no changes makes a
   generation (YCLI-7). Both are the CP's and land before the grammar.
8. **Completion reads the datastore for what only it knows.** Node
   names and the values of a boolean, an enumeration and an
   identityref come from the schema; a list's existing keys and a
   leafref's targets are a Get, made when Tab is pressed and never
   kept.

## Consequences

- A new YANG module's nodes are commands with no CLI code, as its
  lists are already tables in `show`.
- The shell brings a line editor into the CLI binary, the first
  dependency it takes for interaction; which one is the design's to
  choose.
- The grammar becomes something a YANG change can break: two nodes
  that collapse to one command once `config` is elided. The build
  finds it (point 3), and a module author may have to rename.
- Edit modes are shell state that every command path has to respect.
  Taking them in the first version means more is built and tested
  before any of it ships.
- NETCONF and gNMI are untouched. An operator who prefers a generic
  rendered client (yangcli, any gNMI tool) keeps that choice.
- The CLI's help is only as good as the modules' `description`
  statements, which now reach operators directly.

## Alternatives considered

- **Node names as commands with `no` for deletion** (yangcli-pro,
  IOS): a second grammar beside the `set` and `delete` the CLI has,
  and scripts written for one do not read as the other.
- **Spell `config` and `state`:** nothing can be ambiguous, and every
  line carries a word that tells the operator nothing.
- **A shell only, or one-shot only:** the first breaks every existing
  use; the second has nowhere for `?` in context or a prompt that
  shows an open candidate.
- **`set` replaces a leaf-list:** simpler in the datastore, and
  removing one address still means retyping the others.
- **Ship a generic client instead** (yangcli against the CP's NETCONF
  listener): no work, and worth pointing at a lab as a comparison,
  but its grammar is not ours to shape and it knows none of the CLI's
  views or actions.

## Amendment (2026-12-19, Brandon, the same day): a show and a completion are bounded

Point 8 let completion read the datastore for a list's keys, and
nothing in this ADR bounded a show. Brandon: a show of tens of
thousands of subscribers must never slow the CP or a user plane, nor
the CLI. So: a show of a large list is paged or streamed and filtered
in the CP, never built whole to print its first screen (YCLI-9);
completion reads a list's keys with a limit and offers none above a
stated count (YCLI-10); a user plane show that pauses forwarding is
never started without saying so and a confirmation (YCLI-11); and the
cost is measured with tens of thousands of sessions up, on today's CLI
first (YCLI-12). The grammar is not built before that measurement.

## Amendment (2026-12-19, Brandon through the question tool): to show, a node keeps its word over a state leaf

Point 3 had the build fail on any two commands of one name at a node,
and the module renamed. The first run of that test over the built-in
modules found one: under a user plane, `dataplane` is a state leaf (the
dataplane's kind, a column of `show user-planes`, in the model since
1.0.0) and the container of the launch settings. Renaming either
breaks something outside the CLI: a state path collectors may read, or
every stored configuration and guide that sets workers or buffers.

So: when showing, a child container or list keeps its word and a
state leaf of the same name is not offered by words. It is still
printed in the entry's own show and read by its path. When writing
there is no such rule: two writable nodes of one name at a node fail
the build as point 3 says, since there a rename is the only honest
answer and nothing released depends on a name that does not exist yet.

## Amendment (2026-12-19, Brandon): every action of the model is a command

The CLI ran four actions, each registered by hand (`clear subscriber`,
`clear circuit`, `announce`, `nat reverse`); the rest took NETCONF or
the Action RPC. The guides' suites met it twice in a day: restarting a
dataplane with new launch settings and clearing an L2TP tunnel had no
command, and the pages said to use another interface. That is the
defect this ADR removed for configuration, left in place for actions.

So: `request <words> <action> [<input> <value>]... [-m text]` runs any
action the built-in modules declare, on the node the words name. The
words are walked as `show` walks them, since an action may sit under
state; the input is leaf and value pairs typed by the schema; `-m` is
the action's message where it has one; `?` lists a node's actions and
an action's input. A module's new action is a command with no CLI
code, and a test over every built-in action holds the rule. `request`
is the verb because an action asks the system to do something and
changes no configuration, and because the word is the one operators
of other systems already type for that. The four short verbs stay.

## Amendment (2026-12-19, Brandon): the grammar is not shortened; packs of aliases are

The words the grammar renders are long where the model is
(`network-instances network-instance default interfaces interface`),
and an engineer from another system finds them awful. Skipping a
container that holds one list was proposed and refused by Brandon: an
edited default grammar ends in workarounds. SR Linux was his example
of the other way: the operator defines aliases, and the system's own
commands stay what they are. He asked for them as installable packs
that operators can share. Decided through the question tool:

1. **A pack is a file of aliases, and an alias stands for words after
   a verb, never a command.** `alias interface {name} =
   network-instances network-instance default interfaces interface
   {name}`. SR Linux's alias is a whole command; a pack is somebody
   else's file, so here it can never be or hide a verb. It is replaced
   before the grammar reads the words, so everything after it is
   native and the CP never hears of it.
2. **Only the first word after the verb is an alias.** Further along,
   a word may be a list entry's key, which is anything.
3. **Packs are files beside the CLI**, the user's and the site's, read
   at every launch, so an installed pack is there the next time. Not
   in the CP's configuration: taste is not shared state.
4. **Install takes a local file** and checks it against the model.
   Sharing is the file, by whatever means people already share files;
   the CLI fetches nothing.
5. **Any number of packs are used together, and two that give one
   word are an error naming both**, at install and at load. Nothing
   picks a winner. Commands that take no words still run.

