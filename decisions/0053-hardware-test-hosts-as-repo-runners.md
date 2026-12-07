# ADR 0053 - The hardware test hosts are self-hosted runners of osvbng alone, run by the hw label and nightly, building on the host

- Status: Accepted (2026-11-10, Brandon, three questions put with
  recommendations; every recommendation taken); amended by 0063
  (2026-11-24: the dev box joins the runners under `osvbng-lab` for the
  nightly of every suite, and `make vpp-perf` runs on the hardware
  hosts on a release tag, not per plugin PR); amended for the
  published repositories by 0094
- Date: 2026-11-10
- Deciders: Brandon

## Context

ADR 0024 point 6 puts the lab suites on self-hosted runners "on our
box", the build host. That box cannot prove anything about real NICs:
its X710 has no module and no SR-IOV, and the vfio path, VFs, NUMA and
line rate are exactly what issue #344 and the bandwidth work need.
Two hardware hosts now exist (design/test-hosts.md): the X520 host,
bare metal with an X520 DAC loop and 63 VFs per port, and the mlx5 host's
the mlx5 host with a ConnectX-5 and two NUMA nodes. Without runners a
hardware suite runs only when someone remembers to run it by hand.

Constraints found while setting them up (issue #361):

- The org's existing self-hosted runners (v0's `osvbng-metal`) sit in
  the Default runner group, which admits public repositories; osvbng
  is public, so a host there could run a stranger's PR.
- Self-hosted runners spend no Actions minutes, so the CLAUDE.md
  minutes policy does not bind them; it binds hosted jobs only.
- The org is on the Free plan, which offers no required reviewers for
  environments on a private repository.
- `context/` and `vpp/` are private repositories the workflow's token
  cannot read.

## Decision

**Each hardware host is one self-hosted runner registered to the
osvbng repository alone**, never to the org, labelled `osvbng-hw` plus its
NIC (`hw-x520`, `hw-mlx5`) and `numa2`, running as an unprivileged
`ghrunner` user with passwordless sudo (the suites run containerlab
and tcpdump under sudo, as on the build host). The host baseline and
the registration are tests/hw/host-setup.sh and
tests/hw/runner-setup.sh, idempotent and pinned to the build host's
docker and containerlab.

**`.github/workflows/hw.yml` runs the hardware suites three ways**: a
PR when the `hw` label is added and on each push while it carries it;
nightly on main; and workflow_dispatch for named suites on a named
host. The label is the approval: only a writer can add it, and the
Free plan leaves no environment gate on a private repo. Nothing
hosted runs, so the job costs no minutes.

**Each run builds on its host from the checked-out commit**: `make
vpp-build` (incremental, the build volumes persist on the host),
`tests/build-images.sh`, then `make lab` per suite, logs uploaded.
No registry and no image hand-off: what a run tests is exactly the
commit it names. The private submodules are fetched with one
read-only deploy key per repository per host.

This amends ADR 0024 point 6: the per-PR tier on the build host stays
as it is; hardware suites gate a merge only when the PR carries `hw`.

## Consequences

- A hardware suite (#344 first) is a CI job from its first commit,
  and a regression on vfio, VFs or NUMA shows up by the next morning.
- The first build on a host takes the full VPP build; later runs are
  incremental. Each host runs one job at a time, so concurrent
  labelled PRs queue.
- Adding a host is host-setup.sh, runner-setup.sh with its NIC label,
  and two deploy keys; a row in design/test-hosts.md.
- A host down or offline leaves its jobs queued, never green; the
  nightly shows it.
- An org upgrade that adds required reviewers can put an environment
  back in front of the PR job without changing the shape.

## Alternatives considered

- **Join the org's runner pool:** the Default group admits public
  repositories; a dedicated private group is one more thing to keep
  restricted for no current second consumer.
- **Every PR on hardware:** slow merges, and two hosts would serialise
  every PR for suites that most changes do not touch.
- **Nightly only:** hardware never gates a merge that needs it.
- **Images from the build host through a registry:** a second moving
  part and a run that tests a build other than its own commit.
- **A personal access token for the submodules:** broader than read
  access to two repositories and tied to one person.

## Amendment (2026-11-27): no job on a GitHub-hosted runner, the PR gate on the dev box

The PR gate stayed on a GitHub-hosted runner when the suites moved to
ours, as "a thin smoke gate". It did not stay thin: in November 2026
osvbng's ci.yml ran 176 times for about 1,600 minutes, 7 to 11 minutes
a PR with pin bumps included, and osvbng-context and osvbng-vpp added
about 180 more, against the org's free allowance. Brandon, 2026-11-27:
no job of ours runs on a free hosted runner.

1. **Every workflow in osvbng, osvbng-context and osvbng-vpp names a
   self-hosted runner.** osvbng's `make ci` fails on a `runs-on` that
   does not (`runner-check`).
2. **The PR gate's runner is `osvbng-ci` on the dev box, one registered
   per repository** (`tests/hw/runner-setup.sh osvbng-ci <repo>`:
   one runner per repository,
   under the `ghrunner` user beside the `osvbng-lab` runner). A runner
   takes one job at a time, so a repo's PRs queue; a separate runner
   from the nightly's, so they do not queue behind a nightly, at the
   price of the box carrying both at once.
3. **Still never an org runner**, as the decision has it: the org's
   Default group admits public repositories.
4. **A repository leaves this runner before it is published** (ADR
   0085 point 4).
   A self-hosted runner on a public repository runs strangers' code,
   and hosted minutes are free for a public repository.

Cost, stated: PR code runs on the dev box as a user with sudo there,
as the nightly's and hw.yml's already does. The repositories are
private and only writers open PRs. A PR gate with the dev box down
queues and never goes green; `gh api repos/veesix-networks/<repo>/
actions/runners` shows the runner offline.
