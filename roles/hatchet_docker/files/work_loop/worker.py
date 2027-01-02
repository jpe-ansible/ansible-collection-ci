"""Hatchet worker for the Vikunja-to-OpenHands work loop.

Four workflows run the loop: dispatch, audit, dev-job and delivery. Each file in fanout/ adds one.
Rules are code; every judgment is one schema-bound model call.
"""

import asyncio
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Thread
from typing import Any
from uuid import uuid4

from coder_job import CODER_JOBS, REPOS, start_coder
from delivery import DELIVERY_JOBS, start_delivery
from dev_job import DevJobs, dispatch_comment, is_running, job_state
from github_audit import PR_URL, count_outcomes, pull_state
from hatchet_client import hatchet
from hatchet_sdk import ConcurrencyStrategy, Context
from hindsight import retain
from router_io import decide, emit, load_entries
from slack_ok import listen, save
from task_item import approved, change, compare, find, label_titles, list_ids, notes, offers, read_tasks, rescore, run_item

HERE = Path(__file__).resolve().parent
SETTINGS = {
    "dispatch_paused": os.environ.get("WORK_LOOP_DISPATCH_PAUSED", "true"),
    "openhands_project": os.environ.get("WORK_LOOP_OPENHANDS_PROJECT", ""),
    "repo_allowlist": ", ".join(REPOS),
    "audit_task": os.environ.get("WORK_LOOP_AUDIT_TASK", ""),
    "max_runs": os.environ.get("WORK_LOOP_MAX_RUNS", "2"),
}
DECISIONS = load_entries(HERE / "decisions", SETTINGS)
FANOUTS = load_entries(HERE / "fanout", SETTINGS)
MAX_IN_REVIEW = 5
SETTLED = {"review", "openhands:ready", "dev-job:blocked", "check:stale"}  # a person or the next run has the task
# What stands before the reason in a comment that blocked a task; a status other than `blocked` stays part of the reason.
BLOCKED = re.compile(
    r"dev-job: blocked, |openhands:reconcile task=\S+ attempt=\S+ head=\S+ status=(?=blocked|failure|closed)(?:blocked reason=)?"
)
DECISIONS["dev_plan"]["schema"]["properties"]["repo"]["enum"] = REPOS


def judge(kind: str, data: dict, ctx: Context, run: str) -> dict:
    """Ask the model one question from decisions/ and return its answer."""
    answer = decide(DECISIONS[kind], data)
    emit(ctx, {"event": "judgment", "run": run, "kind": kind, "result": answer})
    return answer


def paused() -> bool:
    value = os.environ.get("WORK_LOOP_DISPATCH_PAUSED", SETTINGS["dispatch_paused"])
    return value.lower() not in ("false", "0", "no", "off")


def run_workflow(workflow: str, ctx: Context, steps) -> dict:
    """Run the workflow's steps unless the loop is paused, then log the outcome and keep it in memory."""
    run = f"{workflow}-{ctx.workflow_run_id}"
    if paused():
        emit(ctx, {"event": "paused", "run": run})
        return {}
    result = steps(ctx, run)
    emit(ctx, {"event": workflow, "run": run, **result})
    retain(workflow, ctx, {"run": run, **result})
    return result


def current_limit() -> int:
    """Return the limit in the latest audit comment, or the start value 2, never above the configured maximum."""
    found = (re.match(r"work-loop audit: limit (\d+)", note["text"]) for note in notes(int(SETTINGS["audit_task"])))
    return min(next((int(match[1]) for match in found if match), 2), int(SETTINGS["max_runs"]))


def next_limit(limit: int, passed: int, reviewed: int) -> int:
    """Raise the limit by one while 7 of the last 10 reviews passed; below 5 of 10 it is 1."""
    if reviewed < 10 or 5 <= passed < 7:
        return limit
    return min(limit + 1, int(SETTINGS["max_runs"])) if passed >= 7 else 1


