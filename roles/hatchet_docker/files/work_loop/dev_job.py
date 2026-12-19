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


def label_names(task: dict) -> set[str]:
    """Label titles from a clerk item, whether it lists names or label objects."""
    return {str(label.get("title", "")) if isinstance(label, dict) else str(label) for label in task.get("labels") or []}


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
            f"Update Vikunja task {task_id}: add the labels dev-job:planned and openhands-ready, and append this "
            f"text to the end of its description:\n\n{PLAN_MARK}\n{plan[:4000]}",
            ctx,
            run,
        )
        return "planned"

    def check(self, job: dict, ctx: Context, run: str) -> str:
        """Test and validate sessions: wait for green checks on the OpenHands pull request, then ask Pepper for a verdict."""
        task_id, result = str(job["id"]), job.get("result") or ""
        if result.startswith("openhands:failed"):
            return self.block(task_id, "the implementation run failed", ctx, run)
        pull = PR_URL.search(result)
        if not pull:
            return "implementing"
        owner, repo, number = pull.groups()
        checks = pull_checks(owner, repo, number)
        if checks != "success":
            return f"testing: {checks}"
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
            return self.block(task_id, f"the validator refused: {error}"[:200], ctx, run)
        passed = verdict.get("verdict") == "pass"
        self.clerk(
            f"Update Vikunja task {task_id}: add the label {'dev-job:validated' if passed else 'dev-job:blocked'}, "
            f"and comment 'dev-job validate: {'pass' if passed else 'fail'} {pull.group(0)}: {verdict.get('reason', '')}'.",
            ctx,
            run,
        )
        return "validated" if passed else "blocked"

    def steps(self, ctx: Context, run: str, memory: dict, event: dict) -> dict:
        jobs = self.clerk(
            "List open tasks labelled dev-job. Return each as an item with exactly these fields: id, title, description, "
            "labels, result (the text of its latest comment starting 'openhands:done' or 'openhands:failed', or empty).",
            ctx,
            run,
        ).get("items", [])
        outcomes = {}
        for job in jobs:
            labels = label_names(job)
            if labels & {"dev-job:validated", "dev-job:blocked"}:
                continue
            step = self.check if "dev-job:planned" in labels else self.plan
            try:
                outcomes[str(job["id"])] = step(job, ctx, run)
            except Exception as error:  # one job's failure never stops the others
                emit(ctx, {"event": "dev_job_error", "run": run, "task": str(job.get("id")), "error": type(error).__name__})
                outcomes[str(job.get("id"))] = "error"
        emit(ctx, {"event": "dev_job", "run": run, "outcomes": outcomes})
        return {"jobs": outcomes}
