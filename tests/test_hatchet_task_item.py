"""Unit tests for one fan-out item and for the comparison that proves nothing else changed."""

import asyncio
import copy
import sys
from datetime import date
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from hatchet_work_loop_support import FakeContext

ENTRY = {"name": "triage", "show": ["title", "project", "labels"], "add_labels": ["gpu", "size", "epic", "labels"]}
ANSWER = {"gpu": "gpu:no", "size": "size:3", "epic": "", "labels": []}
ADDED = ["gpu:no", "size:3"]
CANDIDATES = [{"id": 1, "title": "Nightly backup of the photo server fails with disk full"}, {"id": 2, "title": "Move the photo server"}]
DUPLICATE = "Possible duplicate of #1: Nightly backup of the photo server fails with disk full. Sorting closes nothing; a person or a session decides."


class FakeVikunja:
    def __init__(self, **task):
        self.task = {"id": 7, "title": "t", "description": "keep", "priority": 0, "labels": None, "project_id": 2, **task}
        self.labels = {"gpu:no": 3, "needs:info": 4, "size:3": 6, "epic:photos": 8}
        self.writes, self.comments = [], []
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
        elif method == "PUT" and path.endswith("/comments"):
            self.comments.append(body["comment"])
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


def test_item_adds_the_answered_labels_and_writes_the_size_last(item):
    vikunja = FakeVikunja()
    result = item(vikunja, {**ANSWER, "epic": "epic:photos", "labels": ["needs:info"]}, epics={"epic:photos": "Photos"})
    assert result["wrote"] == {"labels": ["epic:photos", "gpu:no", "needs:info", "size:3"]}
    assert list(vikunja.seen) == ["title", "project", "labels", "today"] and vikunja.seen["project"] == "Lab"
    assert [body for dummy, dummy_2, body in vikunja.writes] == [{"label_id": number} for number in (8, 3, 4, 6)]


@pytest.mark.parametrize("answered", ["", "none", "epic:closed"])
def test_an_epic_the_run_did_not_offer_is_dropped(item, answered):
    vikunja = FakeVikunja()
    assert item(vikunja, {**ANSWER, "epic": answered}, epics={"epic:photos": "Photos"})["wrote"] == {"labels": ADDED}


@pytest.mark.usefixtures("work_loop")
def test_similar_offers_the_older_tasks_whose_titles_share_the_rarest_words():
    similar = sys.modules["task_item"].similar
    others = [
        {"id": 1, "title": "Photo backup fails with disk full"},
        {"id": 2, "title": "Move the photo server"},
        {"id": 3, "title": "Update the router"},
        {"id": 5, "title": "Photo backup stops, disk full"},
    ]
    found = similar({"id": 4, "title": "Backup of photos: disk full"}, others, 2)
    assert found[0]["id"] == 1 and not {3, 5} & {task["id"] for task in found}
    assert found == [{"id": 1, "title": "Photo backup fails with disk full"}]
    # Of two that share as much, the newer one comes first, and `count` ends the list.
    assert [task["id"] for task in similar({"id": 9, "title": "Photo backup: disk full"}, others, 2)] == [5, 1]
    assert similar({"id": 9, "title": "Photo backup: disk full"}, others, 0) == []


def test_a_named_candidate_adds_the_duplicate_label_and_one_comment_last(item, monkeypatch):
    monkeypatch.setitem(ENTRY, "similar", 8)
    vikunja, answer = FakeVikunja(), {**ANSWER, "duplicate_of": 1}
    vikunja.labels["check:duplicate"] = 5
    epics = {"epic:photos": "Photos"}
    assert item(vikunja, answer, candidates=CANDIDATES, epics=epics)["wrote"] == {"labels": ["check:duplicate", *ADDED]}
    assert list(vikunja.seen) == ["epics", "title", "project", "labels", "similar_tasks", "today"]
    assert vikunja.seen["similar_tasks"] == CANDIDATES and vikunja.seen["epics"] == epics
    assert vikunja.comments == [DUPLICATE]
    assert [method for method, dummy, dummy_2 in vikunja.writes] == ["PUT"] * 4
    assert vikunja.writes[-1][1] == "v1/tasks/7/comments"


