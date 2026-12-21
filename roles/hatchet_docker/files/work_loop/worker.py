"""Hatchet worker for the Vikunja-to-OpenHands work loop.

Four workflows: intake, dispatch, audit and dev-job. A workflow gathers data, asks
Pepper, the homelab work authority, one small judgment at a time, and applies
each answer through a fixed Vikunja clerk request. Pepper and the clerk are
agents on the LLM router.
"""

import json
import os
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from dev_job import DevJobs, label_names, task_result
from github_audit import PR_URL, count_outcomes
from hatchet_sdk import ConcurrencyStrategy, Context, Hatchet
from hindsight import recall, retain
from router_io import answer_json, ask, caller, emit

CLERK = "agent-vikunja-clerk-pepper"
HERE = Path(__file__).resolve().parent
SETTINGS = {
    "dispatch_paused": os.environ.get("WORK_LOOP_DISPATCH_PAUSED", "true"),
    "openhands_project": os.environ.get("WORK_LOOP_OPENHANDS_PROJECT", ""),
    "repo_allowlist": os.environ.get("WORK_LOOP_REPO_ALLOWLIST", ""),
    "audit_task": os.environ.get("WORK_LOOP_AUDIT_TASK", ""),
    "max_runs": os.environ.get("WORK_LOOP_MAX_RUNS", "6"),
}

hatchet = Hatchet()

# Per-run request counter and journal of judgments and clerk requests. Both are
# dropped when the run ends, after its journal is retained.
_requests: dict[str, int] = defaultdict(int)
_journal: dict[str, list[dict]] = defaultdict(list)


def decision_text(kind: str) -> str:
    text = (HERE / "decisions" / f"{kind}.md").read_text(encoding="utf-8")
    for key, value in SETTINGS.items():
        text = text.replace("{" + key + "}", value)
    return text


def _next_number(run: str) -> int:
    _requests[run] += 1
    return _requests[run]


def judge(kind: str, data: dict, ctx: Context, run: str, tier: str = "fast") -> dict:
    """Ask Pepper one small judgment and return its result object."""
    payload = {"decision": kind, "tier": tier, "instruction": decision_text(kind), "data": data}
    request_id = f"{run}-{kind}-{_next_number(run)}"
    envelope = answer_json(ask(os.environ["WORK_LOOP_PEPPER_MODEL"], caller(request_id) + json.dumps(payload)))
    _journal[run].append({"judgment": kind, "envelope": envelope})
    emit(
        ctx,
        {
            "event": "judgment",
            "run": run,
            "kind": kind,
            "status": envelope.get("status"),
            "result": envelope.get("result", {}),
            "reason": envelope.get("reason"),
        },
    )
    if envelope.get("status") != "ok":
        raise RuntimeError(
            f"Pepper {kind} answered status {envelope.get('status')!r}: {envelope.get('reason', '')}"
        )
    return envelope.get("result", {})


def clerk(request: str, ctx: Context, run: str) -> dict:
    """Send one plain-words request to the Vikunja clerk; raise unless its status is ok; return the envelope."""
    reply = answer_json(ask(CLERK, caller(f"{run}-clerk-{_next_number(run)}") + request))
    _journal[run].append({"request": request, "reply": reply})
    emit(
        ctx,
        {
            "event": "clerk",
            "run": run,
            "request": request,
            "status": reply.get("status"),
            "outcome": reply.get("outcome"),
        },
    )
    if reply.get("status") != "ok":
        raise RuntimeError(f"Vikunja clerk answered status {reply.get('status')!r} for: {request[:200]}")
    return reply


dev_job_steps = DevJobs(clerk, judge, SETTINGS).steps


def run_workflow(workflow: str, ctx: Context, event: dict, steps) -> dict:
    """Recall memory, run the workflow's steps, then retain every judgment and clerk request."""
    run = f"{workflow}-{ctx.workflow_run_id}"
    memory = recall(workflow, ctx)
    try:
        return steps(ctx, run, memory, event)
    finally:
        retain(workflow, ctx, {"run": run, "journal": _journal.pop(run, [])})
        _requests.pop(run, None)


