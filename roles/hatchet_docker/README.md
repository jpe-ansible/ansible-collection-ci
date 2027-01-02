# Hatchet Docker role

Runs the Hatchet dashboard and a full engine+API replica on each Docker AI
guest (`docker_ai_group`). The control plane is highly available: at least two
replicas sit behind the Traefik ingress pools, all sharing one PostgreSQL
database for workflow state and the Postgres-backed message queue.

Deploys only the dashboard and engine. Existing orphan containers and data
remain in place for separate decommissioning.

## HA topology

| Layer | Provider | Failover |
| --- | --- | --- |
| Engine + API | one full replica per `docker_ai_group` member (`SERVER_SERVICES: all`) | survivors keep serving; Traefik ejects the dead pool member |
| Ingress | tofu-owned `hatchet` (UI/API) and `hatchet-engine` (gRPC, h2c) routes | Traefik drops a backend once its health port stops answering |
| Workflow state | the shared apps PostgreSQL cluster | manual — flip one authority var, then converge (below) |
| Message queue | Postgres-backed (`SERVER_MSGQUEUE_KIND: postgres`) | same cluster as workflow state |

Health checks live at every layer: compose healthchecks probe the dashboard
API and the engine health endpoint, the converge waits for `/api/ready` and
`/ready` on every replica, and the ingress rows carry `health_check: true` so
Traefik routes only to replicas that answer.

## Replica topology

Replicas and hosts are parameters, never literals in the role:

- `hatchet_docker_control_plane_group` (default `docker_ai_group`) — the
  inventory group holding the control plane. tofu-proxmox tags guests
  `docker-ai`; `load_tofu` builds the group from that tag, so a replica is
  added or removed in deployment.json alone.
- `hatchet_docker_min_replicas` (default `2`) — the converge refuses to deploy
  below this floor, so a degraded group fails the run instead of silently
  un-HA-ing the control plane.
- Migration and the credential seed stay `run_once` no matter how many
  replicas exist.

## Ingress requirements (tofu-proxmox)

The role reads the published ingress table (`tofu_data.ingress`) and reports
whether each route is HA-ready; it never edits it. HA needs tofu-proxmox's
`ingress.tf` to publish:

- a `hatchet` route whose `backends` pool lists every docker-ai guest, with
  `health_check: true` against the dashboard's web port;
- a `hatchet-engine` route whose `backends` pool lists every docker-ai guest,
  `scheme: h2c`, and `health_check: true` with the engine health port as
  `health_check_port`.

Until both rows are pools, every converge names the gap. Task workers dial the
engine broadcast address (`hatchet-engine.<subdomain>:443`), so the gRPC pool
is what load-balances execution across engines.

## Failover test (kill test A)

`playbooks/hatchet-killtest.yml` hard-stops the first guest tagged
`hatchet-killtest`, requires the other tagged guest to keep answering `/ready`
while the engine takes over, then always starts the stopped guest again. Run
it directly (not part of site.yml):

    ansible-playbook -i inventory/hosts.yml playbooks/hatchet-killtest.yml

It derives its targets from the published inventory and reads its PVE power
token through the Semaphore AppRole login; caller-supplied values are refused.
Kill test A covers guest loss only — the database failover below is a separate,
operator-owned step.

### Failing over the database

The apps PostgreSQL primary is a single point of failure for Hatchet. Losing
one Hatchet guest is survivable: the other guest keeps serving. Losing the
primary stops scheduling on both guests until an operator fails over to a
replica: flip `postgres_apps_primary_host` (the one apps-tier routing
authority in `inventory/group_vars/all.yml`) to the promoted replica, then
converge this role so it picks up the new primary. Replicas are read-only, so
Hatchet never points at one by accident.

## Shared state

- The database host is the writable apps PostgreSQL primary
  (`postgres_apps_primary_host`). Replicas are read-only, so Hatchet never
  points at one.
- Migration and the credential seed run once per converge, on the first guest.
- Both guests and the seed use the same cookie, encryption and JWT keysets.

## Usage

| Variable | Default | Purpose |
| --- | --- | --- |
| `hatchet_docker_min_replicas` | `2` | Replica floor the converge asserts |
| `hatchet_docker_control_plane_group` | `docker_ai_group` | Inventory group holding the replicas |
| `hatchet_docker_ingress_*` | derived from `tofu_data.ingress` | Published UI/API and gRPC routes and their backend pools |

## Work-loop worker

The optional `work-loop-worker` runs four loop workflows (dispatch, audit, dev-job and delivery) and one workflow per fan-out
catalog entry. The worker package lives in `files/work_loop/`. It is off by default
(`hatchet_docker_work_loop_enabled: false`). When enabled, the role requires a judgment model, the audit task id, the
OpenHands project id, a repository allowlist, the topics the loop leaves out, the keys in
`hatchet_docker_work_loop_secrets` (worker token, router key, Hindsight API key, OpenBao login), and the Vikunja token
it reads from OpenBao.