def dispatch_steps(ctx: Context, run: str) -> dict:
    """Hand approved, highest-priority, then oldest, ready tasks to OpenHands while fewer runs than the limit are open.

    Nothing starts while MAX_IN_REVIEW finished pull requests wait for a reader.
    """
    running = [job["id"] for job in map(job_state, find("done = false && labels in {openhands}")) if is_running(job)]
    ready = [task for task in find("done = false && labels in {openhands:ready}") if task["id"] not in running]
    ready = [task for task in ready if "dev-job:blocked" not in label_titles(task)]
    # A step waits until every task that Vikunja shows as blocking it is done.
    ready = [task for task in ready if all(other["done"] for other in (task.get("related_tasks") or {}).get("blocked") or [])]
    ready = [task for task in ready if approved(task)]
    ready.sort(key=lambda task: (-task["priority"], task["created"]))
    in_review = len(find("done = false && labels in {review}"))
    free = current_limit() - len(running) if in_review < MAX_IN_REVIEW else 0
    dispatched = []
    for task in ready[: max(0, free)]:
        if paused():
            break
        comment = dispatch_comment(task["id"], uuid4().hex)
        change(
            task["id"],
            add=["openhands"],
            remove=["openhands:ready", "review", "dev-job:validated"],
            values={"project_id": int(SETTINGS["openhands_project"])},
            comment=comment,
        )
        start_coder(task["id"], comment, ctx)
        dispatched.append(task["id"])
    return {"running": running, "ready": len(ready), "in_review": in_review, "dispatched": dispatched}


def audit_steps(ctx: Context, run: str) -> dict:
    """Set the limit from the last ten reviewed pull requests, and ask once about every stale task."""
    jobs = [job_state(task) for task in find(f"project = {SETTINGS['openhands_project']} && labels in {{openhands}}", 50)]
    jobs.sort(key=lambda job: job.get("dispatched_at", ""), reverse=True)
    pulls = [match.groups() for job in jobs if (match := PR_URL.search(job.get("result", "")))]
    passed, reviewed = count_outcomes(pulls[:10], ctx)
    limit = next_limit(current_limit(), passed, reviewed)
    day_ago, week_ago = (f"{datetime.now(UTC) - timedelta(days=days):%Y-%m-%dT%H:%M:%SZ}" for days in (1, 7))
    stale = {
        job["id"]: "no result" for job in jobs
        if not (job["done"] or job.get("result") or is_running(job) or "dev-job:blocked" in label_titles(job))
    }
    for job in jobs:
        pull = PR_URL.search(job.get("result", ""))
        if pull and not job["done"] and job["changed_at"] < day_ago and SETTLED.isdisjoint(label_titles(job)):
            try:
                state, reasons, _head = pull_state(*pull.groups())
            except Exception as error:  # a GitHub error for one pull request is its reason, and the audit goes on
                state, reasons = "", [f"GitHub error {type(error).__name__}"]
            stale[job["id"]] = "; ".join(reasons) or f"{state}, but the loop has not recorded it"
    waiting = find("done = false && labels in {openhands:ready}")
    stale |= {task["id"]: "not started" for task in waiting if task["updated"] < week_ago}
    question = "work-loop audit: stale, what blocks this?"
    for task_id in stale:
        if question not in [note["text"] for note in notes(task_id)[:1]]:
            change(task_id, comment=question)
    blocked = []
    for task in find("done = false && labels in {dev-job:blocked}"):
        unknown = {"text": "no reason given", "created": task["updated"]}
        note = next((note for note in notes(task["id"]) if BLOCKED.match(note["text"])), unknown)
        blocked.append(f"{task['id']} ({BLOCKED.sub('', note['text'], count=1)[:200]}, since {note['created'][:10]})")
    names = ", ".join(f"{task_id} ({reason})" for task_id, reason in stale.items()) or "none"
    change(
        int(SETTINGS["audit_task"]),
        comment=f"work-loop audit: limit {limit}; passed {passed} of {reviewed} reviewed; stale {names}; "
        f"blocked {', '.join(blocked) or 'none'}.",
    )
    return {"limit": limit, "passed": passed, "reviewed": reviewed, "stale": list(stale)}


