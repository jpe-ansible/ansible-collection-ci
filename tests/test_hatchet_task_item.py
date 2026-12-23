"""Unit tests for one fan-out item and for the comparison that proves nothing else changed."""

import asyncio
import copy
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from hatchet_work_loop_support import FakeContext, work_loop  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
ENTRY = {"name": "triage", "show": ["title", "project", "labels"], "fill": ["priority"], "add_labels": ["gpu", "labels"]}
ANSWER = {"priority": 3, "gpu": "gpu:no", "labels": []}


class FakeVikunja:
    def __init__(self, **task):
        self.task = {"id": 7, "title": "t", "description": "keep", "priority": 0, "labels": None, "project_id": 2, **task}
        self.labels = {"gpu:no": 3, "needs:info": 4}
        self.writes = []
        self.patch_error = None

    def __call__(self, path, body=None, method=None):
        if path.startswith("v1/tasks?"):
            self.listed = path
            return [self.task]
        if path.startswith("v1/labels"):
            return [{"id": number, "title": title} for title, number in self.labels.items()]
        if path.startswith("v1/projects/"):
            return {"id": 2, "title": "Lab"}
        if method:
            self.writes.append((method, path, body))
        if method == "PATCH":
            if self.patch_error:
                raise HTTPError(path, self.patch_error, "", None, None)
            self.task.update(body)
        elif method == "PUT":
            title = next(title for title, number in self.labels.items() if number == body["label_id"])
            self.task["labels"] = [*(self.task["labels"] or []), {"id": body["label_id"], "title": title}]
        return copy.deepcopy(self.task)


@pytest.fixture
def item(work_loop, monkeypatch):  # noqa: F811
    module = sys.modules["task_item"]

    def run(vikunja, answer, **options):
        def decide(entry, data):
            vikunja.seen = data
            return answer() if callable(answer) else answer

        monkeypatch.setattr(module, "api", vikunja)
        monkeypatch.setattr(module, "decide", decide)
        module.label_id.cache_clear()
        module.project_title.cache_clear()
        return module.run_item(ENTRY, 7, **options)

    return run


def test_item_fills_the_empty_field_and_a_second_run_writes_nothing(item):
    vikunja = FakeVikunja()
    result = item(vikunja, {"priority": 3, "gpu": "gpu:no", "labels": ["needs:info"]})
    assert result["wrote"] == {"priority": 3, "labels": ["gpu:no", "needs:info"]}
    assert list(vikunja.seen) == ["title", "project", "labels", "today"] and vikunja.seen["project"] == "Lab"
    assert vikunja.writes[-1] == ("PATCH", "v2/tasks/7", {"priority": 3})
    vikunja.writes.clear()

    def model_is_not_called():
        raise AssertionError("a filled task needs no model call")

    assert item(vikunja, model_is_not_called) == {"id": 7, "wrote": {}}
    assert vikunja.writes == []


@pytest.mark.parametrize(
    ("true_facts", "wrote"),
    [
        ({"broken"}, {"priority": 3, "labels": ["gpu:no"]}),
        ({"broken", "only_idea"}, {"labels": ["check:priority"]}),
        (set(), {"labels": ["check:priority"]}),
    ],
)
def test_a_value_is_written_only_when_the_second_question_gives_the_same(item, monkeypatch, true_facts, wrote):
    entry = sys.modules["router_io"].load_entries(ROOT / "roles/hatchet_docker/files/work_loop/fanout", {})["triage"]
    monkeypatch.setitem(ENTRY, "check", entry["check"])
    facts = {name: {"words": "", "answer": name in true_facts} for name in entry["check"]["schema"]["properties"]}
    answers, vikunja = iter([ANSWER, facts]), FakeVikunja()
    vikunja.labels["check:priority"] = 5
    assert item(vikunja, lambda: next(answers))["wrote"] == wrote
    assert vikunja.task["priority"] == wrote.get("priority", 0)