The worker reads GitHub with a token it mints from the set `work-loop-read`, which only reads. No workflow picks up a
task whose title or description matches `hatchet_docker_work_loop_skip_topics`.

Set `hatchet_docker_work_loop_areas` to send the tasks of named repositories to the sandbox coder. Each area has a
`repositories` list and may have `skills`, `docs` and `checks`. A skill is
`{source: git+https://github.com/<owner>/<repo>@<commit>, path: <directory of its SKILL.md>}`. Areas need the sandbox's
SSH host and its public host key, and a repository of an area cannot be on the OpenHands allowlist. The coder works in
the sandbox without credentials; the worker publishes its patch as a pull request. For that, each repository of an area
needs the OpenBao path `github-merge/token/work-loop-merge-<owner>-<repository>`, with the owner in lower case.

`delivery` takes a pull request of an area from its passing verdict to a closed task: it merges the judged head, waits
for the release that holds the commit, starts the check run of the job, lets the model compare its output with the plan,
starts the real run, asks for the proof and writes the evidence on the task. The task text may hold `proof: <PromQL>`,
a query without an answer before the change, and `converge: <job>` in place of the `converge` of its area. Without
`proof:`, a second check run is the proof: on every host, a task that the first one would change must now be ok, and no
new change may show. An empty `converge` starts no job, so the task then needs its `proof:`. An area may also have
`proof: {query, expected}`, a reading that shows its health. The jobs need signed start addresses in the OpenBao record
`config/semaphore/work-loop`. Any step that does not end well blocks the task with the reason.

Set `hatchet_docker_work_loop_operator_slack_user` to the approving Slack user id to start the Socket Mode listener.
It records `Yes`, `Yes, first`, and `Never` clicks
on posted task cards in Vikunja; posting those cards is handled separately.

Every judgment is one request to `hatchet_docker_work_loop_model`, bound to a JSON schema. Each file in `decisions/`
holds one judgment's `prompt` and `[schema]`. The worker reads and writes Vikunja through its REST API.

`dev-job` approves a simple task itself: one size label up to `size:3`, one `repo:` line, a Done-check and a Live-check
in its text, and no label that stops it, such as `needs:info`. A change that deletes data, touches a firewall, a login
or a permission, moves to a major version, or belongs to a client is never approved by the loop. The worker
logs the event `refused` with the kind. When the planner names the kind, the task gets the label `operator:step`. When
only a term of `delete`, `firewall`, `access` or `major` in `merge_policy.toml` stands in the text, the task waits for
an approval like any other.

`merge_policy.toml` also says which files of a finished pull request the loop may merge. A person merges the rest: a file
outside the listed paths, a diff that cannot be read, a changed or removed test line, a changed or removed line with a
version or, outside a comment, with a number or an on/off value, a changed or special file mode, a line with a listed
term, and every change for which the validating model names a kind. The worker logs `refused`, and a pass gives the task
only the label `review`, without `dev-job:validated`. The comment of a pass names the commit that was read; only that commit may be merged.

Everything that follows a rule is code. `dispatch` hands the ready tasks with the highest priority, then the oldest, to
OpenHands while fewer runs than the limit are open; a run without a result counts as open for 75 minutes, then
`dev-job` blocks its task with a comment. A task that Vikunja shows as blocked by an open task waits. `audit` sets
the limit: it starts at 2, rises by one while 7 of the last 10 reviewed pull requests passed, falls to 1 below 5 of 10,
and never exceeds `hatchet_docker_work_loop_max_runs`. It also asks once on every stale task: a run without a result
after 75 minutes, a pull request that has waited for more than a day, or a ready task without a change for seven days. Its
report names the reason for each: `a draft`, `no success from <check>`. It also lists every open task with the label
`dev-job:blocked`, with the reason and the day it was blocked. Nothing is dispatched while five open tasks carry
the label `review`, so finished pull requests are read before new ones start.

`hatchet_docker_work_loop_dispatch_paused` pauses dispatch, audit and dev-job, so no delivery starts. A running delivery and the fan-outs go on.

### Fan-out catalog

A fan-out runs one model call per listed Vikunja task, `hatchet_docker_work_loop_fanout_limit` at a time. A use case is
one file, `files/work_loop/fanout/<name>.toml`, which becomes the workflow `fanout-<name>`:

| Key | Purpose |
| --- | --- |
| `filter` | Vikunja filter that lists the tasks, the highest priority first, then the newest; `{title}` stands for that label's id |
| `limit` | Most tasks per run |
| `show` | Task fields the model sees; `project` and `labels` are given by name, and today's date comes last |
| `add_labels` | Answer keys that hold label titles to add, as in `size` for `size:3`; a label of that kind already there stays |
| `similar` | Optional; how many older open tasks with a similar title the model also sees, with the open epics |
| `temperature` | Optional; for answers that must repeat. Without it the model's own default applies |
| `crons`, `events` | Optional triggers |
| `prompt`, `[schema]` | The fixed prompt and the JSON schema of the answer |

