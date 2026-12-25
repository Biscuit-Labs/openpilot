# Self-hosted GitHub Actions runners

Runs this repository's Linux CI jobs on your own Docker server. A small dispatcher keeps a pool of runner containers;
each container takes one job and is then removed, so every job starts clean.

## Set up

1. In GitHub, **Settings > Actions > General**, require approval for **all external contributors**. The repository is
   public and a fork's pull request can edit the workflow files, so this setting, not the workflow, is what keeps
   strangers' code off the server. Read workflow changes before approving a run.
2. `tools/ci/runner/deploy.sh [root@192.168.2.250] [/mnt/nvme/docker/containers/openpilot-ci]`
3. Create a fine-grained personal access token for this repository only, with **Administration: read and write**. Save
   it as the single line of `secrets/github_token` in the server folder. The dispatcher picks it up within a minute.
4. When the runners show as idle under **Settings > Actions > Runners**, add the repository variable `CI_LOCAL_X64` = `1`
   (**Settings > Secrets and variables > Actions > Variables**). Delete it to go back to GitHub's machines. While it is
   set and the server is off, jobs wait in the queue.

## Settings

`.env` in the server folder; run `deploy.sh` again after a change.

| Name | Default | Meaning |
| --- | --- | --- |
| `X64_RUNNERS` | 8 | x64 jobs at once; 12 with 10g each suits the R430 |
| `X64_CORES` | 4 | physical cores per x64 job; each is 2 vCPUs |
| `ARM64_RUNNERS` | 0 | emulated arm64 jobs at once, 4 physical cores each |
| `RUNNER_MEMORY` | 14g | memory limit per job |
| `RUNNER_DISK` | 40G | disk limit per job |

Every runner has CPUs 0-3, which some tests pin themselves to, plus cores of its own. The second threads of those four
cores stay unassigned, and runners yield the CPU to the server's other containers. When the runners ask for
more cores than there are, they share them. Keep `X64_RUNNERS` x `RUNNER_MEMORY` below the server's free memory.

Emulated arm64 is slow: on the R430, `build release` spent 296 s in a step limited to 60 s, so keep that job on GitHub.

## Isolation

- Job containers are unprivileged and have no Docker socket, server folders or GitHub token.
- Firewall rules on their network drop traffic to the LAN, the server, other containers and the tailnet; only the public
  internet is reachable. The dispatcher checks the rules on every pass and starts nothing if it cannot confirm them.
- The dispatcher holds the token and the Docker socket, and never runs repository code.

## Upkeep

GitHub stops accepting runner versions that are too old. Every month or so, update `RUNNER_VERSION` and both checksums in
`Dockerfile` from the [releases page](https://github.com/actions/runner/releases) and run `deploy.sh`.
`docker compose logs -f` in the server folder shows what the dispatcher is doing.
