"""Tests of the delivery workflow: one path from a passing verdict to a proven live change, and every reason to stop."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import sys
from types import SimpleNamespace

import pytest
from hatchet_work_loop_support import DIFF, FakeContext, LoopVikunja, approval

CHANGED = "TASK [app : Write the file] ***\n--- before\n+++ after\nchanged: [host]\n\n"
OTHER = "TASK [app : Stamp the run] ***\nchanged: [host]\n\n"
SAME = "PLAY [Deploy] ***\n\nTASK [app : Read the version] ***\nok: [host]\n\n"
HANDLER = "RUNNING HANDLER [app : Restart it] ***\nchanged: [host]\n\n"
DONE = CHANGED.replace("changed:", "ok:")
RECAP = "PLAY RECAP ***\nhost : ok=3 changed=1\n"
TEXT = "repo: o/r\nproof: app_build_info{version=~\".+\"}\nconverge: apps-site"
MERGED = "status=merged reason=delivery runs"


class World:
    """Answers for GitHub, the metrics server and the job server, and holds what the loop did to them."""

    def __init__(self):
        self.proof = [[], ["1"]]  # the first answer comes before the merge
        self.health = ["1"]
        self.state = ("success", [], "abc")
        self.diff = DIFF
        self.releases = [{"tag_name": "v1", "html_url": "https://github.com/o/r/releases/v1", "status": "behind"},
                         {"tag_name": "v2", "html_url": "https://github.com/o/r/releases/v2", "status": "ahead"}]
        self.runs = []
        self.ends = {"check": "success", "converge": "success"}
        self.verdict, self.judged = "pass", []
        # the check runs before and after the converge
        self.shown = [SAME + CHANGED + OTHER + HANDLER + RECAP, SAME + DONE + OTHER.replace("changed:", "ok:") + RECAP]
        self.converged = None  # the output of the converge, when it is not that of the first check run
        self.merges, self.starts = [], []

    def bao_read(self, path):
        if path.startswith("github-merge/"):
            return {"token": "merge-token"}
        return {"data": {
            "secret/data/apps/metrics-reader": {"metrics_reader_token": "metrics-token"},
            "int/data/semaphore/work-loop/ro": {"SEMAPHORE_WORK_LOOP_RO_HOOK_KEY": "hook-key"},
            "config/data/semaphore/work-loop": {
                f"apps-site/{kind}": {"url": f"https://jobs.example/{kind}", "project_id": 2}
                for kind in ("check", "converge")
            },
        }[path]}

    def http_json(self, url, key, body=None, method=None):
        if "/api/v1/query" in url:
            assert key == "metrics-token"
            values = self.health if "query=up" in url else self.proof.pop(0) if len(self.proof) > 1 else self.proof[0]
            return {"data": {"result": [{"value": [0, value]} for value in values]}}
        if url.endswith("/merge"):
            self.merges.append((key, body, method))
            return {"sha": "merged"}
        assert url == "https://router.example/mcp-rest/tools/call" and body["server_id"] == "semaphore_write"
        assert body["arguments"]["project_id"] == 2
        run = body["arguments"]["task_id"]
        kind, output = self.runs[run - 6], self.shown[self.runs[: run - 5].count("check") - 1]
        if kind == "converge" and self.converged:
            output = self.converged
        answer = json.dumps({"status": self.ends[kind]}) if body["name"] == "get_task" else output
        return {"content": [{"type": "text", "text": answer}]}

    def github_json(self, path):
        if path.endswith("/releases/latest"):
            self.release = self.releases.pop(0) if len(self.releases) > 1 else self.releases[0]
            return self.release
        assert path == f"o/r/compare/merged...{self.release['tag_name']}"
        return {"status": self.release["status"]}

    def urlopen(self, request, timeout):
        assert request.headers["X-signature"] == hmac.new(b"hook-key", request.data, hashlib.sha256).hexdigest()
        kind = request.full_url.rsplit("/", 1)[1]
        self.starts.append(kind)
        self.runs.append(kind)
        reply = io.BytesIO()
        reply.headers = {"X-Semaphore-Task-ID": str(5 + len(self.runs))} if self.ends[kind] else {}
        return reply


@pytest.fixture
def deliver(work_loop, monkeypatch):
    """Run one delivery of task 7 in a world that the test may change first."""
    module, world = sys.modules["delivery"], World()
    area = {"repositories": ["o/r"], "converge": "other-site", "proof": {"query": "up", "expected": 1}}
    monkeypatch.setitem(sys.modules["coder_job"].AREAS, "apps", area)
    monkeypatch.setenv("WORK_LOOP_METRICS_URL", "https://metrics.example")
    monkeypatch.setenv("LLM_ROUTER_BASE_URL", "https://router.example/v1")
    monkeypatch.setenv("WORK_LOOP_ROUTER_KEY", "router-key")
    for name in ("bao_read", "http_json", "github_json"):
        monkeypatch.setattr(module, name, getattr(world, name))
    monkeypatch.setattr(module.urllib.request, "urlopen", world.urlopen)
    monkeypatch.setattr(module, "pull_state", lambda *_pull: world.state)
    monkeypatch.setattr(module, "pull_diff", lambda *_pull: world.diff)
    monkeypatch.setattr(
        module, "decide", lambda _entry, data: world.judged.append(data) or {"verdict": world.verdict, "reason": "said so"}
    )
    for task in (module.delivery_read, module.delivery_write):
        async def aio_run(input, task=task):
            return task(input, FakeContext())
        monkeypatch.setattr(task, "aio_run", aio_run, raising=False)

    def run(text=TEXT, approved_text=None):
        vikunja = LoopVikunja({
            "id": 7, "description": text, "labels": ["dev-job", "approved", "review", "dev-job:validated"],
            "comments": [
                approval(description=approved_text or text),
                "<pre>openhands:dispatch task=7 attempt=a\ndev-job plan:\nrepo: o/r\nGoal.</pre>",
                "openhands:done https://github.com/o/r/pull/3 task=7 attempt=a repo=o/r head=abc reason=ok",
                "openhands:reconcile task=7 attempt=a head=abc status=ready",
            ],
        })
        monkeypatch.setattr(sys.modules["task_item"], "api", vikunja)
        sys.modules["task_item"].label_id.cache_clear()
        context = SimpleNamespace(aio_sleep_for=lambda _time: asyncio.sleep(0))
        asyncio.run(module.delivery({"task": 7}, context))
        return vikunja

    run.world = world
    return run


def test_a_validated_pull_request_goes_live_and_its_task_closes_with_the_evidence(deliver):
    vikunja, world = deliver(), deliver.world

    assert world.merges == [("merge-token", {"sha": "abc", "merge_method": "squash"}, "PUT")]
    assert world.starts == ["check", "converge"]
    assert vikunja.tasks[7]["done"] and "review" not in vikunja.titles(7)
    evidence, merged = vikunja.texts(7)[:2]
    assert merged.endswith(MERGED)
    assert "pull/3 merged by the loop, release https://github.com/o/r/releases/v2. Check run 6, converge run 7 of apps-site." in evidence
    assert "no answer before the merge, 1 now." in evidence
    assert world.judged == [{"plan": "dev-job plan:\nrepo: o/r\nGoal.", "output": CHANGED + OTHER + HANDLER}], "the judge reads the changed tasks only"


def test_without_a_query_a_second_check_run_proves_the_change(deliver):
    vikunja = deliver(TEXT.replace('proof: app_build_info{version=~".+"}\n', ""))
    assert deliver.world.starts == ["check", "converge", "check"] and vikunja.tasks[7]["done"]
    assert "Check run 6 would change TASK [app : Stamp the run] [host], TASK [app : Write the file] [host]; check run 8 finds it done." in vikunja.texts(7)[0]


@pytest.mark.parametrize(
    "after",
    [
        CHANGED.replace("[host]", "[host]\nchanged: [second]"),
        DONE.replace("[host]", "[host]\nok: [second]") + OTHER,
        DONE.replace("ok:", "skipping:"),
        DONE.replace("[host]", "[host]\nchanged: [second]"),
        DONE,
    ],
    ids=["still pending", "something left to change", "skipped", "one host pending", "one host missing"],
)
def test_a_second_check_run_that_does_not_find_the_change_on_every_host_proves_nothing(deliver, after):
    deliver.world.shown = [CHANGED.replace("[host]", "[host]\nchanged: [second]"), after]
    vikunja = deliver("repo: o/r\nconverge: apps-site")
    assert not vikunja.tasks[7]["done"] and "check run 8 after the converge does not show the change" in vikunja.texts(7)[0]


def test_a_handler_must_run_well_in_the_converge(deliver):
    deliver.world.converged = CHANGED + OTHER + HANDLER.replace("changed: [host]", "fatal: [host]: FAILED!\n...ignoring")
    vikunja = deliver("repo: o/r\nconverge: apps-site")
    assert not vikunja.tasks[7]["done"] and "RUNNING HANDLER [app : Restart it] [host]" in vikunja.texts(7)[0]
    deliver.world.converged, deliver.world.runs = CHANGED + OTHER + HANDLER.replace("changed:", "ok:"), []
    assert deliver("repo: o/r\nconverge: apps-site").tasks[7]["done"]


def test_each_pending_task_must_be_ok_in_the_second_check_run(deliver):
    second = CHANGED.replace("Write the file", "Write the unit")
    deliver.world.shown = [CHANGED + second, DONE + second.replace("changed:", "skipping:")]
    vikunja = deliver("repo: o/r\nconverge: apps-site")
    assert not vikunja.tasks[7]["done"] and "Write the unit" in vikunja.texts(7)[0]


def test_a_task_of_the_same_name_does_not_stand_in_for_a_pending_one(deliver):
    skipped = DONE.replace("ok:", "skipping:")
    deliver.world.shown = [CHANGED + DONE, skipped + DONE]
    assert not deliver("repo: o/r\nconverge: apps-site").tasks[7]["done"]
    deliver.world.shown, deliver.world.runs = [CHANGED + skipped, skipped + DONE], []
    assert not deliver("repo: o/r\nconverge: apps-site").tasks[7]["done"]
    deliver.world.shown, deliver.world.runs = [CHANGED + skipped, DONE + skipped], []
    assert deliver("repo: o/r\nconverge: apps-site").tasks[7]["done"]


@pytest.mark.parametrize("where", ["[host -> {}]", "[host] => (item={})"])
def test_each_target_and_item_needs_its_own_result(deliver, where):
    pending = "".join(CHANGED.replace("[host]", where.format(name)) for name in "ab")
    done = pending.replace("changed:", "ok:")
    deliver.world.shown = [pending, done.replace("ok: " + where.format("b"), "skipping: [host]")]
    assert not deliver("repo: o/r\nconverge: apps-site").tasks[7]["done"]
    deliver.world.shown, deliver.world.runs = [pending, done], []
    assert deliver("repo: o/r\nconverge: apps-site").tasks[7]["done"]


def test_an_area_without_a_job_is_through_with_its_release_and_proof(deliver, work_loop):
    del sys.modules["coder_job"].AREAS["apps"]["converge"]
    vikunja = deliver(TEXT.rsplit("\n", 1)[0])
    assert vikunja.tasks[7]["done"] and deliver.world.starts == []

    assert "no job and no line `proof:`" in deliver("repo: o/r").texts(7)[0]


@pytest.mark.parametrize(
    ("change", "text", "reason"),
    [
        ({"proof": [["1"]]}, TEXT, "has an answer before the merge"),
        ({}, TEXT.replace("apps-site", "nodes-site"), "may not start the job nodes-site"),
        ({"state": ("success", [], "new")}, TEXT, "changed after the verdict"),
        ({"state": ("pending", [], "abc")}, TEXT, "changed after the verdict"),
        ({"diff": DIFF.replace("README.md", ".github/workflows/a.yml")}, TEXT, "a person merges it"),
    ],
)
def test_nothing_is_merged_when_a_condition_of_the_merge_is_missing(deliver, change, text, reason):
    vars(deliver.world).update(change)
    vikunja = deliver(text)
    assert deliver.world.merges == deliver.world.starts == []
    assert vikunja.texts(7)[0].startswith("dev-job: blocked, ") and reason in vikunja.texts(7)[0]
    assert "dev-job:blocked" in vikunja.titles(7) and not vikunja.titles(7) & {"approved", "dev-job:validated"}


def test_a_task_text_that_changed_after_the_approval_stops_the_merge(deliver):
    vikunja = deliver(approved_text="another text")
    assert deliver.world.merges == [] and "no approved and validated pull request" in vikunja.texts(7)[0]


@pytest.mark.parametrize(
    ("change", "starts", "reason"),
    [
        ({"releases": [{"tag_name": "v1", "html_url": "u", "status": "behind"}]}, [], "the step released was not through"),
        ({"ends": {"check": "error"}}, ["check"], "run 6 of apps-site/check ended as error"),
        ({"ends": {"check": ""}}, ["check"], "the job server did not start apps-site/check"),
        ({"verdict": "fail"}, ["check"], "check run 6 does not fit the plan: said so"),
        ({"shown": [SAME]}, ["check"], "check run 6 shows 0 characters of changes"),
        ({"shown": [CHANGED + "x" * 100_000]}, ["check"], "characters of changes, the judge reads 1 to 100000"),
        ({"ends": {"check": "success", "converge": "stopped"}}, ["check", "converge"], "ended as stopped"),
        ({"proof": [[]]}, ["check", "converge"], "the step proven was not through"),
        ({"health": ["0"]}, ["check", "converge"], "the step proven was not through"),
    ],
)
def test_a_step_that_does_not_end_well_keeps_the_task_open_with_the_reason(deliver, change, starts, reason):
    vars(deliver.world).update(change)
    vikunja = deliver()
    assert deliver.world.starts == starts and not vikunja.tasks[7]["done"]
    assert reason in vikunja.texts(7)[0] and "dev-job:blocked" in vikunja.titles(7)


@pytest.mark.parametrize(("label", "repo", "started"), [
    ("dev-job:validated", "o/r", [{"task": 7}]), ("review", "o/r", []), ("dev-job:validated", "o/other", []),
])
def test_only_a_validated_task_of_an_area_starts_a_delivery(deliver, monkeypatch, label, repo, started):
    module, starts = sys.modules["delivery"], []
    monkeypatch.setattr(module.delivery, "run", lambda job, wait_for_result: starts.append(job), raising=False)
    monkeypatch.setattr(sys.modules["task_item"], "api", LoopVikunja({"id": 7, "labels": [label], "comments": [
        "openhands:dispatch task=7 attempt=a",
        f"openhands:done https://github.com/{repo}/pull/3 task=7 attempt=a repo={repo} head=abc reason=ok",
    ]}))
    module.start_delivery(7)
    assert starts == started