An entry with `similar` reads every open task once per run. Each item offers the model up to that many older open tasks
whose title shares the rarest words with its own, as `similar_tasks` after the task's fields and before the date. When the
answer's `duplicate_of` names one of them, the item adds `check:duplicate` and, as its last write, a comment that names
that task. Nothing is closed: a person or a session decides. The model also sees `epics`, the label and title of every
card labelled `epic` and `epic:<name>`, and may answer one of these labels as `epic`.

`triage` runs by itself every hour at minute 26 and takes 75 tasks per run. A task without a job size gets one of
`size:1`, `size:2`, `size:3`, `size:5`, `size:8` and `size:13`, plus its epic if one fits, `gpu:yes` or `gpu:no`, and
`needs:info` or `check:stale` where they apply; `check:duplicate` marks a task that may repeat an older one. These labels
have to exist in Vikunja before the first run, and the worker's account has to see them.

`work-loop-score` runs every hour at minute 41 and asks no model. It gives each open task with a job size the priority
that follows from its urgency score: (value + time criticality + risk) / job size. Value and risk are the labels
`value:N` and `risk:N` of the task or else of its epic's card; time criticality comes from the due date. Without a value
or risk the priority is 0. `files/work_loop/urgency_score.py` holds the scales and bands. Epic cards, tasks with subtasks
and tasks without a job size keep their priority. Both leave out the projects a person ranks.
The input `dry_run: true` returns the stored and the computed priority
of each task that would change, and writes nothing.

The run input takes `ids` or `limit` to choose tasks. `dry_run: true` asks the model about every chosen task and writes
nothing. Only a dry run may also set `filter` in place of the entry's own: with a filter for tasks that have an epic, it
shows where the model would answer differently. The run returns each item's answer.

To start a run by hand, converge with `--tags hatchet_fanout_run`. It starts a dry run of `triage`; set
`hatchet_fanout_run_entry` and `hatchet_fanout_run_input` for another one. Each item logs its answer as one
`fanout-item` line.

The run stores every field of each task before and after (`fanout-snapshot`), compares them, and returns each changed
field with both values. It fails when an item failed or when a field changed that no item reports it wrote.

A run that reaches Vikunja's request limit for its login waits until the limit's window ends and goes on.

Runs of one entry queue, so a large backlog is many runs of `limit` tasks. Hatchet accepts 4 MiB per message, which
bounds the stored copy of one run; a copy over that size fails the run before its first write. A run also fails when
Vikunja applies a write but its reply is lost: the task then holds a value that no item reports.

### Memory

Each loop run writes its outcome to two Hindsight memory banks, its own and a shared one. It stays off while
`hatchet_docker_work_loop_hindsight_url` is empty, and a failed memory call is logged without changing the run.

### Development jobs

The fan-out `coding` reads the important open tasks and labels each one `dev-job` or `coding:no`. A task whose rollout
or live proof follows the merge is a `dev-job` when its pull request can be written and checked without it. The `dev-job`
workflow runs every ten minutes and starts one `work-loop-dev-job-item` run for each open task labelled `dev-job` or
`openhands`; a task whose run is still going gets no second one. At most four of these runs work at the same time, the
others wait. A task may name its repository on a
`repo: <owner>/<name>` line and a job profile on a `profile: <name>` line (`files/work_loop/profiles/`). Each stage is
its own session. The `dev_plan` judgment plans the job and names a repository from the allowlist when the task names
none; the workflow writes both into a comment and adds `dev-job:planned` and `openhands:ready`. The dispatch comment
repeats them and the task's other comments, because OpenHands cannot read comments. OpenHands implements the plan, opens
a pull request and adds one result comment, which the workflow reads. The loop never changes a task's description.
The workflow then asks GitHub what keeps that pull request from a merge. A failed check, an open thread, a requested
change or a conflict goes back to the coder: the workflow writes the findings and the pull
request into a comment and queues the task again with `openhands:ready`, so the next dispatch comment carries them. The
third dispatch of a task blocks it instead, with `dev-job:blocked` and a comment that names the reason. A check that
ended without a result blocks it too, until a new run turns the check green, and so does a repository without the check
`openhands / openhands/review`. A branch that is behind waits for the workflow that updates branches, and every new
head gets its own answer. Text from an account without rights in the repository never reaches the coder, and an open
thread by one blocks the task until a person closes it. So does a result that names a repository off the allowlist.

A pull request is ready when GitHub would merge its head and the check `openhands / openhands/verdict` passed there,
which the coder cannot write. The `dev_validate` judgment then compares the diff with the plan. A verdict that is not a
pass goes back to the coder the same way, and a pass ends the job with `dev-job:validated`. A diff of more than 200,000
characters gets no judgment: the job is blocked, and a person compares it. After the merge the task
stays open with the label `check:stale`, because a rollout or its proof can still be missing.