def test_an_answer_that_names_no_candidate_adds_neither_label_nor_comment(item, monkeypatch):
    monkeypatch.setitem(ENTRY, "similar", 8)
    vikunja = FakeVikunja()
    assert item(vikunja, {**ANSWER, "duplicate_of": 99}, candidates=CANDIDATES)["wrote"] == {"labels": ADDED}
    assert vikunja.comments == []


def test_a_task_already_marked_as_a_duplicate_gets_no_second_comment(item, monkeypatch):
    monkeypatch.setitem(ENTRY, "similar", 8)
    vikunja = FakeVikunja(labels=[{"id": 3, "title": "gpu:no"}, {"id": 5, "title": "check:duplicate"}])
    vikunja.labels["check:duplicate"] = 5
    wrote = item(vikunja, {**ANSWER, "duplicate_of": 1}, candidates=CANDIDATES)["wrote"]
    assert wrote == {"labels": ["check:duplicate", *ADDED]}
    assert vikunja.comments == [] and [body for dummy, dummy_2, body in vikunja.writes] == [{"label_id": 6}]


def test_a_dry_run_with_a_candidate_writes_nothing(item, monkeypatch):
    monkeypatch.setitem(ENTRY, "similar", 8)
    vikunja, answer = FakeVikunja(), {**ANSWER, "duplicate_of": 1}
    vikunja.labels["check:duplicate"] = 5
    assert item(vikunja, answer, dry_run=True, candidates=CANDIDATES) == {
        "id": 7, "wrote": {}, "answer": {**answer, "epic": []}
    }
    assert vikunja.writes == [] and vikunja.comments == []


def test_a_filter_in_the_run_input_needs_a_dry_run_which_writes_nothing(work_loop, monkeypatch):  # noqa: F811
    module, vikunja, ctx = sys.modules["task_item"], FakeVikunja(priority=5), FakeContext()
    monkeypatch.setattr(module, "api", vikunja)
    monkeypatch.setattr(module, "decide", lambda entry, data: dict(ANSWER))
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
    assert result["results"] == [{"id": 7, "wrote": {}, "answer": {**ANSWER, "epic": []}}] and result["changed"] == {}
    assert "priority+%3E+0" in vikunja.listed and vikunja.writes == []


def test_item_keeps_a_label_of_the_same_kind_set_while_the_model_answered(item):
    vikunja = FakeVikunja(labels=[{"id": 3, "title": "gpu:no"}])

    def answer():
        vikunja.task["labels"].append({"id": 9, "title": "size:8"})
        return ANSWER

    item(vikunja, answer)
    assert vikunja.writes == []


def test_a_card_labelled_epic_gets_no_epic_name(item):
    vikunja = FakeVikunja(labels=[{"id": 9, "title": "epic"}])
    wrote = item(vikunja, {**ANSWER, "epic": "epic:photos"}, epics={"epic:photos": "Photos"})["wrote"]
    assert wrote == {"labels": ["epic", *ADDED]}


def test_retry_adds_the_missing_label_and_reports_those_of_its_first_attempt(item):
    vikunja = FakeVikunja(labels=[{"id": 3, "title": "gpu:no"}])
    assert item(vikunja, ANSWER)["wrote"] == {"labels": ADDED}
    assert [body for dummy, dummy_2, body in vikunja.writes] == [{"label_id": 6}]


def test_item_writes_nothing_when_a_label_is_not_visible(item):
    vikunja = FakeVikunja()
    with pytest.raises(LookupError, match="missing"):
        item(vikunja, {**ANSWER, "labels": ["missing"]})
    assert vikunja.writes == []


@pytest.mark.parametrize("code", [304, 412])
@pytest.mark.usefixtures("work_loop")
def test_only_an_unchanged_reply_counts_as_a_written_value(monkeypatch, code):
    module, vikunja = sys.modules["task_item"], FakeVikunja()
    monkeypatch.setattr(module, "api", vikunja)
    vikunja.patch_error = code
    if code == 304:
        module.patch(7, {"priority": 3})
    else:
        with pytest.raises(HTTPError):
            module.patch(7, {"priority": 3})


def labelled(number, *titles, **fields):
    return {"id": number, "priority": 1, "labels": [{"id": 0, "title": title} for title in titles], **fields}


