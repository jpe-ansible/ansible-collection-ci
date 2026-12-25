# openhands

The OpenHands role. It creates the service user and the state directory,
installs Agent Canvas with its runtimes, and runs the Canvas launcher as a
systemd unit. It depends on the shared `docker_engine` role, which installs
Docker. `openhands_service_enabled` stays `false` by default: the launcher unit
installs but stays disabled and stopped, and no service secret is read or
generated until a deployment turns the flag on.

## What runs

Agent Canvas is the npm package `@openhands/agent-canvas`, pinned in
`defaults/main.yml` and installed through the site's npm cache under
`openhands_canvas_dir`. The unit `openhands-canvas.service` runs its launcher
as one process under `openhands_user`, with the Node.js runtime under
`openhands_node_dir`:

- the Canvas web UI,
- the agent server,
- the automation server, in local agent-server mode: automation runs dispatch
  to the agent server on the same host,
- the ingress that serves them.

All of these share one port, `openhands_canvas_port`, which defaults to the
published web port `openhands_port` (443, plain HTTP behind the proxy). The
unit holds only `CAP_NET_BIND_SERVICE` to bind it. The
launcher starts with `--public`, which requires a backend key. The unit
restarts on failure and starts at boot. When enabled, the role waits for the
port and checks that the root path answers with a 2xx, a 3xx or a 401. The
probe never sends the key.

`openhands_canvas_version` pins all three services. The launcher runs the agent
server and the automation server through `uvx` at the versions and dependency
constraints its own release declares. Agent conversations use Docker with the
image `openhands_conversation_image` and the configured memory, CPU and process
limits. The converge adds one layer to that image: the system configuration of
uv and pip, and a variable for uv, so neither takes a release younger than seven
days. The launcher unit sets all of them.
The role reads the PyPI cache addresses from two names its caller must provide:
`package_cache_pypi_url` and `package_cache_pypi_index_url`.

## Keys

Three key values reach the launcher. None is written to a unit file or an
environment file:

- `openhands_backend_key_file` names a root-only file holding the backend key
  that `--public` requires. The launcher key agent renders the file (see Key
  delivery). The input check requires the variable when the service is
  enabled.
- `secret-key` and `automation-kv-secret` under `openhands_secrets_dir` are
  generated on the first enable and kept after that. The launcher reads them as
  `OH_SECRET_KEY`, which encrypts stored settings, and `AUTOMATION_KV_SECRET`.

The unit loads all three files with systemd `LoadCredential=` while the service
is enabled. Its `ExecStart` wrapper exports each value into the launcher's
environment and exits if any file is empty.

## Key delivery

A per-host OpenBao Agent, `openhands-secrets-agent.service`, renders the two
launcher key files. It logs in with the OpenHands AppRole, whose secret-zero
the converge environment supplies, and reads one KV path:

- `secret/data/apps/openhands`, field `openhands_backend_api_key`, rendered to
  `openhands_backend_key_file`;
- the same path, field `openhands_llm_router_key`, rendered to
  `openhands_router_key_file`.

Both files are root-owned, mode 0600, in a root-owned directory of mode 0700. A
missing field fails the render, so no empty key file is written for it. When a
render changes a file, the agent restarts the launcher if it is running; the
launcher reads its keys only at start.

The agent is installed and started only while the service is enabled, and the
launcher starts after it. Turning the service off does not stop the agent.

## The agents' LLM

The LLM profile is set in Canvas under Settings > LLM, or through the backend
API. It uses:

- model `litellm_proxy/<openhands_router_model>`, the LiteLLM router role alias,
- base URL `openhands_router_base_url`,
- the API key from the root-only file named by `openhands_router_key_file`.

The input check requires `openhands_router_key_file` when the service is
enabled. No unit reads that file.

## Variables

- `openhands_canvas_port`: the launcher's port, `openhands_port` by default.
- `openhands_backend_key_file`: the root-only backend key file, `""` by default.
- `openhands_router_key_file`: the root-only router key file, `""` by default.
- `openhands_router_base_url` and `openhands_router_model`: the router endpoint
  and model alias the LLM profile uses.
- `openhands_secrets_dir`: the root-only directory of the generated secrets.

## CI-fix automations

With `openhands_ci_fix_enabled: true` and the service enabled, the role creates
or updates two event automations, `ci-fix-public` and `ci-fix-private`, through
the automation service API. `openhands_ci_fix_event_automations_enabled: false` leaves both out and
loads only the scheduled automations. A create the service refuses fails the run with the service's own reason. They react to failed `CI Gate` runs on pull
requests (`openhands_ci_fix_gate_workflows`) from event source
`openhands_ci_fix_event_source`, and they are created disabled. Their prompt text
is read on the controller from the catalog file `openhands_ci_fix_prompt_file`.