def audit_record(ctx: Context, run: str) -> str:
    reply = clerk(
        f"Return the text of the latest comment starting 'work-loop audit:' on Vikunja task {SETTINGS['audit_task']}. "
        "Return each as an item with exactly these fields: text.",
        ctx,
        run,
    )
    items = reply.get("items", [])
    return items[0].get("text", "") if items else ""


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def openhands_tasks(ctx: Context, run: str) -> list[dict]:
    reply = clerk(
        f"List open tasks in project {SETTINGS['openhands_project']} labelled openhands. "
        "Return each as an item with exactly these fields: id, dispatched_at (the UTC time on the last "
        "'dispatched-by: work-loop' line of its description, or empty), result_at (the UTC time of its latest "
        "comment starting 'openhands:done' or 'openhands:failed', or empty), dispatch (latest openhands:dispatch comment), "
        "result (latest openhands:done or openhands:failed comment).",
        ctx,
        run,
    )
    return reply.get("items", [])


def dispatch_paused() -> bool:
    value = os.environ.get("WORK_LOOP_DISPATCH_PAUSED", SETTINGS["dispatch_paused"])
    return value.lower() not in ("false", "0", "no", "off")


def is_running(task: dict) -> bool:
    """Running means the work loop dispatched the task and no OpenHands result came after that dispatch."""
    dispatched = task.get("dispatched_at") or ""
    return bool(task.get("dispatch") or dispatched) and task_result(task) is None


def intake_tasks(event: dict, ctx: Context, run: str) -> list[dict]:
    task_id = (event.get("task") or {}).get("id") or event.get("id")
    fields = "Return each as an item with exactly these fields: id, title, description, labels, project_id, latest_comment."
    if task_id:
        request = f"Return Vikunja task {task_id}. {fields}"
    else:
        request = f"List open tasks created or changed in the last 20 minutes. {fields}"
    return clerk(request, ctx, run).get("items", [])


def intake_steps(ctx: Context, run: str, memory: dict, event: dict) -> dict:
    gate = judge(
        "start_or_halt", {"step": "intake", "audit_record": audit_record(ctx, run), "running": 0}, ctx, run
    )
    if not gate.get("start"):
        emit(ctx, {"event": "halt", "workflow": "intake", "run": run, "step": "intake", "reason": "intake closed"})
        return {"intake": "closed"}
    tasks = [
        task
        for task in intake_tasks(event, ctx, run)
        if not (task.get("latest_comment") or "").startswith("intake:") and "dev-job" not in label_names(task)
    ]
    candidates: dict = {}
    for task in tasks:
        project = task.get("project_id")
        if project not in candidates:
            candidates[project] = clerk(
                f"List the open tasks in project {project} with id and title, newest 50. "
                "Return each as an item with exactly these fields: id, title.",
                ctx,
                run,
            ).get("items", [])
    for task in tasks:
        task_id, project = str(task["id"]), task.get("project_id")
        fields = {"id": task_id, "title": task.get("title"), "description": task.get("description")}
        task_class = judge("classify", fields, ctx, run).get("class")
        others = [candidate for candidate in candidates[project] if str(candidate.get("id")) != task_id]
        duplicate = judge("dedupe", {**fields, "candidates": others}, ctx, run).get("duplicate_of")
        duplicate = None if duplicate is None else str(duplicate)
        estimate = judge("estimate", fields, ctx, run)
        effort = estimate.get("effort")
        ready = estimate.get("openhands_ready") is True and task_class not in ("client-or-work", "other")
        label = " and the label openhands:ready" if ready else ""
        note = f", duplicate of task {duplicate}" if duplicate else ""
        clerk(
            f"Update Vikunja task {task_id}: add the label effort:{effort}{label}, "
            f"and comment 'intake: {task_class}, effort {effort}{note}'.",
            ctx,
            run,
        )
        if duplicate:
            clerk(f"Relate Vikunja task {task_id} to task {duplicate} as a duplicate.", ctx, run)
    return {"tasks": [str(task["id"]) for task in tasks]}


