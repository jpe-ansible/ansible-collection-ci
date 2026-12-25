"""Unit tests for the Hatchet dev-job workflow."""

import sys

import pytest

from hatchet_work_loop_support import LoopVikunja, loop, utc, work_loop  # noqa: F401

PLAN = "dev-job plan:\nrepo: o/r\n1. Add the pack &amp; test it."
DISPATCH = f"<pre>openhands:dispatch task=7 attempt=a\n{PLAN}</pre>"
DONE = "openhands:done https://github.com/o/r/pull/3 task=7 attempt=a repo=o/r head=abc reason=ok"
FAILED = "openhands:failed none task=7 attempt=a repo=o/r head=none reason=test command failed"
MARK = "openhands:reconcile task=7 attempt=a head=abc status="


def job(*comments, labels=("dev-job", "dev-job:planned", "openhands"), description="Build it."):
    return {"id": 7, "title": "Add a pack", "labels": labels, "description": description, "comments": comments}


def new(description):
    return job(labels=("dev-job",), description=description)


@pytest.fixture
def github(work_loop, monkeypatch):  # noqa: F811
    """Set what GitHub says about the pull request, one state per question; the last one stays. `found` comes with each."""
    module = sys.modules["dev_job"]
    monkeypatch.setattr(module, "pull_diff", lambda *args: "diff --git a/x b/x")

    def answer(*states, found=(), head="abc"):
        left = list(states)
        monkeypatch.setattr(module, "pull_state", lambda *args: (left.pop(0) if len(left) > 1 else left[0], list(found), head))

    return answer


@pytest.mark.parametrize(("description", "repo"), [
    ("<p>repo: o/r</p>\nprofile: cribl-pack-build\nBuild *it*.", "o/r"),
    ("profile: cribl-pack-build\nBuild *it*.", "o/other"),
])
def test_a_job_is_planned_for_its_own_repository_or_the_one_the_planner_names(loop, description, repo):
    vikunja = LoopVikunja(new(description))

    assert loop("dev_job_run", vikunja, dev_plan={"plan": "1. Add <x>.", "repo": "o/other"}) == {"jobs": {7: "planned"}}

    assert vikunja.texts(7) == [f"<pre>dev-job plan:\nrepo: {repo}\n1. Add &lt;x&gt;.</pre>"]
    assert vikunja.tasks[7]["description"] == description
    assert vikunja.titles(7) == {"dev-job", "dev-job:planned", "openhands:ready"}
    assert vikunja.writes[0][1].endswith("/comments")
    assert "cribl-pack-build" in loop.model.asked[0][1]["profile"]
    assert loop.module.DECISIONS["dev_plan"]["schema"]["properties"]["repo"]["enum"] == ["o/r", "o/other"]


@pytest.mark.parametrize("description", ["repo: x/y", "repo: o/r\nprofile: missing"])
def test_a_job_that_cannot_be_planned_is_blocked_once_without_a_judgment(loop, description):
    vikunja = LoopVikunja(new(description))
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "blocked"}}
    assert loop.model.asked == [] and vikunja.titles(7) == {"dev-job", "dev-job:blocked"}
    assert loop("dev_job_run", vikunja) == {"jobs": {}}
    assert len(vikunja.texts(7)) == 1


@pytest.mark.parametrize("answer", [{"plan": " ", "repo": "o/r"}, {"plan": "1. Do it.", "repo": "x/y"}])
def test_an_empty_plan_or_a_foreign_repository_blocks_with_the_planners_reason(loop, answer):
    vikunja = LoopVikunja(new("Do it."))
    assert loop("dev_job_run", vikunja, dev_plan={**answer, "reason": "names no change"}) == {"jobs": {7: "blocked"}}
    assert vikunja.texts(7) == ["dev-job: blocked, the planner refused: names no change"]


