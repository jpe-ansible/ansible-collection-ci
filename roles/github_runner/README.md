# github_runner

Ephemeral GitHub Actions runner pools with organization or enterprise scope.
One systemd template unit per slot (`github-runner@N.service`), one container
per job (`docker run --rm`, `EPHEMERAL=true`), one OpenBao Agent per host
minting the registration tokens — Ansible never renders a GitHub token.

## Pools

A host can run four kinds of pool. All of them are declared per host or host
group, never per repository; the labels decide which jobs land where.

| Kind | Selector | Defaults | Labels | Docker socket |
| --- | --- | --- | --- | --- |
| Main | `github_runner_org`, `github_runner_replicas`, `github_runner_group` | — | common + `github_runner_labels_pool` | yes |
| Review | `github_runner_review_orgs` (list of `{org, replicas, group}`) | replicas 2, group `pr-agent` | common minus `self-hosted` + `review` | no |
| General extra-org | `github_runner_extra_orgs` (list of `{org, replicas, group}`) | replicas 1, group `Default` | as the main pool | yes |
| Heavy | `github_runner_heavy_pool_enabled` + `*_heavy_pool_*` | 1 replica, label `heavy` | common + heavy label instead of the pool label | yes |

- **Main** — the org-level pool. Its runner group must allow all repositories
  and public repositories; keep repository names out of the inventory.
- **Review** — a dedicated lane for AI-review jobs. The first
  `github_runner_review_slots` main-pool slots on a host can also carry the
  `review` label; per-org review pools are separate unit sets
  (`github-runner-review-<org>@.service`). Review slot
  `github_runner_repair_slot` also carries `repair`, for long AI repair jobs.
  Set it on one host only.
- **General extra-org** — general runners for OTHER organizations whose
  public repositories ask for `runs-on: self-hosted`, which the review pools
  cannot serve (restricted group, no `self-hosted` label). Each slot
  registers with the main pool's labels into that org's group. Unit set:
  `github-runner-general-<org>@.service`.
- **Heavy** — an opt-in per-host pool for oversized CI jobs.

The per-org pools (review and general extra-org) share one machinery:
`tasks/pools.yml` validates both lists (unique orgs, distinct from
`github_runner_org`), tags each entry with its `kind`, and
`tasks/deploy_pool.yml` / `tasks/reconcile_pool_units.yml` deploy and
reconcile every selected pool the same way. Only the labels, mounts, default
replicas and default runner group differ by kind. Every pool organization can
also mint from its own registration set by listing it in
`github_runner_register_owners`; every other pool uses the shared
`github_runner_review_token_path` with an `org_name` parameter.

## Operational gates

- `tasks/validate_pool_limits.yml` sums every pool's `--cpus`/`--memory`
  demand and fails the converge before anything is restarted when it would
  overcommit the host.
- `tasks/container_audit.yml` (tag `runner_container_audit`) reads back every
  container and asserts no review runner got the Docker socket or an added
  group, and no container named `seerr-*` runs here.
- `github_runner_replicas: 0` is the teardown state: units are stopped and
  deregistered, and the token agent is stopped last (a stop must still be
  able to deregister). A later run leaves the stopped agent alone.

## Docker volume pruning

The daily prune removes unused volumes that do not carry the
`com.docker.compose.project` label, including detached named volumes. Keep a
volume by attaching it to a container or applying that label; Compose project
volumes already carry it.

## Inputs

`github_runner_enterprise_name` selects enterprise registration for the main
pool. `github_runner_enterprise_token_path` names the OpenBao path for its
classic personal access token with the `manage_runners:enterprise` scope.
The agent reads the field named by
`github_runner_enterprise_token_field` from this path at runtime. An empty enterprise name
keeps organization registration through `github_runner_org` and the existing
token path. Per-organization pools retain organization registration.

The enterprise token reaches ARC only through its own `github_runner_arc_token_env_file`;
static runner containers continue to use the organization-scoped App token in
`github_runner_token_env_file` because they execute repository jobs.

A deployment sets both pool lists in its own inventory. `meta/argument_specs.yml`
describes every variable, and an empty value switches an optional part off: the
package caches, the inventory copy and the credentials of the end-to-end tests.
