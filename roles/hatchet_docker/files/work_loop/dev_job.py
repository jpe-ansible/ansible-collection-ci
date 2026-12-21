"""The dev-job workflow: plan, implement through OpenHands, test, and validate, each stage its own session."""

import re
from pathlib import Path

from hatchet_sdk import Context

from github_audit import PR_URL, pull_checks, pull_diff
from router_io import emit

PROFILES = Path(__file__).resolve().parent / "profiles"
REPO_LINE = re.compile(r"repo:\s*([\w.-]+/[\w.-]+)")
PROFILE_LINE = re.compile(r"profile:\s*([a-z0-9-]+)")
PLAN_MARK = "dev-job plan:"
RESULT = re.compile(
    r"openhands:(done|failed) (\S+) task=(\S+) attempt=(\S+) repo=(\S+) head=(\S+) reason=(.+)",
)
DISPATCH = re.compile(r"openhands:dispatch task=(\S+) attempt=(\S+)")


def task_result(job: dict) -> dict | None:
    """Accept only the latest dispatch result; reason=(.+) rejects an empty reason on purpose."""
    dispatch = DISPATCH.fullmatch((job.get("dispatch") or "").strip())
    result = RESULT.fullmatch((job.get("result") or "").strip())
    if not dispatch or not result or dispatch.group(1) != str(job["id"]):
        return None
    fields = dict(zip(("status", "pr", "task", "attempt", "repo", "head", "reason"), result.groups()))
    if fields["pr"] != "none":
        pull = PR_URL.fullmatch(fields["pr"])
        if not pull or "/".join(pull.groups()[:2]) != fields["repo"]:
            return None
        fields["pr"] = pull.group(3)
    return fields if fields["task"] == str(job["id"]) and fields["attempt"] == dispatch.group(2) else None


def label_names(task: dict) -> set[str]:
    """Label titles from a clerk item, whether it lists names or label objects."""
    labels = {str(label.get("title", "")) if isinstance(label, dict) else str(label) for label in task.get("labels") or []}
    names = set()
    for label in labels:
        for prefix in ("openhands", "dev-job"):
            if label.startswith(prefix + "-"):
                label = prefix + ":" + label[len(prefix) + 1:]
                break
        names.add(label)
    return names


