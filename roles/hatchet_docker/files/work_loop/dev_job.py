"""The dev-job workflow: plan, implement through OpenHands, test, and validate, each stage its own session."""

import os
import re
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path

from hatchet_sdk import Context

from github_audit import PR_URL, pull_diff, pull_state
from merge_policy import excluded_change, excluded_kind
from router_io import emit
from start_rules import REPO_LINE, is_simple
from task_item import change, label_titles, notes, plain, read_tasks, text_sum

OPERATOR_KINDS = ("delete", "firewall", "access", "major")
PROFILES = Path(__file__).resolve().parent / "profiles"
PROFILE_LINE = re.compile(r"profile:\s*([a-z0-9-]+)")
PLAN_MARK = "dev-job plan:"
EARLIER_MARK = "Earlier comments, newest first:"
LOOP_MARKS = ("openhands:", "dev-job", "work-loop ")
REVIEW_MARK = "review findings:"  # no LOOP_MARK, so the next dispatch comment repeats the findings to the coder
MAX_ATTEMPTS = 3
RESULT = re.compile(
    r"openhands:(done|failed) (\S+) task=(\S+) attempt=(\S+) repo=(\S+) head=(\S+) reason=(.+)",
)
DISPATCH = re.compile(r"openhands:dispatch task=(\S+) attempt=(\S+)")
RECONCILE = re.compile(r"openhands:reconcile task=\S+ attempt=\S+ head=(\S+) status=(\S+)")
MAX_DIFF = 200_000  # characters, about 60,000 tokens; the judge never sees a cut diff
RUN_LIMIT = timedelta(minutes=75)  # OpenHands ends a run after 60 minutes


def job_state(task: dict) -> dict:
    """Add the latest dispatch line, its time and plan, and the latest result and reconcile comments that follow it."""
    after: dict[str, str] = {}
    for note in notes(task["id"]):
        text = note["text"]
        if text.startswith("openhands:dispatch "):
            line, dummy, plan = text.partition(EARLIER_MARK)[0].partition("\n")
            return {**task, **after, "dispatch": line, "plan": plan.strip(), "dispatched_at": note["created"]}
        if text.startswith(("openhands:done", "openhands:failed", "openhands:reconcile ")):
            after.setdefault("changed_at", note["created"])
        if text.startswith(("openhands:done", "openhands:failed")):
            after.setdefault("result", text)
        elif text.startswith("openhands:reconcile "):
            after.setdefault("reconcile", text)
    return task


def dispatch_comment(task_id: int, attempt: str) -> str:
    """Start one attempt. The comment carries the latest plan and the other comments, because OpenHands reads no comment."""
    found = notes(task_id)
    planner = os.environ["WORK_LOOP_VIKUNJA_USER"]  # nobody else can send the coder a plan
    parts = [note["text"] for note in found if note["author"] == planner and note["text"].startswith(PLAN_MARK)][:1]
    if earlier := [note["text"] for note in found if not note["text"].startswith(LOOP_MARKS)]:
        parts.append(f"{EARLIER_MARK}\n" + "\n---\n".join(earlier)[:4000])
    line = f"openhands:dispatch task={task_id} attempt={attempt}"
    return f"<pre>{escape(chr(10).join([line, *parts]), quote=False)}</pre>" if parts else line


def is_running(job: dict) -> bool:
    """Running means dispatched within RUN_LIMIT, with no result for that dispatch."""
    if not job.get("dispatch") or task_result(job):
        return False
    return datetime.now(UTC) - datetime.fromisoformat(job["dispatched_at"]) < RUN_LIMIT


def task_result(job: dict) -> dict | None:
    """Accept only the latest dispatch result; reason=(.+) rejects an empty reason on purpose."""
    dispatch = DISPATCH.fullmatch((job.get("dispatch") or "").strip())
    result = RESULT.fullmatch((job.get("result") or "").strip())
    if not dispatch or dispatch.group(1) != str(job["id"]):
        return None
    if not result and (job.get("result") or "").startswith("openhands:failed"):
        # A failure in free text still ends the run.
        reason = job["result"].removeprefix("openhands:failed").strip()[:200] or "no reason given"
        return {"status": "failed", "attempt": dispatch.group(2), "head": "none", "reason": reason}
    if not result:
        return None
    fields = dict(zip(("status", "pr", "task", "attempt", "repo", "head", "reason"), result.groups()))
    if fields["pr"] != "none":
        pull = PR_URL.fullmatch(fields["pr"])
        if not pull or "/".join(pull.groups()[:2]) != fields["repo"]:
            return None
        fields["pr"] = pull.group(3)
    return fields if fields["task"] == str(job["id"]) and fields["attempt"] == dispatch.group(2) else None