def dispatch_steps(ctx: Context, run: str, memory: dict, event: dict) -> dict:
    if dispatch_paused():
        return {"dispatched": []}
    running = [task for task in openhands_tasks(ctx, run) if is_running(task)]
    gate = judge(
        "start_or_halt",
        {"step": "dispatch", "audit_record": audit_record(ctx, run), "running": len(running)},
        ctx,
        run,
    )
    slots = int(gate.get("slots") or 0)
    if not gate.get("start") or slots <= 0:
        emit(ctx, {"event": "halt", "workflow": "dispatch", "run": run, "step": "dispatch", "reason": "no slots"})
        return {"dispatched": []}
    candidates = clerk(
        "List open tasks labelled openhands:ready or openhands-ready. Return each as an item with exactly these fields: id, title, "
        "description, priority, labels, created.",
        ctx,
        run,
    ).get("items", [])
    picked = judge("pick_next", {"slots": slots, "candidates": candidates, "memory": memory}, ctx, run)
    known = {str(task.get("id")) for task in candidates}
    picked_ids = [str(task_id) for task_id in picked.get("task_ids", [])]
    chosen = list(dict.fromkeys(task_id for task_id in picked_ids if task_id in known))[:slots]
    stamp = utc_now()
    dispatched = []
    for task_id in chosen:
        attempt = uuid4().hex
        if dispatch_paused():
            break
        clerk(
            f"Update Vikunja task {task_id}: move it to project {SETTINGS['openhands_project']}, add the label "
            "openhands, remove the labels openhands:ready, openhands-ready, review, "
            "dev-job:validated and dev-job-validated, and append the line "
            f"'dispatched-by: work-loop {stamp}' to the end of its description. "
            f"Comment exactly 'openhands:dispatch task={task_id} attempt={attempt}'.",
            ctx,
            run,
        )
        dispatched.append(task_id)
    return {"dispatched": dispatched}


def audit_steps(ctx: Context, run: str, memory: dict, event: dict) -> dict:
    done = clerk(
        "List the latest 10 comments starting 'openhands:done' on tasks in project "
        f"{SETTINGS['openhands_project']}, newest first. Return each as an item with exactly these fields: "
        "task_id, text.",
        ctx,
        run,
    ).get("items", [])
    pulls = [match.groups() for item in done for match in PR_URL.finditer(item.get("text") or "")]
    passed, reviewed = count_outcomes(pulls, ctx)
    throughput = judge(
        "throughput",
        {"passed": passed, "reviewed": reviewed, "current": audit_record(ctx, run), "memory": memory},
        ctx,
        run,
    )
    ready = clerk(
        "List open tasks labelled openhands:ready or openhands-ready. Return each as an item with exactly these fields: id, created.",
        ctx,
        run,
    ).get("items", [])
    stale_data = {"now": utc_now(), "running_or_dispatched": openhands_tasks(ctx, run), "ready": ready}
    stale = [str(task_id) for task_id in judge("stale", stale_data, ctx, run).get("stale", [])]
    intake = "open" if throughput.get("intake_open") else "closed"
    stale_text = ", ".join(str(task_id) for task_id in stale) or "none"
    clerk(
        f"Comment on Vikunja task {SETTINGS['audit_task']}: work-loop audit: limit {throughput.get('limit')}; "
        f"intake {intake}; passed {passed} of {reviewed} reviewed; stale {stale_text}.",
        ctx,
        run,
    )
    for task_id in stale:
        clerk(f"Comment on Vikunja task {task_id}: work-loop audit: stale, what blocks this?", ctx, run)
    return {"limit": throughput.get("limit"), "intake": intake, "passed": passed, "reviewed": reviewed, "stale": stale}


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
        execution_timeout=timedelta(minutes=45),
        retries=0,
    )


@workflow_task("intake", ["7-59/10 * * * *"], ["vikunja:task.created", "vikunja:task.updated"])
def intake(input: dict[str, Any] | None, ctx: Context) -> dict:
    return run_workflow("intake", ctx, input or {}, intake_steps)


@workflow_task("dispatch", ["3-59/10 * * * *"], [])
def dispatch(input: dict[str, Any] | None, ctx: Context) -> dict:
    return run_workflow("dispatch", ctx, input or {}, dispatch_steps)


@workflow_task("audit", ["11 */2 * * *"], [])
def audit(input: dict[str, Any] | None, ctx: Context) -> dict:
    return run_workflow("audit", ctx, input or {}, audit_steps)


@workflow_task("dev-job", ["9-59/10 * * * *"], [])
def dev_job_run(input: dict[str, Any] | None, ctx: Context) -> dict:
    return run_workflow("dev-job", ctx, input or {}, dev_job_steps)


def main() -> None:
    worker = hatchet.worker("work-loop-worker", workflows=[intake, dispatch, audit, dev_job_run], slots=3)
    worker.start()


if __name__ == "__main__":
    main()