@pytest.mark.parametrize(
    ("task", "computed"),
    [
        (labelled(7, "epic:photos", "size:1"), 5),  # (6 + 1 + 5) / 1
        (labelled(7, "epic:photos", "size:3"), 3),  # 12 / 3
        (labelled(7, "epic:photos", "size:2", due_date="2026-12-28T12:00:00Z"), 4),  # (6 + 10 + 5) / 2, without a date 12 / 2
        (labelled(7, "epic:photos", "size:3", "risk:6", due_date="2026-12-30T23:00:00-05:00"), 3),  # 3 days in UTC: 19 / 3
        (labelled(7, "epic:photos", "size:3", "value:10", "risk:10"), 4),  # its own numbers win: 21 / 3
        (labelled(7, "epic:photos", "size:3", "Won't", priority=4), 1),
        (labelled(7, "size:3"), 0),
        (labelled(7, "epic:photos", "epic:food", "size:3"), 0),
        (labelled(7, "epic:photos"), None),  # no size yet: its priority stays
        (labelled(7, "epic:photos", "size:3", priority=3), None),
        (labelled(7, "epic:photos", "size:3", related_tasks={"subtask": [{"id": 8}]}), None),
    ],
)
@pytest.mark.usefixtures("work_loop")
def test_priority_follows_from_size_epic_and_due_date(task, computed):
    cards = [labelled(1, "epic", "epic:photos", "value:6", "risk:5", "size:1"), labelled(2, "epic", "epic:food", "value:1", "risk:1")]
    expected = {} if computed is None else {7: [task["priority"], computed]}
    assert sys.modules["task_item"].rank([*cards, task], date(2026, 12, 28)) == expected


@pytest.mark.parametrize("dry_run", [True, False])
def test_the_score_run_writes_each_changed_priority_unless_it_is_dry(work_loop, monkeypatch, dry_run):  # noqa: F811
    module, vikunja = sys.modules["task_item"], FakeVikunja(priority=5, labels=[{"id": 6, "title": "size:3"}])
    monkeypatch.setattr(module, "api", vikunja)
    assert work_loop.score({"dry_run": dry_run}, FakeContext()) == {"changed": {"7": [5, 0]}}
    assert vikunja.writes == ([] if dry_run else [("PATCH", "v2/tasks/7", {"priority": 0})])


def test_triage_and_score_leave_out_the_projects_a_person_ranks(work_loop, monkeypatch):  # noqa: F811
    module, filters = sys.modules["task_item"], []
    monkeypatch.setattr(module, "find", lambda text, *_, **__: filters.append(text) or [])
    module.rescore(dry_run=True)
    module.list_ids(work_loop.FANOUTS["triage"], 1)
    assert len(filters) == 2
    for text in filters:
        left_out = text.split("project not in ")[1].split(" &&")[0].split(", ")
        assert {"7", "9", "19", "22", "69"} <= set(left_out)


def test_compare_separates_reported_writes_from_other_changes(work_loop):  # noqa: F811
    compare = sys.modules["task_item"].compare
    linked = {"id": 9, "priority": 0}
    before = [{"id": 7, "priority": 0, "description": "keep", "updated": "a", "related_tasks": {"related": [linked]}}]
    after = [{**before[0], "priority": 3, "updated": "b", "related_tasks": {"related": [{**linked, "priority": 2}]}}]
    assert compare(before, after, {7: {"priority": 3}}) == ({"7": {"priority": [0, 3]}}, {})
    after[0]["description"] = ""
    assert compare(before, after, {7: {"priority": 3}})[1] == {"7": {"description": ["keep", ""]}}
    assert "7" in compare(before, before, {7: {"priority": 3}})[1]


def test_a_refused_request_is_sent_again_when_the_limit_window_ends(work_loop, monkeypatch):  # noqa: F811
    module, waits = sys.modules["task_item"], []
    replies = [HTTPError("v1/tasks/7", 429, "", {"X-RateLimit-Reset": "1030"}, None), {"id": 7}]

    def http_json(*_args):
        reply = replies.pop(0)
        if isinstance(reply, HTTPError):
            raise reply
        return reply

    monkeypatch.setenv("VIKUNJA_URL", "http://vikunja")
    monkeypatch.setenv("WORK_LOOP_VIKUNJA_TOKEN", "fixture")
    monkeypatch.setattr(module, "http_json", http_json)
    monkeypatch.setattr(module, "time", SimpleNamespace(time=lambda: 1000, sleep=waits.append))
    assert module.api("v1/tasks/7") == {"id": 7}
    assert waits == [31]