def single_flight(name: str) -> ConcurrencyStrategy:
    # One run per workflow at a time; a trigger that finds one running is dropped.
    return ConcurrencyStrategy(
        expression=f"'{name}'", max_runs=1, strategy="CANCEL_NEWEST"
    )


def workflow_task(name: str, crons: list[str], events: list[str]):
    return hatchet.task(
        name=f"work-loop-{name}",
        on_crons=crons,
        on_events=events,
        input_validator=dict[str, Any],
        concurrency=single_flight(f"work-loop-{name}"),
        execution_timeout=timedelta(minutes=15),
        retries=0,
    )


@workflow_task("dispatch", ["3-59/10 * * * *"], [])
def dispatch(input: dict[str, Any] | None, ctx: Context) -> dict:
    return run_workflow("dispatch", ctx, dispatch_steps)


@workflow_task("audit", ["11 */2 * * *"], [])
def audit(input: dict[str, Any] | None, ctx: Context) -> dict:
    return run_workflow("audit", ctx, audit_steps)


@workflow_task("dev-job", ["9-59/10 * * * *"], [])
def dev_job_run(input: dict[str, Any] | None, ctx: Context) -> dict:
    """Start one run per open job, so each job has the whole time limit."""
    if paused():
        emit(ctx, {"event": "paused", "run": f"dev-job-{ctx.workflow_run_id}"})
        return {}
    ids = [task["id"] for task in find("done = false && labels in {dev-job}, {openhands}")]
    for task_id in ids:
        dev_job_item.run({"id": task_id}, wait_for_result=False)
    return {"started": ids}


@hatchet.task(
    name="work-loop-dev-job-item",
    input_validator=dict[str, Any],
    # One run per job at a time, and four in all; the others wait. The key must be a string.
    concurrency=[
        ConcurrencyStrategy(expression="string(input.id)", max_runs=1, strategy="CANCEL_NEWEST"),
        ConcurrencyStrategy(expression="'work-loop-dev-job-item'", max_runs=4, strategy="GROUP_ROUND_ROBIN"),
    ],
    execution_timeout=timedelta(minutes=15),
    retries=0,
)
def dev_job_item(input: dict[str, Any], ctx: Context) -> dict:
    result = run_workflow("dev-job", ctx, lambda ctx, run: DevJobs(judge, REPOS).step(int(input["id"]), ctx, run))
    if result:
        start_delivery(int(input["id"]))
    return result


@hatchet.task(
    name="fanout-item",
    input_validator=dict[str, Any],
    concurrency=ConcurrencyStrategy(
        expression="'fanout-item'",
        max_runs=int(os.environ.get("WORK_LOOP_FANOUT_LIMIT", "4")),
        strategy="GROUP_ROUND_ROBIN",
    ),
    # Items wait for a free slot, so a long batch must not expire in the queue.
    schedule_timeout=timedelta(hours=12),
    execution_timeout=timedelta(minutes=15),
    retries=2,
    backoff_factor=4,
    backoff_max=timedelta(minutes=2),
)
def fanout_item(input: dict[str, Any], ctx: Context) -> dict:
    options = {"dry_run": input.get("dry_run", False), "candidates": input.get("similar", []), "epics": input.get("epics")}
    result = run_item(FANOUTS[input["entry"]], int(input["id"]), **options)
    emit(ctx, {"event": "fanout-item", "entry": input["entry"], **result})
    return result


@hatchet.task(
    name="work-loop-approve",
    input_validator=dict[str, Any],
    concurrency=ConcurrencyStrategy(expression="'work-loop-approve'", max_runs=1, strategy="GROUP_ROUND_ROBIN"),
    schedule_timeout=timedelta(hours=12),
    execution_timeout=timedelta(minutes=5),
    retries=3,
)
def approve(input: dict[str, Any], ctx: Context) -> None:
    save(input)