class DevJobs:
    def __init__(self, judge, repos):
        self.judge = judge
        self.repos = repos

    def block(self, job: dict, reason: str) -> str:
        change(job["id"], add=["dev-job:blocked"], remove=["approved"], comment=f"dev-job: blocked, {reason}")
        return "blocked"

    def plan(self, job: dict, ctx: Context, run: str) -> str:
        """Plan session: the model's plan goes into a comment, and the task queues for dispatch to OpenHands."""
        description = job.get("description") or ""
        named = REPO_LINE.search(plain(description))
        if named and named.group(1) not in self.repos:
            emit(ctx, {"event": "refused", "run": run, "task": job["id"], "kind": "repository", "by": "allowlist"})
            return self.block(job, "the repository on its repo line is not on the allowlist")
        profile = PROFILE_LINE.search(description)
        profile_file = PROFILES / f"{profile.group(1)}.md" if profile else None
        if profile_file is not None and not profile_file.is_file():
            return self.block(job, f"unknown profile {profile.group(1)}")
        data = {
            "id": job["id"],
            "title": job.get("title"),
            "description": description,
            "repo": named.group(1) if named else "",
            "profile": profile_file.read_text(encoding="utf-8") if profile_file else "",
        }
        answer = self.judge("dev_plan", data, ctx, run)
        plan, repo = answer["plan"].strip(), data["repo"] or answer["repo"]
        kind, asked = answer["excluded"], f"{job.get('title')}\n{description}"
        words = excluded_kind(plain(asked), OPERATOR_KINDS) or excluded_kind(plain(f"{asked}\n{plan}"), OPERATOR_KINDS)
        if repo not in self.repos:
            refused = {"kind": "repository", "by": "allowlist"}
        elif kind != "none":
            refused = {"kind": kind, "by": "planner"}
        elif words:
            refused = {"kind": words, "by": "words"}
        else:
            refused = {} if plan else {"kind": "no-plan", "by": "planner"}
        if refused:
            emit(ctx, {"event": "refused", "run": run, "task": job["id"], **refused})
        if not plan or repo not in self.repos:
            return self.block(job, f"the planner refused: {answer['reason']}"[:200])
        title = " ".join(answer["title"].split())
        summary = " ".join(answer["summary"].split())
        text = f"{PLAN_MARK}\nrepo: {repo}\ntitle: {title}\nsummary: {summary}\n{plan[:4000]}"
        # The plan is on the task before the label lets a dispatch start.
        change(job["id"], comment=f"<pre>{escape(text, quote=False)}</pre>")
        change(job["id"], add=["dev-job:planned", "openhands:ready"])
        if kind != "none":
            change(job["id"], add=["operator:step"], comment=f"dev-job: not started, a change of the kind {kind} waits for the operator")
        elif not words and is_simple(job, repo):
            change(job["id"], add=["approved"], comment=f"work-loop ok: simple by the loop text={text_sum(job)}")
        return "planned"

    def check(self, job: dict, ctx: Context, run: str) -> str:
        """Test and validate sessions: send the coder what keeps its pull request from a merge, then ask for a verdict."""
        result = task_result(job)
        if not result:
            if not job.get("dispatch") or is_running(job) or "dev-job:blocked" in label_titles(job):
                return "implementing"
            return self.block(job, "OpenHands sent no result for this run")
        head = result["head"]

        def reconcile(status: str, reason: str = "", validated: bool = False, findings: str = "") -> str:
            """Record the status once: labels first, then the comment that keeps the next run from repeating it."""
            line = f"openhands:reconcile task={job['id']} attempt={result['attempt']} head={head} status={status}"
            if (job.get("reconcile") or "").startswith(line):
                return status
            if job_state(job).get("dispatch") != job["dispatch"]:
                return "implementing"
            add, remove = [], ["review", "dev-job:validated"]
            if status in ("blocked", "failure", "closed-unmerged"):
                add, remove = ["dev-job:blocked"], [*remove, "approved"]
            elif status == "retry":
                add, remove = ["openhands:ready"], [*remove, "dev-job:blocked"]
            elif status == "ready":
                add = ["review", *(["dev-job:validated"] if validated else [])]
                remove = ["dev-job:blocked", "openhands:ready"]
            elif status == "merged":  # the task stays open: only its reader knows whether a rollout or a proof is missing
                add, remove = ["check:stale"], [*remove, "openhands:ready", "approved"]
            if findings:  # before the label, so a dispatch that follows the label carries the findings
                change(job["id"], comment=f"<pre>{escape(findings, quote=False)}</pre>")
            change(
                job["id"],
                add=add,
                remove=remove,
                comment=line + (f" reason={reason}" if reason else ""),
            )
            return status

        def send_back(found: list[str]) -> str:
            """Queue the task again with the findings, or block it when its attempts are used up."""
            reason = found[0].splitlines()[0]
            if sum(note["text"].startswith("openhands:dispatch ") for note in notes(job["id"])) >= MAX_ATTEMPTS:
                return reconcile("blocked", reason)
            return reconcile("retry", reason, findings="\n".join([f"{REVIEW_MARK} {url}", *found]))

        if result["status"] == "failed":
            return reconcile("blocked", result["reason"])
        if result["pr"] == "none":
            return reconcile("blocked", "the result names no pull request")
        last = RECONCILE.match(job.get("reconcile") or "")
        judged, written = last.groups() if last else ("", "")
        if result["repo"] not in self.repos:
            if written != "blocked":
                emit(ctx, {"event": "refused", "run": run, "task": job["id"], "kind": "repository", "by": "allowlist"})
            return reconcile("blocked", "the result names a repository that is not on the allowlist")
        owner, repo = result["repo"].split("/")
        url = f"https://github.com/{owner}/{repo}/pull/{result['pr']}"
        if written == "merged":
            return written
        state, found, head = pull_state(owner, repo, result["pr"])
        if state == "unknown":
            return written or "pending"
        if state in ("merged", "closed-unmerged"):
            return reconcile(state)
        if judged != head:  # others bring the base branch in: every head gets its own answer
            written = ""
        if written in ("blocked", "retry"):
            return written
        if state == "repair":
            return send_back(found)
        if state != "success":
            return reconcile(state, "; ".join(found))
        if written == "ready":
            return written
        if "dev-job" not in label_titles(job):
            return reconcile("ready")
        diff = pull_diff(owner, repo, result["pr"])
        if len(diff) > MAX_DIFF:
            return reconcile("blocked", f"a person compares the diff with the plan, it has {len(diff)} characters")
        data = {"id": job["id"], "plan": job["plan"], "pull_request": url, "checks": state, "diff": diff}
        verdict = self.judge("dev_validate", data, ctx, run)
        if verdict["verdict"] != "pass":
            return send_back([verdict["reason"]])
        if pull_state(owner, repo, result["pr"])[::2] != ("success", head):
            return reconcile("pending")
        found = {"diff": excluded_change(diff, result["repo"]), "reviewer": verdict["excluded"].replace("none", "")}
        for source, kind in found.items():
            if kind:
                emit(ctx, {"event": "refused", "run": run, "task": job["id"], "kind": kind, "by": source, "pull_request": url})
                return reconcile("ready", f"a person merges it, the diff shows a change of the kind {kind}")
        return reconcile("ready", validated=True)

    def step(self, task_id: int, ctx: Context, run: str) -> dict:
        try:
            job = job_state(read_tasks([task_id])[0])
            labels = set(label_titles(job))
            if "dev-job:blocked" in labels and not job.get("dispatch"):
                return {"task": task_id, "outcome": "skipped"}
            step = self.check if labels & {"dev-job:planned", "openhands"} else self.plan
            return {"task": task_id, "outcome": step(job, ctx, run)}
        except Exception as error:
            emit(ctx, {"event": "dev_job_error", "run": run, "task": task_id, "error": f"{type(error).__name__}: {error}"[:300]})
            raise
