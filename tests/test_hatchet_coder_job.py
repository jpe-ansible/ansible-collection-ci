"""Tests of the coder workflow: which tasks it takes, what the sandbox reads, and how an attempt ends."""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace

import pytest
from hatchet_work_loop_support import FakeContext, LoopVikunja, ready

ATTEMPT = {
    "task": 7, "attempt": "a", "repo": "o/r", "title": "feat: add it", "summary": "Adds it.", "plan": "Goal: add it.",
    "until": "2999-01-01T00:00:00+00:00",
}


@pytest.fixture
def coder_job(work_loop, monkeypatch):
    module = sys.modules["coder_job"]
    monkeypatch.setattr(module, "AREAS", {"agents": {"repositories": ["o/r"]}})
    return module


@pytest.fixture
def vikunja(coder_job, monkeypatch):
    fake = LoopVikunja(ready(7))
    monkeypatch.setattr(sys.modules["task_item"], "api", fake)
    sys.modules["task_item"].label_id.cache_clear()
    return fake


def parsed(vikunja):
    """Read the latest comment the way the dev-job workflow does."""
    job = {"id": 7, "dispatch": "openhands:dispatch task=7 attempt=a", "result": vikunja.texts(7)[0]}
    return sys.modules["dev_job"].task_result(job)


def test_dispatch_starts_the_coder_only_for_the_repository_at_the_head_of_the_plan(loop, coder_job, monkeypatch):
    starts = []
    monkeypatch.setattr(coder_job.coder, "run", lambda job, wait_for_result: starts.append(job), raising=False)
    plan = "<pre>dev-job plan:\nrepo: {}\ntitle: feat: add it\nsummary: Adds it.\nGoal: add it.\nrepo: o/r</pre>"
    vikunja = LoopVikunja(ready(2, [plan.format("o/r")]), ready(3, [plan.format("o/other")]))

    assert loop("dispatch", vikunja)["dispatched"] == [2, 3]

    assert [(job["task"], job["repo"], job["title"]) for job in starts] == [(2, "o/r", "feat: add it")]
    assert starts[0]["plan"].startswith("Goal: add it.")
    assert f"attempt={starts[0]['attempt']}\n" in vikunja.texts(2)[0]


def test_the_brief_holds_the_plan_the_checks_and_then_the_pinned_skill(coder_job, monkeypatch):
    skill = {"source": "git+https://github.com/maker/skills@c0ffee", "path": "skills/tidy"}
    coder_job.AREAS["agents"] |= {"skills": [skill], "checks": ["pytest -q"]}
    monkeypatch.setattr(coder_job, "github_read", lambda path, kind: f"{path} {kind}".encode())
    monkeypatch.setattr(coder_job.sandbox, "start", lambda repo, brief: [repo, *brief.splitlines()[-5:]])

    text = "maker/skills/contents/skills/tidy/SKILL.md?ref=c0ffee .raw+json"
    assert coder_job.coder_start(ATTEMPT, FakeContext())["job"] == [
        "o/r", "Goal: add it.", "Checks:", "- pytest -q", "Documentation:", text,
    ]


@pytest.mark.parametrize(
    ("answer", "status", "reason"),
    [
        ({"state": "succeeded", "output": "patch"}, "done", "patch published"),
        ({"state": "succeeded", "output": ""}, "failed", "the sandbox job ended as succeeded without a patch"),
        ({"state": "failed", "reason": "stopped\nearly"}, "failed", "stopped early"),
    ],
)
def test_a_finished_job_leaves_a_result_that_the_dev_job_reads(coder_job, vikunja, monkeypatch, answer, status, reason):
    monkeypatch.setattr(coder_job.sandbox, "status", lambda _job: answer)
    monkeypatch.setattr(coder_job.sandbox, "publish", lambda *_args: ("https://github.com/o/r/pull/3", "abc"))

    assert coder_job.coder_check({**ATTEMPT, "job": "j-0123456789abcdef"}, FakeContext())["ended"]

    assert (parsed(vikunja)["status"], parsed(vikunja)["reason"]) == (status, reason)
    coder_job.coder_check({**ATTEMPT, "job": "j-0123456789abcdef"}, FakeContext())
    assert sum(text.startswith(f"openhands:{status}") for text in vikunja.texts(7)) == 1, "a retry writes no second result"


@pytest.mark.parametrize(("error", "reason"), [(RuntimeError("no login"), "no login"), (None, "longer than 1:00:00")])
def test_an_error_and_a_timeout_both_end_the_attempt_as_failed(coder_job, vikunja, monkeypatch, error, reason):
    async def start(_input):
        if error:
            raise error
        return {"job": "j-0123456789abcdef"}

    async def check(input):
        return coder_job.coder_check(input, FakeContext())

    monkeypatch.setattr(coder_job.coder_start, "aio_run", start, raising=False)
    monkeypatch.setattr(coder_job.coder_check, "aio_run", check, raising=False)
    monkeypatch.setattr(coder_job.sandbox, "status", lambda _job: {"state": "running"})

    result = asyncio.run(coder_job.coder({**ATTEMPT, "until": "2026-01-01T00:00:00+00:00"}, SimpleNamespace(aio_sleep_for=lambda _time: asyncio.sleep(0))))

    assert result["status"] == parsed(vikunja)["status"] == "failed" and reason in parsed(vikunja)["reason"]


def test_a_coder_that_does_not_start_ends_the_attempt_for_good(coder_job, vikunja, monkeypatch):
    def run(_attempt, wait_for_result):
        raise ConnectionError

    monkeypatch.setattr(coder_job.coder, "run", run, raising=False)
    plan = "openhands:dispatch task=7 attempt=a\ndev-job plan:\nrepo: o/r\ntitle: feat: add it\nsummary: Adds it.\nGoal."

    coder_job.start_coder(7, plan, FakeContext())

    assert parsed(vikunja)["reason"] == "the coder did not start: ConnectionError"

    monkeypatch.setattr(coder_job.sandbox, "publish", lambda *_args: pytest.fail("a failed attempt publishes nothing"))
    monkeypatch.setattr(coder_job.sandbox, "status", lambda _job: {"state": "succeeded", "output": "patch"})
    assert coder_job.coder_check({**ATTEMPT, "job": "j-0123456789abcdef"}, FakeContext())["ended"]