@hatchet.task(
    name="work-loop-score",
    # After the hourly triage.
    on_crons=["41 * * * *"],
    input_validator=dict[str, Any],
    concurrency=ConcurrencyStrategy(expression="'work-loop-score'", max_runs=1, strategy="GROUP_ROUND_ROBIN"),
    execution_timeout=timedelta(minutes=15),
    retries=0,
)
def score(input: dict[str, Any] | None, ctx: Context) -> dict:
    """Give every sized open task the priority its urgency score maps to. No model call; `dry_run` writes nothing."""
    dry_run = (input or {}).get("dry_run", False)
    changes = rescore(dry_run)
    emit(ctx, {"event": "score", "dry_run": dry_run, "changed": len(changes)})
    return {"changed": {str(task_id): both for task_id, both in changes.items()}}


@hatchet.task(
    name="fanout-snapshot",
    input_validator=dict[str, Any],
    execution_timeout=timedelta(minutes=10),
    retries=2,
)
def fanout_snapshot(input: dict[str, Any], ctx: Context) -> dict:
    """Keep every field of the listed tasks as this run's output."""
    return {"tasks": read_tasks(input["ids"])}


def fan_out(name: str, entry: dict):
    """Register one catalog entry as a workflow.

    Its input may name `ids`, or a `limit` in place of the entry's own. `dry_run` asks the model about every listed
    task and writes nothing. Only a dry run may replace the entry's `filter`.
    """

    @hatchet.task(
        name=f"fanout-{name}",
        on_crons=entry.get("crons", []),
        on_events=entry.get("events", []),
        input_validator=dict[str, Any],
        # Runs of one entry queue, so each lists its tasks after the run before it has written.
        concurrency=ConcurrencyStrategy(expression=f"'fanout-{name}'", max_runs=1, strategy="GROUP_ROUND_ROBIN"),
        schedule_timeout=timedelta(hours=12),
        execution_timeout=timedelta(hours=12),
        retries=0,
    )
    async def run(input: dict[str, Any] | None, ctx: Context) -> dict:
        given = input or {}
        if "filter" in given and not given.get("dry_run"):
            raise ValueError("a filter in the run input needs dry_run: true")
        ids = given.get("ids")
        if ids is None:
            source = {**entry, "filter": given.get("filter", entry["filter"])}
            ids = await asyncio.to_thread(list_ids, source, int(given.get("limit", entry["limit"])))
        if not ids:
            return {"items": 0, "written": 0, "changed": {}, "results": []}
        before = await fanout_snapshot.aio_run({"ids": ids, "when": "before"})
        inputs = [{"entry": name, "id": task_id, "dry_run": given.get("dry_run", False)} for task_id in ids]
        if "similar" in entry:
            offered = await asyncio.to_thread(offers, ids, entry["similar"])
            for item in inputs:
                item.update(offered[item["id"]])
        results = await fanout_item.aio_run_many(
            [fanout_item.create_bulk_run_item(input=item) for item in inputs], return_exceptions=True
        )
        after = await fanout_snapshot.aio_run({"ids": ids, "when": "after"})
        wrote = {result["id"]: result["wrote"] for result in results if isinstance(result, dict)}
        failed = [task_id for task_id in ids if task_id not in wrote]
        changed, unexpected = compare(before["tasks"], after["tasks"], wrote)
        summary = {"items": len(ids), "written": sum(1 for values in wrote.values() if values)}
        emit(ctx, {"event": "fanout", "entry": name, **summary, "failed": failed, "unexpected": list(unexpected)})
        if failed or unexpected:
            raise RuntimeError(f"failed items: {failed}; changes no item reported: {json.dumps(unexpected)[:4000]}")
        return {**summary, "changed": changed, "results": results}

    return run


fanouts = [fan_out(name, entry) for name, entry in FANOUTS.items()]


def main() -> None:
    loop = [dispatch, audit, dev_job_run, dev_job_item, *CODER_JOBS, *DELIVERY_JOBS, approve, score]
    worker = hatchet.worker("work-loop-worker", workflows=[*loop, fanout_item, fanout_snapshot, *fanouts], slots=12)
    if os.environ.get("WORK_LOOP_OPERATOR_SLACK_USER"):
        Thread(target=listen, args=(lambda click: approve.run(click, wait_for_result=False),), daemon=True).start()
    worker.start()


if __name__ == "__main__":
    main()
