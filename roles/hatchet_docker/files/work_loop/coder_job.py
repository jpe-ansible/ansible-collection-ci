"""The coder workflow: one sandbox job for a planned task, polled until its patch is a pull request."""

import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import sandbox
from dev_job import PLAN_MARK, RESULT, RUN_LIMIT
from github_audit import github_read
from hatchet_client import hatchet
from hatchet_sdk import Context
from router_io import emit
from task_item import change, notes, plain

AREAS = json.loads(os.environ.get("WORK_LOOP_AREAS", "{}"))
# Every repository the loop may change: those of OpenHands, then those of the areas.
REPOS = [name.strip() for name in os.environ.get("WORK_LOOP_REPO_ALLOWLIST", "").split(",") if name.strip()]
REPOS += [repo for area in AREAS.values() for repo in area["repositories"]]
RULES = Path(__file__).resolve().parent / "coder.md"
# Only the lines right below the dispatch line count: later text can come from a comment.
PLAN_HEAD = re.compile(
    rf"openhands:dispatch task=\d+ attempt=(?P<attempt>\S+)\n{PLAN_MARK}\n"
    r"repo: (?P<repo>.+)\ntitle: (?P<title>.+)\nsummary: (?P<summary>.+)\n"
)
INTERVAL = timedelta(minutes=2)
LIMIT = RUN_LIMIT - timedelta(minutes=15)  # leaves time for one more check with its retries


def area_of(repo: str) -> dict | None:
    """Return the area that sends this repository to the sandbox coder."""
    return next((area for area in AREAS.values() if repo in area["repositories"]), None)


def skill_text(skill: dict) -> str:
    """Return the SKILL.md of a public skill at its pinned commit."""
    repo, commit = skill["source"].removeprefix("git+https://github.com/").split("@")
    return github_read(f"{repo}/contents/{skill['path']}/SKILL.md?ref={commit}", ".raw+json").decode("utf-8")


def start_coder(task_id: int, comment: str, ctx: Context) -> None:
    """Start the coder for a dispatch comment whose plan names a repository of an area; OpenHands takes the others."""
    plan = PLAN_HEAD.match(plain(comment))
    if plan and area_of(plan["repo"]):
        until = (datetime.now(UTC) + LIMIT).isoformat()
        attempt = {"task": task_id, **plan.groupdict(), "plan": plan.string[plan.end() :], "until": until}
        try:
            coder.run(attempt, wait_for_result=False)
        except Exception as error:  # without this line the task waits for RUN_LIMIT
            finish(attempt, ctx, "failed", f"the coder did not start: {type(error).__name__}")


def has_result(input: dict[str, Any]) -> bool:
    """Return whether the attempt has its result comment."""
    found = (RESULT.fullmatch(note["text"]) for note in notes(int(input["task"])))
    return any(match and match[4] == input["attempt"] for match in found)


def finish(input: dict[str, Any], ctx: Context, status: str, reason: str, url: str = "none", head: str = "none") -> dict:
    """Write the result comment that the dev-job workflow reads."""
    reason = " ".join(str(reason).split())[:200] or "no reason given"
    if not has_result(input):  # a retry follows a write whose answer got lost
        line = (
            f"openhands:{status} {url} task={input['task']} attempt={input['attempt']} repo={input['repo']} "
            f"head={head} reason={reason}"
        )
        change(int(input["task"]), comment=line)
    result = {"ended": True, "status": status, "url": url, "head": head}
    emit(ctx, {"event": "coder_result", "task": input["task"], "attempt": input["attempt"], "repo": input["repo"], **result})
    return result


@hatchet.task(
    name="work-loop-coder-start",
    input_validator=dict[str, Any],
    execution_timeout=timedelta(minutes=5),
    retries=0,
)
def coder_start(input: dict[str, Any], ctx: Context) -> dict:
    """Start one sandbox job from the fixed rules, the approved plan and what the area names."""
    area = area_of(input["repo"])
    # The sandbox takes a brief of limited length and cuts its end, so the plan stands before the skills.
    brief = "\n".join(
        [
            RULES.read_text(encoding="utf-8"),
            input["plan"],
            "Checks:",
            *(f"- {check}" for check in area.get("checks", [])),
            "Documentation:",
            *(f"- {link}" for link in area.get("docs", [])),
            *(skill_text(skill) for skill in area.get("skills", [])),
        ]
    )
    job = sandbox.start(input["repo"], brief)
    emit(ctx, {"event": "coder_start", "task": input["task"], "attempt": input["attempt"], "repo": input["repo"], "job": job})
    return {"job": job}


@hatchet.task(
    name="work-loop-coder-check",
    input_validator=dict[str, Any],
    execution_timeout=timedelta(minutes=4),
    retries=2,
    backoff_factor=2,
    backoff_max=timedelta(minutes=2),
)
def coder_check(input: dict[str, Any], ctx: Context) -> dict:
    """Read one sandbox job, then publish its patch and the result of the attempt when it ends."""
    if "failed" in input:
        return finish(input, ctx, "failed", input["failed"])
    answer = sandbox.status(input["job"])
    state = answer.get("state")
    if state in ("starting", "running", "retrying"):
        if datetime.now(UTC) < datetime.fromisoformat(input["until"]):
            return {"ended": False}
        return finish(input, ctx, "failed", f"the sandbox job took longer than {LIMIT}")
    if state != "succeeded" or not answer.get("output"):
        return finish(input, ctx, "failed", answer.get("reason") or f"the sandbox job ended as {state} without a patch")
    if has_result(input):  # the first result is final: a coder whose start got no answer runs on after a recorded failure
        return {"ended": True}
    url, head = sandbox.publish(input["repo"], int(input["task"]), input["title"], input["summary"], answer["output"])
    return finish(input, ctx, "done", "patch published", url, head)


@hatchet.durable_task(
    name="work-loop-coder",
    input_validator=dict[str, Any],
    execution_timeout=timedelta(hours=2),
    retries=2,  # after a worker restart, a retry goes on from the last checkpoint and starts no second job
)
async def coder(input: dict[str, Any], ctx: Context) -> dict:
    """Poll a sandbox job until its pull request appears, and always record how the attempt ended."""
    try:
        started = await coder_start.aio_run(input)
        while True:
            await ctx.aio_sleep_for(INTERVAL)
            result = await coder_check.aio_run({**input, **started})
            if result["ended"]:
                return result
    except Exception as error:
        return await coder_check.aio_run({**input, "failed": f"{type(error).__name__}: {error}"})


CODER_JOBS = [coder, coder_start, coder_check]
