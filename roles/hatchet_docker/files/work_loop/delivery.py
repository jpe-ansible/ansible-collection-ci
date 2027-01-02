"""The delivery workflow: merge a validated pull request, wait for its release, converge, prove the change, close the task."""

import hashlib
import hmac
import json
import os
import re
import urllib.request
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urlencode

from coder_job import area_of
from dev_job import RECONCILE, job_state, task_result
from github_audit import github_json, pull_diff, pull_state
from hatchet_client import hatchet
from hatchet_sdk import ConcurrencyStrategy, Context
from merge_policy import excluded_change
from router_io import bao_read, decide, emit, http_json, load_entries
from task_item import approved, change, label_titles, plain, read_tasks

CHECK = load_entries(Path(__file__).resolve().parent / "decisions", {})["converge_check"]
# The task's own lines: the approval covers them, and no model writes them.
PROOF_LINE = re.compile(r"^proof: (\S.*)$", re.MULTILINE)
CONVERGE_LINE = re.compile(r"^converge: ([\w-]+)$", re.MULTILINE)
INTERVAL = timedelta(minutes=2)
ROUNDS = 30  # an hour for a release, for one run of a job and for the proof
MAX_OUTPUT = 100_000  # characters of the changes in a check run that the model judges
TASK = re.compile(r"^(?=(?:TASK|RUNNING HANDLER|PLAY|PLAY RECAP) (?:\[|\*))", re.MULTILINE)


class Stop(Exception):
    """A reason to hand the task to a person."""


def query(expression: str) -> list[str]:
    """Return the values of an instant query."""
    token = bao_read("secret/data/apps/metrics-reader")["data"]["metrics_reader_token"]
    reply = http_json(f"{os.environ['WORK_LOOP_METRICS_URL']}/api/v1/query?{urlencode({'query': expression})}", token)
    return [series["value"][1] for series in reply["data"]["result"]]


def semaphore(tool: str, **arguments) -> str:
    """Call one of the read tools for job runs through the LLM router."""
    base = os.environ["LLM_ROUTER_BASE_URL"].rstrip("/").removesuffix("/v1")
    body = {"server_id": "semaphore_write", "name": tool, "arguments": arguments}
    reply = http_json(base + "/mcp-rest/tools/call", os.environ["WORK_LOOP_ROUTER_KEY"], body)
    if reply.get("isError"):
        raise RuntimeError(f"the tool {tool} failed")
    return reply["content"][0]["text"]


def run_output(state: dict, kind: str) -> list[str]:
    """Return the output of the last run of this kind, one part for each task."""
    project = start_of(state["job"], kind)["project_id"]
    return TASK.split(semaphore("get_task_raw_output", project_id=project, task_id=state[kind]))


def results(parts: list[str]) -> dict[str, list[str]]:
    """Return the results of each task in their order, for each host with its delegate and loop item."""
    found = re.compile(r"^(changed|ok|skipping): (\[[^\]]+\](?: => \(item=.*\))?)", re.MULTILINE)
    told: dict[str, list[str]] = {}
    for part in parts:
        for result, where in found.findall(part):
            told.setdefault(part.split("\n", 1)[0].rstrip("* ") + f" {where}", []).append(result)
    return told


def start_of(job: str, kind: str) -> dict:
    """Return the start address of a job. Only the jobs that the loop may start have one."""
    found = bao_read("config/data/semaphore/work-loop")["data"].get(f"{job}/{kind}")
    if not found:
        raise Stop(f"the loop may not start the job {job}")
    return found


def merge(state: dict) -> dict:
    """Check everything again that a merge needs, then merge the head that the verdict covers."""
    task = job_state(read_tasks([state["task"]])[0])
    result, text = task_result(task), plain(task.get("description"))
    judged = RECONCILE.match(task.get("reconcile") or "")
    if not (result and judged and judged[2] == "ready" and "dev-job:validated" in label_titles(task) and approved(task)):
        raise Stop("the task has no approved and validated pull request")
    proof, named = PROOF_LINE.search(text), CONVERGE_LINE.search(text)
    job = named[1] if named else area_of(result["repo"]).get("converge")
    if not (proof or job):
        raise Stop("the task has no job and no line `proof:` with a query that answers only after the change")
    if proof and query(proof[1]):
        raise Stop("the proof query has an answer before the merge, so it proves nothing")
    for kind in ("check", "converge") if job else ():
        start_of(job, kind)
    owner, name = result["repo"].split("/")
    checks, _reasons, head = pull_state(owner, name, result["pr"])
    if (checks, head) != ("success", judged[1]):
        raise Stop("the pull request changed after the verdict")
    if kind := excluded_change(pull_diff(owner, name, result["pr"]), result["repo"]):
        raise Stop(f"a person merges it, the diff shows a change of the kind {kind}")
    token = bao_read(f"github-merge/token/work-loop-merge-{owner.lower()}-{name}")["token"]
    path = f"https://api.github.com/repos/{owner}/{name}/pulls/{result['pr']}"
    commit = http_json(path + "/merge", token, {"sha": head, "merge_method": "squash"}, "PUT")["sha"]
    line = f"openhands:reconcile task={task['id']} attempt={result['attempt']} head={head} status=merged reason=delivery runs"
    change(task["id"], remove=["review"], comment=line)
    pull = f"https://github.com/{owner}/{name}/pull/{result['pr']}"
    return {
        "repo": result["repo"], "pull": pull, "commit": commit, "proof": proof and proof[1], "job": job,
        "plan": task["plan"], "dispatched": task["dispatched_at"],
    }