def test_a_failed_model_call_fails_the_run_after_the_other_jobs_finish(loop):
    vikunja = LoopVikunja(new("repo: o/r"), {"id": 8, "labels": ["dev-job"], "description": "repo: x/y"})
    with pytest.raises(RuntimeError, match=r"\[7\]"):
        loop("dev_job_run", vikunja)
    assert vikunja.titles(7) == {"dev-job"} and "dev-job:blocked" in vikunja.titles(8)


@pytest.mark.parametrize(("verdict", "outcome", "label"), [
    ("pass", "ready", "dev-job:validated"), ("fail", "retry", "openhands:ready"),
])
def test_green_checks_lead_to_one_verdict_per_head(loop, github, verdict, outcome, label):
    vikunja = LoopVikunja(job(DISPATCH, DONE))
    github("success")
    answer = {"verdict": verdict, "reason": "compared with the plan"}

    assert loop("dev_job_run", vikunja, dev_validate=answer) == {"jobs": {7: outcome}}

    data = loop.model.asked[0][1]
    assert data["plan"] == "dev-job plan:\nrepo: o/r\n1. Add the pack & test it." and data["diff"].startswith("diff --git")
    assert label in vikunja.titles(7) and ("review" in vikunja.titles(7)) is (verdict == "pass")
    assert vikunja.texts(7)[0].startswith(MARK + outcome)
    vikunja.writes.clear()
    assert loop("dev_job_run", vikunja) == {"jobs": {7: outcome}}
    assert vikunja.writes == [] and loop.model.asked == []


def test_a_failing_verdict_writes_the_findings_first_and_retries_the_head_once(loop, github):
    vikunja = LoopVikunja(job(DISPATCH, DONE))
    github("success")
    answer = {"verdict": "fail", "reason": "no test for <pack> & no doc"}

    assert loop("dev_job_run", vikunja, dev_validate=answer) == {"jobs": {7: "retry"}}

    assert [path for _method, path, _body in vikunja.writes] == [
        "v1/tasks/7/comments", "v1/tasks/7/labels", "v1/tasks/7/comments",
    ]
    assert vikunja.texts(7)[1] == (
        "<pre>review findings: https://github.com/o/r/pull/3\nno test for &lt;pack&gt; &amp; no doc</pre>"
    )
    assert vikunja.texts(7)[0] == MARK + "retry reason=" + answer["reason"]
    assert vikunja.titles(7) == {"dev-job", "dev-job:planned", "openhands", "openhands:ready"}
    vikunja.writes.clear()
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "retry"}}
    assert vikunja.writes == [] and loop.model.asked == []


def test_what_keeps_a_ready_pull_request_from_a_merge_goes_back_to_the_coder(loop, github):
    labels = ("dev-job", "openhands", "review", "dev-job:validated", "dev-job:blocked")
    vikunja = LoopVikunja(job(DISPATCH, DONE, MARK + "ready", labels=labels))
    github("repair", found=["check failed: ci\nlog", "merge conflict with develop"])

    assert loop("dev_job_run", vikunja) == {"jobs": {7: "retry"}}

    assert vikunja.titles(7) == {"dev-job", "openhands", "openhands:ready"} and loop.model.asked == []
    assert vikunja.texts(7)[:2] == [
        MARK + "retry reason=check failed: ci",
        "<pre>review findings: https://github.com/o/r/pull/3\ncheck failed: ci\nlog\nmerge conflict with develop</pre>",
    ]


@pytest.mark.parametrize("written", ["pending", "retry", "blocked", "ready"])
def test_a_head_that_others_moved_gets_its_own_answer(loop, github, written):
    labels = ("dev-job", "openhands", "openhands:ready", "dev-job:blocked")
    vikunja = LoopVikunja(job(DISPATCH, DONE, MARK + written, labels=labels))
    github("success", head="def")
    assert loop("dev_job_run", vikunja, dev_validate={"verdict": "pass"}) == {"jobs": {7: "ready"}}
    assert vikunja.texts(7)[0] == MARK.replace("head=abc", "head=def") + "ready"
    assert vikunja.titles(7) == {"dev-job", "openhands", "review", "dev-job:validated"}