The converge environment supplies `OPENHANDS_CI_FIX_CONFIG`, a JSON object with
`owners` (repository owners), `profile_public` and `profile_private` (agent
profile names). When the variable is empty or not a JSON object, the role skips
this part and says why.

The role lists the agent profiles through the agent server API on the host and
resolves both names to their ids. It reports which profiles it found. A
missing profile stops the run, with its name, before any automation write.
With `openhands_ci_fix_profiles_create: true` (default `false`), the role
instead creates each missing profile. It saves an LLM profile of the same name
first, on model `litellm_proxy/<route>` with `openhands_router_base_url` and the
key from `openhands_router_key_file`. The profile condenses the
history above 110,000 tokens, and the one of the Vikunja task automation also takes the settings in
`openhands_vikunja_task_llm`, by default a limit of 6,000 tokens on the thinking of one answer. Then it saves an
agent profile that references it. The config then also needs `route_public` and `route_private`,
the router model aliases for the two profiles.

The same load also creates each entry of `openhands_scheduled_automations` as a
cron automation (UTC) on the agent profile its `profile` key names. The default
entry, `repo-fit-audit`, runs Monday 05:23 UTC. It audits one public repository
of the configured owners per week, read-only, and ends with its findings. Each
prompt is read on the controller from the prompt catalog at the floating major
reference `openhands_prompt_catalog_ref`; the role appends the
owners as its last line.

Automations match by name. Only the prompt, profile, timeout, tags and trigger
are managed, so switching an automation on by hand survives later converges.
Check mode prints the profile report and the plan and writes nothing; a profile
it would create shows as `to-create:<name>` in the plan.

## Vikunja task automation

With `openhands_vikunja_task_enabled`, the same load adds one event automation for each
repository in `openhands_vikunja_task_repo_allowlist`, `vikunja-task-to-pr-<owner>-<name>`. Each runs the
catalog prompt `automation/openhands-vikunja-ticket-to-pr.md` on new Vikunja comments from the
`vikunja` event source. Every dispatch comment starts its own run, so a task can run again, and
the filter admits only comments that `openhands_vikunja_task_dispatcher` begins with the dispatch line, on tasks
in `openhands_vikunja_task_project_id` that carry the `openhands` label. The line after the dispatch line must
start the plan, and the plan's `repo:` line picks the automation: a dispatch without a plan, or for a repository
that is not on the list, starts no run.
A run may take `openhands_vikunja_task_timeout` seconds, 60 minutes by default; every other automation
declares 30.

The key agent renders one more root-only file: the webhook signing secret
(`openhands_webhook_secret`). Vikunja signs the project webhook with that same
secret. The converge stores three agent-server secrets (`LLM_ROUTER_URL`,
`LLM_ROUTER_KEY`, `OPENHANDS_REPO_ALLOWLIST`) and saves each agent profile's
`secret_refs`: the profile of each approved repository sees those three and the GitHub token of
that repository, and every other profile sees none. A run reaches Vikunja only through the tracker clerk on the
router, with the OpenHands router key. It opens pull requests with
`GITHUB_TOKEN_<OWNER>_<NAME>`, a GitHub App installation token for that one repository, which the key
agent refreshes. The store must hold the token set `openhands-pilot-<owner>-<name>` for every repository
on the list.

## State

`openhands_state_dir` is both the state directory and the home of the
`openhands_user` service user. The role creates it with mode `0750`, owned by
that user, who is a member of the `docker` group so it can start conversation
containers. The launcher keeps its settings under `~/.openhands`, which is that
directory.

The role generates each generated secret only when its file is absent and
preserves existing values.

On every converge the role stops, disables and removes the retired
`openhands-agent-server` and `openhands-automation` units, their venv, the
shared environment file from earlier revisions, and the `session-api-key` and
`automation-local-api-key` secret files.

The install writes the uv configuration the service user reads into
`.config/uv/uv.toml` under that state directory; it points uv's default
index at the site's PyPI cache, so the launcher's `uvx` calls fetch through
the cache too.

## Installation

Program files live under `openhands_install_dir`: the Node.js runtime, the
Canvas npm tree and the uv venv. `uv` and `uvx` are exposed on the default PATH
for the service user.

Included via the `Deploy OpenHands` play in `playbooks/site.yml`, in the
site's isolated-failure shape. Converge just this role:

```sh
ansible-playbook playbooks/site.yml --tags openhands --diff
```

## Usage

Override the defaults in `defaults/main.yml` through inventory group
variables.

## One-off dispatch

`openhands_automation_dispatch` lists automation names the converge runs once, after the load, through
`POST /v1/{id}/dispatch`. The converge reports each named automation (name, id, enabled, state, trigger),
waits up to `openhands_automation_dispatch_timeout` seconds for each run to end, reports its status,
conversation and error, and fails unless the run is `COMPLETED`. Pass it with `-e` for a one-off run;
the default is empty.
