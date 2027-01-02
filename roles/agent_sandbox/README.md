# agent_sandbox

Egress boundary for autonomous agent containers
([dryvist/nix-agent-sandbox](https://github.com/dryvist/nix-agent-sandbox))
on the `agent_sandbox_host` inventory group (`docker_vms` members carrying the
`agent-sandbox` tag):

- `agents` docker network with `internal: true` — members have **no route
  out**; Docker itself enforces the default-deny.
- A squid CONNECT proxy (`agent-squid`, alias `proxy:3128` on that network)
  is the sole dual-homed member; its domain allowlist is the only egress
  policy. The static list is managed by Ansible; the separate operator list at
  `/etc/agent-sandbox-allowlist/operator.txt` survives converges and is
  reloaded by Squid when an operator changes it.
- A host nftables table (`agent_sandbox`, chain `DOCKER-USER`) drops every
  forwarded packet that leaves the agents bridge except traffic to the proxy,
  allows the published Web port only from inventoried Traefik addresses, and
  denies other forwarding into the bridge. The proxy egress bridge permits
  HTTPS; Squid's static and operator domain lists select destinations. Docker
  allocates container addresses.
- `/var/lib/docker` sits on the guest's dedicated data disk.
- The always-on ZCode Web/Server container uses the published multi-architecture
  image digest, runs as uid 1000 with a read-only root filesystem, and stores
  Web state and workspaces on persistent host directories. Its service
  credentials are supplied separately in a root-owned file readable by a
  dedicated secret group; this role only mounts that file read-only.

Ephemeral agent CLI containers are **not** managed by Ansible: the
nix-agent-sandbox `agent run --host <docker-host>` launcher spawns them with
plain `docker run --network agents` — no Ansible run per task. The persistent
ZCode Web service below is managed by this role.

## Installation

Included via the `Deploy agent sandbox egress boundary` play in
`playbooks/site.yml` (hosts: `agent_sandbox_host`). Converge just this role:

```sh
ansible-playbook playbooks/site.yml --tags agent_sandbox --diff
```

Before the docker compose task recreates containers, the role pulls the
compose project's images in its own bounded task
(`agent_sandbox_image_pull_timeout`, 900 seconds by default) so an image tag
moving to a new build cannot consume the compose task's 240-second
`task_timeout`.

The calling play must provide `package_cache_pypi_url`,
`package_cache_pypi_index_url` and `ai_telemetry_labels` (a mapping of start
labels), which the role reads for the PyPI cache endpoints and the
dispatcher's telemetry resource attributes.

## Usage

From a workstation with the nix-agent-sandbox CLI. The variables a
`--profile` names are read from the caller's environment; `--repo` uses
`GH_TOKEN`, or the token `$AGENT_GH_TOKEN_CMD owner/name` prints:

```sh
AGENT_GH_TOKEN_CMD=./mint-repo-token \
  agent run --host <docker-host-fqdn> --profile dev \
  --repo dryvist/some-repo "task prompt"
```

The launcher attaches the container to `agents` and points
`HTTP(S)_PROXY` at `http://proxy:3128`; everything not on the allowlist is
denied by squid, and everything else has no route at all.

The ZCode Web service uses the same `agents` network and proxy. It binds port
443 on the address supplied by the dynamic inventory and accepts forwarded
Web traffic only from `traefik_group`. The SSO-gated `zcode` ingress row is
owned by OpenTofu's ingress table, which also supplies Traefik and DNS.

## Allowlist maintenance

`agent_sandbox_egress_domains` mirrors nix-agent-sandbox `lib.egressDomains`
(the source of truth). Regenerate after upstream changes:

```sh
nix eval "github:dryvist/nix-agent-sandbox?ref=vN#lib.egressDomains" --json
```

The host dispatcher completes host-side setup before creating an agent
container. The router endpoint and the role-configured OpenBao FQDN are in the
static Squid allowlist; the operator list cannot add or remove OpenBao.

The ZCode service mounts its credential file read-only. This role manages and
validates the mount boundary; credential values remain outside the repository.

## Public mirror and docs mount

Set `agent_sandbox_mirror_docs_enabled` to enable the public mirror inputs and
docs checkout. `agent_sandbox_git_mirror_url` must name the HTTPS `/public`
tree; the role checks out `dryvist/docs` from that endpoint, copies it to
`agent_sandbox_docs_checkout_path` (default `/srv/agent-docs`), and mounts that
directory read-only at `agent_sandbox_docs_container_path` (default `/docs`).
The `GIT_MIRROR_URL` and `AGENT_DOCS_HOST_PATH` dispatcher environment values
are available to ephemeral container launchers. The filtered checkout refreshes
four times daily from the mirror.

`agent_sandbox_docs_exclude_paths` defaults to:

- `observability/overview.mdx`
- `repositories.mdx`
- `.claude/skills/mintlify-docs-update/SKILL.md`

The required paths must remain in the exclusion list. The feature is off by
default and requires `agent_sandbox_git_mirror_url` when enabled.

| Variable | Default | Purpose |
| --- | --- | --- |
| `agent_sandbox_mirror_docs_enabled` | `false` | Enables mirror environment, the filtered docs copy, and its refresh timer. |
| `agent_sandbox_git_mirror_url` | inventory URL, else `https://github.com` | HTTPS public Git source; the docs feature needs the `/public` mirror. |
| `agent_sandbox_dispatch_vikunja_url` | `https://vikunja.<ingress domain>/api/v1` | Vikunja API base URL the dispatcher gives each job. |
| `agent_sandbox_dispatch_zammad_url` | `https://zammad.<ingress domain>/api/v1` | Zammad API base URL the dispatcher gives each job. |
| `agent_sandbox_docs_checkout_path` | `/srv/agent-docs` | Host path copied into the container read-only. |
| `agent_sandbox_docs_container_path` | `/docs` | Container path for the read-only docs mount. |
| `agent_sandbox_docs_branch` | `main` | Branch checked out from the mirrored docs repository. |
| `agent_sandbox_docs_exclude_paths` | Three paths above | Files removed from the filtered docs copy. |

## Host dispatcher

Ansible loads the sandbox and CI resolver defaults from `defaults/main/`.
Inventory and play variables override these defaults.

With `agent_sandbox_dispatch_access_enabled`, the role installs the dispatcher
(`agent-dispatch`) and its SSH entry point (`agent-dispatch-ssh`) from one
pinned nix-agent-sandbox commit, each checked against its SHA-256. It also
installs the task profiles baked into the pinned job image and a root-owned
profile with the job image, the OpenBao address, the router endpoint and the
results project. The `agent-dispatch` account accepts only keys listed in
`agent_sandbox_dispatch_authorized_keys`, each restricted to the forced
command. A terminal session (`ssh -t`, verb `tty`) gets a PTY; nothing else
does.

The operator allowlist has a separate SSH identity. Set
`agent_sandbox_allow_access_enabled` and provide its public key in
`agent_sandbox_allow_authorized_keys`; it does not use the dispatcher job key.
The workstation `agent-allow` command supports `add`, `rm`, and `ls`. Changes
replace the operator list atomically, reload Squid, and append a timestamped
state record under `agent_sandbox_allowlist_log_file`.

The restricted `agent-loop` account has its own SSH identity. Set
`agent_sandbox_loop_access_enabled`. It logs in with a key listed in
`agent_sandbox_loop_authorized_keys`, or with a certificate for a principal of
the account's own name, signed by a CA that the host's sshd trusts. Both accept only
trusted-local `qwen-code-local` job starts and job status reads.

Dispatcher jobs use `agent_sandbox_job_github_write: false` by default. They
select read credentials, commit local changes, and export a `git bundle`
to each run's `branch.bundle` alongside its redacted `log`. Status JSON
and the Vikunja result include both paths. The bundle contains `base..branch`,
including merge commits and their resolutions. Runs without changes produce a
full branch bundle. The result of a job with changes is its patch against the
default branch: `untrusted-job result <job-id> --output FILE` writes it, and the
caller publishes it.
Setting `agent_sandbox_job_github_write: true` enables the existing direct
publish path. `agent_sandbox_job_entrypoint` selects the installed job entrypoint
path; the role derives its read-only container mount target from the pinned image.
`agent_sandbox_opencode_context_tokens` (98304) and
`agent_sandbox_opencode_output_tokens` (8192) are exported to the dispatcher as
`AGENT_OPENCODE_CONTEXT_TOKENS` and `AGENT_OPENCODE_OUTPUT_TOKENS` and passed
into every job container; the pinned image renders them into the opencode-local
model limits.

The dispatcher checks each run every 300 seconds and ends it after three
checks with no progress. It ends any run at the 14400-second
`agent_sandbox_job_backstop_seconds` backstop, exported as
`AGENT_JOB_BACKSTOP_SECONDS`. The ZCode entrypoint guard ignores its
refresh-only status lines, checks output and workspace changes, and fails a run
that makes no first response within 300 seconds or no progress within
`agent_sandbox_zcode_refresh_stall_seconds` (2700 seconds). This guard
distinguishes refresh chatter from progress because dispatcher check-ins count
any new container logs as progress.

The dispatcher selects `sandbox-zcode-read` for read-only effective jobs and
`sandbox-zcode-write` for writable start jobs. Its OpenBao access pair lets it
issue each single-use per-job identity. The existing `zai` egress group
matches the exact-host list in the pinned upstream configuration.

A job authenticates its sandbox AppRole once — the SecretID is single-use — and
the in-job OpenBao Agent keeps that token renewed up to the `token_max_ttl`
declared for the per-job identities in `dryvist.secrets_management`
(`roles/openbao/defaults/main/07h-sandbox-agent-approles.yml`). That bound must
stay above the dispatcher backstop plus a margin, so raise it there before
raising the backstop; the contract in `tests/test_agent_sandbox_openbao_client.py`
checks the backstop against every token bound.

## Session-log shipping

Agent containers are `--rm`, so their CLI session logs would die with the
container. `agent run --host` bind-mounts each run's per-CLI session-log subdir
under `{{ agent_sandbox_spool_dir }}/<run-id>/{claude,codex,gemini}/`; this role
runs a **Cribl Edge container** (`agent-cribl-edge`) that tails the spool and
ships each run's session records to Splunk before teardown:

- Worker-level file inputs with a 4 MiB newline breaker for oversized records
  and per-CLI metadata — the same shape as the Mac Edge
  (`dryvist/nix-darwin` `hosts/common/cribl.nix`).
- codex/gemini run their pack pipeline (`codex_sessions` / `llm_normalize`,
  installed verbatim from the released `.crbl`s); claude ships raw to its
  per-CLI Stream input.
- Dispatcher launch events at `<spool>/<run-id>/launch/events.jsonl` are
  stamped `index=llm`, `sourcetype=agent:launch`, and sent to the same S2S
  input.
- Outputs are `tcpjson` with persistent queues; per-CLI sources use the
  HAProxy-fronted Stream ports in `agent_sandbox_cribl_ports`, while launch
  events and allowlist audit records use the shared S2S port from Tofu constants.

A daily `agent-sandbox-spool-prune.timer` drops whole runs older than
`agent_sandbox_spool_retention_days` (7). The launcher side (the bind mounts)
lives in `dryvist/nix-agent-sandbox`.

## Container-egress filter

`agent-sandbox.nft` is loaded by `agent-sandbox-nft.service` before the Docker
daemon starts and lives in its own table, so reloading it or restarting Docker
never touches any other rule. The chain hooks `forward` ahead of Docker's own
rules:

- established and related traffic is accepted;
- from the `agents` bridge: TCP to the proxy is accepted; everything else is
  logged (rate-limited) and dropped;
- the proxy egress bridge may send HTTPS requests to the Squid allowlist;
- the published ZCode Web port is accepted only from inventoried Traefik
  addresses after Docker's expected DNAT mapping;
- from `docker0` and any other `br-*` bridge except the proxy's egress bridge:
  dropped.

### Default-bridge proxy path

Set `agent_sandbox_default_bridge_proxy_enabled: true` to publish the Squid
port on the `docker0` IPv4 address from host facts (never `0.0.0.0`) and add
one nftables accept rule: TCP to that port from `docker0`, after Docker's
DNAT, out the proxy egress bridge. The `docker0` drop rule stays for all other
traffic. `agent_sandbox_extra_egress_domains` adds domains to the rendered
allowlist, deduplicated against `agent_sandbox_egress_domains`, in list order.

The converge asserts the table is loaded and probes a default-bridge container
for a route out. To verify host-side HTTPS reachability and exercise the
`agents`-bridge drop counter with a routed, disposable container, run the
opt-in probe after deployment:

```sh
ansible-playbook playbooks/site.yml \
  --tags agent_sandbox,agent_sandbox_probe
```

The probe does not alter the nftables rules. It attaches one throwaway test
container to both sandbox networks, routes one external packet through the
`agents` bridge, checks that the packet fails and the matching drop counter
increases, then removes the container.

## CI resolver

When `agent_sandbox_ci_resolver_enabled` is true, `ci-resolver.service` checks
failed CI runs and sends eligible fixes to the host dispatcher. An hourly timer
refreshes the workbook checkout, and a daily timer learns from completed fixes
and opens a workbook pull request. The feature is off by default and starts in
shadow mode.

| Variable | What it does |
| --- | --- |
| `agent_sandbox_ci_resolver_enabled` | Installs and starts the resolver when true; the default is false. |
| `agent_sandbox_ci_resolver_shadow` | Keeps the resolver in shadow mode when true; the default is true. |
| `agent_sandbox_ci_resolver_app_id` | Identifies the GitHub App used by the resolver. |
| `agent_sandbox_ci_resolver_github_mount` | Selects the OpenBao GitHub mount that issues tokens. |
| `agent_sandbox_ci_resolver_permission_set` | Selects the stored permission set requested for each token. |
| `agent_sandbox_ci_resolver_approle_dir` | Stores the resolver's dedicated AppRole files for its service account. |
| `agent_sandbox_ci_resolver_role_id` | Supplies the resolver AppRole role ID from the platform environment document. |
| `agent_sandbox_ci_resolver_secret_id` | Supplies the resolver AppRole secret ID from the platform environment document. |
| `agent_sandbox_ci_resolver_repos` | Lists failed-run repositories from AGENT_SANDBOX_CI_RESOLVER_REPOS, a JSON array of owner/name strings. |
| `agent_sandbox_ci_resolver_workbook_repository` | Names the workbook repository (owner/name), read from the environment. |
| `agent_sandbox_ci_resolver_max_attempts` | Limits attempts to resolve each failure. |
| `agent_sandbox_ci_resolver_model_tiers` | Lists the model stages in order: `t2` is the local model (default), `t2,t3` adds a hosted one. |
| `agent_sandbox_ci_resolver_vikunja_project` | Selects the Vikunja project that receives resolver results. |
| `agent_sandbox_ci_resolver_zammad_group` | Selects the Zammad group that receives resolver reports. |