def released(state: dict) -> dict:
    """Return the latest release once it holds the merged commit."""
    try:
        release = github_json(f"{state['repo']}/releases/latest")
    except HTTPError as error:
        if error.code != 404:
            raise
        return {}
    tag = quote(release["tag_name"], safe="")
    holds = github_json(f"{state['repo']}/compare/{state['commit']}...{tag}")["status"] in ("ahead", "identical")
    return {"release": release["html_url"]} if holds else {}


def start(state: dict) -> dict:
    """Start the job with a signed request and return the run that the job server names in its answer."""
    address = start_of(state["job"], state["kind"])
    key = bao_read("int/data/semaphore/work-loop/ro")["data"]["SEMAPHORE_WORK_LOOP_RO_HOOK_KEY"]
    body = json.dumps({"task": state["task"]}).encode()
    headers = {"Content-Type": "application/json", "X-Signature": hmac.new(key.encode(), body, hashlib.sha256).hexdigest()}
    with urllib.request.urlopen(urllib.request.Request(address["url"], body, headers), timeout=60) as reply:
        run = reply.headers.get("X-Semaphore-Task-ID")
    if not run:
        raise Stop(f"the job server did not start {state['job']}/{state['kind']}")
    return {state["kind"]: int(run)}


def finished(state: dict) -> dict:
    """Return the status of the run once it ended well. A run that ends in any other way stops the delivery."""
    project, run = start_of(state["job"], state["kind"])["project_id"], state[state["kind"]]
    status = json.loads(semaphore("get_task", project_id=project, task_id=run))["status"]
    if status in ("error", "stopped", "rejected"):
        raise Stop(f"run {run} of {state['job']}/{state['kind']} ended as {status}")
    return {"status": status} if status == "success" else {}


def fits(state: dict) -> dict:
    """Ask the model whether the check run shows the planned change and nothing else."""
    parts = run_output(state, "check")
    output = "".join(part for part in parts if "\nchanged: [" in part)
    if not 0 < len(output) <= MAX_OUTPUT:
        raise Stop(f"check run {state['check']} shows {len(output)} characters of changes, the judge reads 1 to {MAX_OUTPUT}")
    verdict = decide(CHECK, {"plan": state["plan"], "output": output})
    if verdict["verdict"] != "pass":
        raise Stop(f"check run {state['check']} does not fit the plan: {verdict['reason']}")
    pending = {where: told for where, told in results(parts).items() if "changed" in told}
    return {"fits": verdict["reason"], "before": state["check"], "pending": pending}


def settled(state: dict) -> dict:
    """Return the evidence that a check run after the converge has nothing left to change."""
    after, ran = results(run_output(state, "check")), results(run_output(state, "converge"))
    # A handler runs only after a change, so the converge run itself must show that it ran well.
    handlers = {where for where in state["pending"] if where.startswith("RUNNING HANDLER")}
    # Every other result must be the same as before, with each change now ok.
    pending = {where: told for where, told in state["pending"].items() if where not in handlers}
    left = {where for where, told in after.items() if "changed" in told}
    left |= {where for where in handlers if not {"changed", "ok"} & set(ran.get(where, []))}
    left |= {where for where, told in pending.items() if after.get(where) != ["ok" if result == "changed" else result for result in told]}
    if left or not pending:
        raise Stop(f"check run {state['check']} after the converge does not show the change as done: {', '.join(sorted(left))}")
    shown = ", ".join(sorted(pending))[:600]
    return {"evidence": f"Check run {state['before']} would change {shown}; check run {state['check']} finds it done."}