class DevJobs:
    def __init__(self, clerk, judge, settings):
        self.clerk = clerk
        self.judge = judge
        self.settings = settings

    def block(self, task_id: str, reason: str, ctx: Context, run: str) -> str:
        self.clerk(
            f"Update Vikunja task {task_id}: add the label dev-job:blocked, and comment 'dev-job: blocked, {reason}'.",
            ctx,
            run,
        )
        return "blocked"

    def plan(self, job: dict, ctx: Context, run: str) -> str:
        """Plan session: Pepper writes the plan into the task, which then queues for dispatch to OpenHands."""
        task_id, description = str(job["id"]), job.get("description") or ""
        repo = REPO_LINE.search(description)
        allowed = [name.strip() for name in self.settings["repo_allowlist"].split(",") if name.strip()]
        if not repo or repo.group(1) not in allowed:
            return self.block(task_id, "the repo line is missing or not on the allowlist", ctx, run)
        profile = PROFILE_LINE.search(description)
        profile_file = PROFILES / f"{profile.group(1)}.md" if profile else None
        if profile_file is not None and not profile_file.is_file():
            return self.block(task_id, f"unknown profile {profile.group(1)}", ctx, run)
        data = {
            "id": task_id,
            "title": job.get("title"),
            "description": description,
            "repo": repo.group(1),
            "profile": profile_file.read_text(encoding="utf-8") if profile_file else "",
        }
        try:
            plan = (self.judge("dev_plan", data, ctx, run, tier="standard").get("plan") or "").strip()
        except RuntimeError as error:
            return self.block(task_id, f"the planner refused: {error}"[:200], ctx, run)
        if not plan:
            return self.block(task_id, "the planner returned no plan", ctx, run)
        self.clerk(
            f"Update Vikunja task {task_id}: add the labels dev-job:planned and openhands:ready, and append this "
            f"text to the end of its description:\n\n{PLAN_MARK}\n{plan[:4000]}",
            ctx,
            run,
        )
        return "planned"

    def check(self, job: dict, ctx: Context, run: str) -> str:
        """Test and validate sessions: wait for green checks on the OpenHands pull request, then ask Pepper for a verdict."""
        task_id, result = str(job["id"]), task_result(job)
        if not result:
            return "implementing"
        marker = f"openhands:reconcile task={task_id} attempt={result['attempt']} head={result['head']}"

        def reconcile(status, action, reason=None):
            comment = f"{marker} status={status}"
            if status in ("blocked", "failure", "closed-unmerged"):
                reason = reason or (result["reason"] if status == "blocked" else status)
                comment += f" reason={reason}"
                action = "remove the labels review and dev-job:validated; " + action
            if job.get("reconcile") == comment:
                return status
            latest = self.clerk(
                f"Return the latest openhands:dispatch comment for Vikunja task {task_id}. "
                "Return each as an item with exactly this field: text.",
                ctx,
                run,
            ).get("items", [])
            current = DISPATCH.fullmatch(((latest[0].get("text") or "").rstrip()) if latest else "")
            if not current or current.group(1) != task_id or current.group(2) != result["attempt"]:
                return "implementing"
            self.clerk(f"Update Vikunja task {task_id}: {action}; comment exactly '{comment}'.", ctx, run)
            return status

        if result["status"] in ("failed", "failure"):
            return reconcile("blocked", f"add the label dev-job:blocked with reason {result['reason']}")
        if result["status"] not in ("success", "done", "completed"):
            return "implementing"
        if result["pr"].isdigit():
            result["pr"] = f"https://github.com/{result['repo']}/pull/{result['pr']}"
        pull = PR_URL.fullmatch(result["pr"])
        if not pull or "/".join(pull.groups()[:2]) != result["repo"]:
            return reconcile("blocked", "add the label dev-job:blocked with reason invalid result pull request")
        owner, repo, number = pull.groups()
        checks = pull_checks(owner, repo, number, result["head"])
        if checks == "merged":
            return reconcile("merged", "mark the task done")
        if checks in ("failure", "closed-unmerged"):
            return reconcile(checks, f"remove the label review; add the label dev-job:blocked with reason {checks}")
        if checks != "success":
            return reconcile(checks, "remove the labels review and dev-job:validated")
        if "dev-job" not in label_names(job) or job.get("reconcile") == f"{marker} status=ready":
            return reconcile("ready", "remove the labels dev-job:blocked and dev-job-blocked; add the label review")
        data = {
            "id": task_id,
            "plan": (job.get("description") or "").split(PLAN_MARK, 1)[-1],
            "pull_request": pull.group(0),
            "checks": checks,
            "diff": pull_diff(owner, repo, number)[:60000],
        }
        try:
            verdict = self.judge("dev_validate", data, ctx, run, tier="standard")
        except RuntimeError as error:
            return reconcile("blocked", "add the label dev-job:blocked", f"the validator refused: {error}"[:200])
        passed = verdict.get("verdict") == "pass"
        if passed and pull_checks(owner, repo, number, result["head"]) != "success":
            return reconcile("pending", "remove the labels review and dev-job:validated")
        action = (
            "remove the labels dev-job:blocked and dev-job-blocked; add the labels review and dev-job:validated"
            if passed else "add the label dev-job:blocked"
        )
        return reconcile("ready" if passed else "blocked", action, verdict.get("reason", "validation failed"))

    def steps(self, ctx: Context, run: str, memory: dict, event: dict) -> dict:
        jobs = self.clerk(
            "List open tasks labelled dev-job or openhands, without duplicates. "
            "Return each as an item with exactly these fields: id, title, description, "
            "labels, dispatch (latest openhands:dispatch comment), result (latest openhands:done or openhands:failed comment), "
            "reconcile (latest openhands:reconcile comment).",
            ctx,
            run,
        ).get("items", [])
        outcomes = {}
        for job in jobs:
            labels = label_names(job)
            if "dev-job:blocked" in labels and not (job.get("dispatch") or job.get("result")):
                continue
            step = self.check if labels & {"dev-job:planned", "openhands"} else self.plan
            try:
                outcomes[str(job["id"])] = step(job, ctx, run)
            except Exception as error:  # one job's failure never stops the others
                emit(ctx, {"event": "dev_job_error", "run": run, "task": str(job.get("id")), "error": type(error).__name__})
                outcomes[str(job.get("id"))] = "error"
        emit(ctx, {"event": "dev_job", "run": run, "outcomes": outcomes})
        return {"jobs": outcomes}