def test_a_diff_too_long_for_the_judge_goes_to_a_person(loop, github, monkeypatch):
    vikunja = LoopVikunja(job(DISPATCH, DONE))
    github("success")
    monkeypatch.setattr(sys.modules["dev_job"], "pull_diff", lambda *args: "x" * 200_001)
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "blocked"}} and loop.model.asked == []
    assert "200001 characters" in vikunja.texts(7)[0]


@pytest.mark.parametrize("written", ["ready", "retry", "blocked"])
def test_nothing_is_written_while_github_has_no_answer(loop, github, written):
    vikunja = LoopVikunja(job(DISPATCH, DONE, MARK + written))
    github("unknown")
    assert loop("dev_job_run", vikunja) == {"jobs": {7: written}} and vikunja.writes == []


def test_the_next_dispatch_comment_carries_the_findings_to_the_coder(loop, github):
    vikunja = LoopVikunja(job(DISPATCH, DONE))
    github("success")
    loop("dev_job_run", vikunja, dev_validate={"verdict": "fail", "reason": "no test"})

    loop("dispatch", vikunja)

    assert vikunja.texts(7)[0].startswith("<pre>openhands:dispatch task=7 attempt=")
    assert vikunja.texts(7)[0].endswith(
        "Earlier comments, newest first:\nreview findings: https://github.com/o/r/pull/3\nno test</pre>"
    )


def test_a_merge_after_the_retry_takes_the_task_out_of_the_queue(loop, github):
    vikunja = LoopVikunja(job(DISPATCH, DONE))
    github("success")
    loop("dev_job_run", vikunja, dev_validate={"verdict": "fail", "reason": "no test"})
    github("merged")

    assert loop("dev_job_run", vikunja) == {"jobs": {7: "merged"}}

    assert vikunja.titles(7) == {"dev-job", "dev-job:planned", "openhands", "check:stale"}
    assert loop("dispatch", vikunja)["dispatched"] == []


def test_the_third_failing_verdict_blocks_the_job_with_its_reason(loop, github):
    earlier = DISPATCH.replace("attempt=a", "attempt=old")
    vikunja = LoopVikunja(job(earlier, earlier, DISPATCH, DONE))
    github("success")

    assert loop("dev_job_run", vikunja, dev_validate={"verdict": "fail", "reason": "no test"}) == {"jobs": {7: "blocked"}}

    assert vikunja.texts(7)[0] == MARK + "blocked reason=no test"
    assert "dev-job:blocked" in vikunja.titles(7) and "openhands:ready" not in vikunja.titles(7)
    assert "review findings" not in "\n".join(vikunja.texts(7))


def test_a_dispatch_during_the_verdict_stops_the_findings_and_the_retry(loop, github, monkeypatch):
    vikunja = LoopVikunja(job(DISPATCH, DONE))
    github("success")

    def diff(*args):
        vikunja.comments[7].insert(0, {"comment": "openhands:dispatch task=7 attempt=b", "created": utc()})
        return "diff --git a/x b/x"

    monkeypatch.setattr(sys.modules["dev_job"], "pull_diff", diff)
    assert loop("dev_job_run", vikunja, dev_validate={"verdict": "fail", "reason": "no test"}) == {"jobs": {7: "implementing"}}
    assert vikunja.writes == []


def test_a_task_without_a_plan_is_ready_without_a_verdict_and_stays_open_after_the_merge(loop, github):
    vikunja = LoopVikunja(job(DISPATCH, DONE, labels=("openhands", "dev-job:blocked")))
    github("success")
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "ready"}}
    assert vikunja.titles(7) == {"openhands", "review"}
    github("merged")
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "merged"}}
    assert vikunja.tasks[7]["done"] is False and vikunja.titles(7) == {"openhands", "check:stale"}
    github("closed-unmerged")
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "merged"}}


