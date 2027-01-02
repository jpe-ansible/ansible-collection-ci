"""Shared test support for the Hatchet work-loop modules."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import re
import sys
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

WORK_LOOP = Path(__file__).resolve().parent.parent / "roles/hatchet_docker/files/work_loop"
DIFF = "diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n@@ -1,0 +1,1 @@\n+Text.\n"


def _stub_hatchet_sdk() -> types.ModuleType:
    sdk = types.ModuleType("hatchet_sdk")

    class Hatchet:
        def task(self, **_kwargs):
            return lambda function: function

        def durable_task(self, **_kwargs):
            return lambda function: function

        def worker(self, *_args, **_kwargs):
            return types.SimpleNamespace(start=lambda: None)

    class ConcurrencyStrategy:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class Context:
        pass

    class EmptyModel:
        pass

    sdk.Hatchet = Hatchet
    sdk.ConcurrencyStrategy = ConcurrencyStrategy
    sdk.Context = Context
    sdk.EmptyModel = EmptyModel
    return sdk


class FakeContext:
    workflow_run_id = "run-1"

    def __init__(self):
        self.lines = []

    def log(self, line):
        self.lines.append(line)


class FakeModel:
    """Answers judgments by decision name."""

    def __init__(self, judgments):
        self.judgments = judgments
        self.asked = []

    def __call__(self, entry, data):
        self.asked.append((entry["name"], data))
        defaults = {"excluded": "none"} if entry["name"] in ("dev_plan", "dev_validate") else {}
        if entry["name"] == "dev_plan":
            defaults |= {"title": "feat: add requested behavior", "summary": "Adds the requested behavior."}
        return {"reason": "ok", **defaults, **self.judgments[entry["name"]]}


def utc(**ago):
    return f"{datetime.now(UTC) - timedelta(**ago):%Y-%m-%dT%H:%M:%SZ}"


class LoopVikunja:
    """Holds tasks and comments, answers the REST calls of the loop workflows and records every write."""

    LABELS = (
        "openhands", "openhands:ready", "dev-job", "dev-job:planned", "dev-job:validated", "dev-job:blocked", "review",
        "coding:no", "check:stale", "from:untrusted", "needs:info", "gpu:yes", "gpu:no",
        "size:1", "size:2", "size:3", "size:5", "size:8", "size:13", "epic", "epic:photos", "check:duplicate", "approved", "dev-job:proposed",
        "needs:split", "operator:step",
    )

    def __init__(self, *tasks):
        self.ids = {title: number for number, title in enumerate(self.LABELS, 101)}
        self.tasks, self.comments, self.writes = {}, {}, []
        for task in ({"id": 1, "title": "audit record"}, *tasks):
            self.add(**task)

    def add(self, id, labels=(), comments=(), **fields):
        defaults = {
            "title": "t", "description": "", "priority": 0, "project_id": 48, "done": False,
            "created": "2026-12-01T00:00:00Z", "updated": utc(),
        }
        self.tasks[id] = {"id": id, **defaults, **fields, "labels": [self.label(title) for title in labels]}
        self.comments[id] = []
        for comment in comments:
            self.say(id, *(comment if isinstance(comment, tuple) else (comment,)))

    def say(self, id, text, created=None, author="svc-agent-loop"):
        self.comments[id].insert(0, {"comment": text, "created": created or utc(), "author": {"username": author}})

    def label(self, title):
        return {"id": self.ids[title], "title": title}

    def titles(self, id):
        return {label["title"] for label in self.tasks[id]["labels"]}

    def texts(self, id):
        return [comment["comment"] for comment in self.comments[id]]

    def matches(self, task, text):
        listed = re.search(r"labels in ([\d, ]+)", text)
        wanted = {int(number) for number in listed[1].split(",")} if listed else set()
        project = re.search(r"project = (\d+)", text)
        return (
            not ("done = false" in text and task["done"])
            and not (project and task["project_id"] != int(project[1]))
            and (not wanted or bool(wanted & {label["id"] for label in task["labels"]}))
        )

    def __call__(self, path, body=None, method=None):
        url = urlsplit(path)
        query = {name: values[0] for name, values in parse_qs(url.query).items()}
        parts = url.path.split("/")[1:]
        if method:
            self.writes.append((method, path, body))
        if parts == ["labels"]:
            return [self.label(title) for title in self.ids if query["s"] in title]
        if parts == ["tasks"]:
            return copy.deepcopy([task for task in self.tasks.values() if self.matches(task, query["filter"])])
        if parts[0] == "projects":
            return {"id": int(parts[1]), "title": "Lab"}
        task = self.tasks[int(parts[1])]
        if parts[2:] == ["comments"]:
            if method != "PUT":
                return list(self.comments[task["id"]])
            self.say(task["id"], body["comment"])
        elif method == "PUT":
            title = next(title for title, number in self.ids.items() if number == body["label_id"])
            task["labels"].append(self.label(title))
        elif method == "DELETE":
            task["labels"] = [label for label in task["labels"] if label["id"] != int(parts[3])]
        elif method == "PATCH":
            task.update(body)
        return copy.deepcopy(task)


@pytest.fixture
def work_loop(monkeypatch):
    monkeypatch.setitem(sys.modules, "hatchet_sdk", _stub_hatchet_sdk())
    monkeypatch.delenv("WORK_LOOP_HINDSIGHT_URL", raising=False)
    monkeypatch.setenv("WORK_LOOP_REPO_ALLOWLIST", "o/r, o/other")
    monkeypatch.setenv("WORK_LOOP_AREAS", "{}")
    monkeypatch.setenv("WORK_LOOP_OPENHANDS_PROJECT", "90")
    monkeypatch.setenv("WORK_LOOP_AUDIT_TASK", "1")
    monkeypatch.setenv("WORK_LOOP_SKIP_TOPICS", "private[- ]?thing")
    monkeypatch.setenv("WORK_LOOP_VIKUNJA_USER", "svc-agent-loop")
    monkeypatch.syspath_prepend(str(WORK_LOOP))
    for path in WORK_LOOP.glob("*.py"):
        monkeypatch.delitem(sys.modules, path.stem, raising=False)
    spec = importlib.util.spec_from_file_location("work_loop_worker", WORK_LOOP / "worker.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def loop(work_loop, monkeypatch):
    """Run one loop workflow, and every job it starts, against a fake Vikunja and a fake model."""
    monkeypatch.setenv("WORK_LOOP_DISPATCH_PAUSED", "false")
    started = []
    work_loop.dev_job_item.run = lambda job, wait_for_result: started.append(job)

    def run(name, vikunja, **judgments):
        module = sys.modules["task_item"]
        monkeypatch.setattr(module, "api", vikunja)
        module.label_id.cache_clear()
        run.model = FakeModel(judgments)
        monkeypatch.setattr(work_loop, "decide", run.model)
        started.clear()
        result = getattr(work_loop, name)({}, FakeContext())
        if "started" not in result:
            return result
        jobs = {}
        for job in started:
            try:
                jobs[job["id"]] = work_loop.dev_job_item(job, FakeContext())["outcome"]
            except KeyError:  # the fake model has no answer
                jobs[job["id"]] = "error"
        return {"jobs": jobs}

    run.module = work_loop
    return run


def approval(title="t", description="", author="svc-agent-loop"):
    checksum = hashlib.sha256(f"{title}\n{description or ''}".encode()).hexdigest()[:16]
    return f"work-loop ok: operator text={checksum}", utc(), author


def ready(number, comments=(), **fields):
    given = approval(fields.get("title", "t"), fields.get("description", ""))
    return {"id": number, "labels": ["dev-job", "openhands:ready", "approved"], "comments": [given, *comments], **fields}
