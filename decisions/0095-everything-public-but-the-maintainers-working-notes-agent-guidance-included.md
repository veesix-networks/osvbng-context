# ADR 0095 - Everything is public but the maintainers' working notes, the agent guidance included

- Status: Accepted, point 2 amended by 0122 (the queue and the handover
  are the tracker's; osvbng-internal keeps the test environment only)
- Date: 2026-12-07
- Deciders: Brandon

## Context

ADR 0094 publishes the code and the design memory. Preparing the
trees turned up three kinds of content that a public reader either
cannot use or should not have:

- The agent guidance: the CLAUDE.md files and the skills under
  `.claude/skills`. Some public-repository policies forbid committed
  agent configuration and published decision records; the policy of
  the machine the work was prepared on says so for every repository.
- The maintainers' working notes: `handoff.md` (2,250 lines of session
  state, run ids, log paths) and `todo.md`.
- The Veesix test environment: host addresses, hypervisor and runner
  names, logins and home paths, in test-hosts.md, research notes, one
  ADR, CLAUDE.md and the hardware scripts.

A sweep of all three trees found no credentials: the passwords in the
lab fixtures are the suites' own (`test`, `secret`, `testing123`), the
one private key is the test CA of tests/25-http-aaa, and the email
addresses are the IETF authors' in the standard YANG modules.

## Decision

**Everything is public, the agent guidance and the decision records
included, so anyone can contribute with an agent the way the
maintainers do; only the maintainers' working notes and the test
environment's details stay private.**

1. **Public.** The code, the design memory (ADRs, design docs,
   research notes), the CLAUDE.md files and the skills. For osvbng
   this outweighs the general policy against committed agent
   configuration and public decision records: the project is built in
   the open with an agent, and contributors get the same rules it
   works by.
2. **Private.** `handoff.md`, `todo.md` and the test environment as it
   really is (addresses, logins, hypervisor, the hosts' state) move to
   a private repository, `osvbng-internal`, cloned beside the others.
   The public CLAUDE.md sends a session there first when it exists.
3. **Hosts by role.** The public trees name the test hosts by role
   (the dev box, the mlx5 host, the X520 host) with their hardware,
   NICs, cabling and runner labels, and no address, hypervisor name,
   login or home path. The hardware scripts take a host's address from
   the environment.
4. **Contributors.** CONTRIBUTING.md says plainly that the Veesix
   environment is not reachable from outside, and how to work without
   it: the hosted PR gate, the compose rig, and the lab suites on any
   Linux host with Docker and containerlab.
5. **Kept as written.** References to the private repositories'
   issues and pull requests ("vbng #634"), explained once in the
   context README, and the maintainer's name in decisions.

## Consequences

- A contributor's agent reads the same rules and design memory a
  maintainer's does; only the session state differs.
- Every session ends with its handover in osvbng-internal, not in a
  public pull request.
- A future note that needs a host's address writes it in
  osvbng-internal's test-hosts.md and the role in public.

## Alternatives considered

- **Code public, design memory and agent guidance private:** meets
  the general policy, but contributors would work without the
  decisions and rules the code follows.
- **The working notes published as they are:** 2,000 lines of one
  team's session state, with the test environment's addresses in
  them.
- **The working notes in an untracked local folder:** one machine, no
  history, no backup.