@pytest.mark.parametrize("priority", [0, 5])
def test_dry_run_returns_the_answer_and_writes_nothing(item, priority):
    vikunja = FakeVikunja(priority=priority)
    assert item(vikunja, ANSWER, dry_run=True) == {"id": 7, "wrote": {}, "answer": ANSWER}
    assert vikunja.writes == []


def test_a_filter_in_the_run_input_needs_a_dry_run_which_writes_nothing(work_loop, monkeypatch):  # noqa: F811
    module, vikunja, ctx = sys.modules["task_item"], FakeVikunja(priority=5), FakeContext()
    monkeypatch.setattr(module, "api", vikunja)
    monkeypatch.setattr(module, "ask", lambda entry, data: ANSWER)
    module.project_title.cache_clear()
    snapshot, one = work_loop.fanout_snapshot, work_loop.fanout_item

    async def run_snapshot(value):
        return snapshot(value, ctx)

    async def run_items(items, return_exceptions):
        return [one(value, ctx) for value in items]

    monkeypatch.setattr(work_loop, "fanout_snapshot", SimpleNamespace(aio_run=run_snapshot))
    monkeypatch.setattr(
        work_loop, "fanout_item", SimpleNamespace(create_bulk_run_item=lambda input: input, aio_run_many=run_items)
    )
    run, given = work_loop.fanouts[0], {"filter": "priority > 0", "limit": 1}
    with pytest.raises(ValueError, match="dry_run"):
        asyncio.run(run(given, ctx))
    result = asyncio.run(run({**given, "dry_run": True}, ctx))
    assert result["results"] == [{"id": 7, "wrote": {}, "answer": ANSWER}] and result["changed"] == {}
    assert "priority+%3E+0" in vikunja.listed and vikunja.writes == []


def test_item_keeps_a_value_set_while_the_model_answered(item):
    vikunja = FakeVikunja(labels=[{"id": 3, "title": "gpu:no"}])

    def answer():
        vikunja.task["priority"] = 5
        return ANSWER

    assert item(vikunja, answer)["wrote"] == {"labels": ["gpu:no"]}
    assert vikunja.task["priority"] == 5 and vikunja.writes == []


def test_item_writes_nothing_when_a_label_is_not_visible(item):
    vikunja = FakeVikunja()
    with pytest.raises(LookupError, match="missing"):
        item(vikunja, {**ANSWER, "labels": ["missing"]})
    assert vikunja.writes == []


def test_retry_reports_the_labels_its_first_attempt_added(item):
    vikunja = FakeVikunja()
    vikunja.patch_error = 503
    with pytest.raises(HTTPError):
        item(vikunja, ANSWER)
    vikunja.patch_error = None
    assert item(vikunja, ANSWER)["wrote"] == {"priority": 3, "labels": ["gpu:no"]}
    assert [method for method, _, _ in vikunja.writes] == ["PUT", "PATCH", "PATCH"]


@pytest.mark.parametrize("code", [304, 412])
def test_only_an_unchanged_reply_counts_as_success(item, code):
    vikunja = FakeVikunja(labels=[{"id": 3, "title": "gpu:no"}])
    vikunja.patch_error = code
    if code == 304:
        assert item(vikunja, ANSWER)["wrote"] == {"priority": 3, "labels": ["gpu:no"]}
    else:
        with pytest.raises(HTTPError):
            item(vikunja, ANSWER)


def test_compare_separates_reported_writes_from_other_changes(work_loop):  # noqa: F811
    compare = sys.modules["task_item"].compare
    linked = {"id": 9, "priority": 0}
    before = [{"id": 7, "priority": 0, "description": "keep", "updated": "a", "related_tasks": {"related": [linked]}}]
    after = [{**before[0], "priority": 3, "updated": "b", "related_tasks": {"related": [{**linked, "priority": 2}]}}]
    assert compare(before, after, {7: {"priority": 3}}) == ({"7": {"priority": [0, 3]}}, {})
    after[0]["description"] = ""
    assert compare(before, after, {7: {"priority": 3}})[1] == {"7": {"description": ["keep", ""]}}
    assert "7" in compare(before, before, {7: {"priority": 3}})[1]