@pytest.mark.parametrize("state", ["pending", "failure", "closed-unmerged"])
def test_every_other_pull_request_state_takes_the_review_label_back(loop, github, state):
    vikunja = LoopVikunja(job(DISPATCH, DONE, MARK + "ready", labels=("dev-job", "openhands", "review", "dev-job:validated")))
    github(state)
    assert loop("dev_job_run", vikunja) == {"jobs": {7: state}}
    blocked = {"dev-job:blocked"} if state in ("failure", "closed-unmerged") else set()
    assert vikunja.titles(7) == {"dev-job", "openhands"} | blocked
    assert vikunja.texts(7)[0].startswith(MARK + state)


def test_checks_that_turn_during_the_verdict_leave_the_job_pending(loop, github):
    vikunja = LoopVikunja(job(DISPATCH, DONE))
    github("success", "failure")
    assert loop("dev_job_run", vikunja, dev_validate={"verdict": "pass"}) == {"jobs": {7: "pending"}}
    assert "review" not in vikunja.titles(7)


@pytest.mark.parametrize(("result", "reason"), [
    (FAILED, "test command failed"), ("openhands:failed The login was refused.", "The login was refused."),
])
def test_a_failed_run_blocks_the_job_once_with_its_reason(loop, result, reason):
    vikunja = LoopVikunja(job(DISPATCH, result))
    for _ in range(2):
        assert loop("dev_job_run", vikunja) == {"jobs": {7: "blocked"}}
    assert vikunja.texts(7)[0] == f"openhands:reconcile task=7 attempt=a head=none status=blocked reason={reason}"
    assert len(vikunja.texts(7)) == 3 and "dev-job:blocked" in vikunja.titles(7)


@pytest.mark.parametrize("result", [
    DONE.replace("task=7", "task=8"),
    DONE.replace("attempt=a", "attempt=b"),
    DONE.replace("reason=ok", "reason="),
    DONE.replace("o/r/pull", "x/y/pull"),
    "openhands:done https://github.com/o/r/pull/3",
    DONE + "\nafter",
])
def test_a_result_that_does_not_match_the_dispatch_is_ignored(loop, result):
    vikunja = LoopVikunja(job(DISPATCH, result))
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "implementing"}}
    assert vikunja.writes == []


def test_a_foreign_repository_blocks_the_job_before_github_is_asked(loop):
    vikunja = LoopVikunja(job(DISPATCH, DONE.replace("o/r", "evil/r")))
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "blocked"}}
    assert "not on the allowlist" in vikunja.texts(7)[0]


def test_a_run_without_a_result_blocks_the_job_once_after_the_run_limit(loop):
    vikunja = LoopVikunja(job((DISPATCH, utc(hours=2))))
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "blocked"}}
    loop("dev_job_run", vikunja)
    assert vikunja.texts(7) == ["dev-job: blocked, OpenHands sent no result for this run", DISPATCH]
    assert "dev-job:blocked" in vikunja.titles(7)


def test_only_comments_after_the_latest_dispatch_count(loop):
    vikunja = LoopVikunja(job(DISPATCH, FAILED, "openhands:dispatch task=7 attempt=b"))
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "implementing"}}


def test_a_dispatch_during_the_check_stops_the_write(loop, monkeypatch):
    vikunja = LoopVikunja(job(DISPATCH, DONE))

    def state(*args):
        vikunja.comments[7].insert(0, {"comment": "openhands:dispatch task=7 attempt=b", "created": utc()})
        return "failure", ["no result from the review"], "abc"

    monkeypatch.setattr(sys.modules["dev_job"], "pull_state", state)
    assert loop("dev_job_run", vikunja) == {"jobs": {7: "implementing"}}
    assert vikunja.writes == []