def proven(state: dict) -> dict:
    """Return the evidence once the task's query has an answer and the area's own reading is as expected."""
    values, health = query(state["proof"]) if state["proof"] else [], area_of(state["repo"]).get("proof", {})
    if "query" in health and [float(value) for value in query(health["query"])] != [float(health["expected"])]:
        return {}
    if not state["proof"]:
        return {"healthy": True}
    return {"evidence": f"Proof `{state['proof']}`: no answer before the merge, {values[0]} now."} if values else {}


def close(state: dict) -> dict:
    """Write the evidence and close the task."""
    minutes = round((datetime.now(UTC) - datetime.fromisoformat(state["dispatched"])).total_seconds() / 60)
    converged = f"Check run {state['before']}, converge run {state['converge']} of {state['job']}. " if state["job"] else ""
    text = (
        f"Evidence: {state['pull']} merged by the loop, release {state['release']}. {converged}"
        f"{state['evidence']} {minutes} minutes from start to proof."
    )
    change(state["task"], values={"done": True}, comment=escape(text, quote=False))
    return {"minutes": minutes}


def block(state: dict) -> dict:
    """Hand the task to a person, with the reason."""
    reason = escape(" ".join(state["reason"].split())[:300], quote=False)
    change(
        state["task"], add=["dev-job:blocked"], remove=["approved", "dev-job:validated"], comment=f"dev-job: blocked, {reason}"
    )
    return {"reason": state["reason"]}


STEPS = {step.__name__: step for step in (merge, released, start, finished, fits, settled, proven, close, block)}


def run_step(input: dict[str, Any], ctx: Context) -> dict:
    """Run one step and log it. A reason to stop is an answer, so it does not count as an error to retry."""
    try:
        result = STEPS[input["step"]](input)
    except Stop as reason:
        result = {"stop": str(reason)}
    emit(ctx, {"event": "delivery", "task": input["task"], "step": input["step"], **result})
    return result


@hatchet.task(
    name="work-loop-delivery-write",
    input_validator=dict[str, Any],
    execution_timeout=timedelta(minutes=10),
    retries=0,  # a second merge or start is not the same as the first
)
def delivery_write(input: dict[str, Any], ctx: Context) -> dict:
    return run_step(input, ctx)


@hatchet.task(
    name="work-loop-delivery-read",
    input_validator=dict[str, Any],
    execution_timeout=timedelta(minutes=10),
    retries=3,
    backoff_factor=4,
    backoff_max=timedelta(minutes=2),
)
def delivery_read(input: dict[str, Any], ctx: Context) -> dict:
    return run_step(input, ctx)


@hatchet.durable_task(
    name="work-loop-delivery",
    input_validator=dict[str, Any],
    concurrency=ConcurrencyStrategy(expression="string(input.task)", max_runs=1, strategy="CANCEL_NEWEST"),
    execution_timeout=timedelta(hours=6),
    retries=2,  # after a worker restart, a retry goes on from the last checkpoint and merges nothing twice
)
async def delivery(input: dict[str, Any], ctx: Context) -> dict:
    """Take one validated pull request to a proven live change, or block its task with the reason."""
    state = dict(input)

    async def step(name: str, task=delivery_write) -> dict:
        result = await task.aio_run({**state, "step": name})
        if "stop" in result:
            raise Stop(result["stop"])
        state.update(result)
        return result

    async def wait(name: str) -> None:
        for dummy in range(ROUNDS):
            await ctx.aio_sleep_for(INTERVAL)
            if await step(name, delivery_read):
                return
        raise Stop(f"the step {name} was not through after {ROUNDS * INTERVAL}")

    try:
        await step("merge")
        await wait("released")
        # Without a query of its own, a task is proven by a second check run.
        runs = [("check", "fits"), ("converge", None), *([] if state["proof"] else [("check", "settled")])]
        for kind, judge in runs if state["job"] else ():
            state["kind"] = kind
            await step("start")
            await wait("finished")
            if judge:
                await step(judge, delivery_read)
        await wait("proven")
        await step("close")
    except Exception as error:
        state["reason"] = str(error) if isinstance(error, Stop) else f"{type(error).__name__}: {error}"
        await step("block", delivery_read)  # a second block does no harm, a missing one hides the stop
    return state


def start_delivery(task_id: int) -> None:
    """Deliver a task whose pull request has a passing verdict, when its repository belongs to an area."""
    task = job_state(read_tasks([task_id])[0])
    result = task_result(task)
    if result and "dev-job:validated" in label_titles(task) and area_of(result["repo"]):
        delivery.run({"task": task_id}, wait_for_result=False)


DELIVERY_JOBS = [delivery, delivery_read, delivery_write]
