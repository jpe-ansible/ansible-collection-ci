"""Unit tests for the dispatch and audit workflows in roles/hatchet_docker/files/work_loop."""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from hatchet_work_loop_support import FakeContext, FakeModel, LoopVikunja, loop, utc, work_loop  # noqa: F401

SETTING_PLACEHOLDERS = ["{openhands_project}", "{repo_allowlist}", "{audit_task}", "{max_runs}"]
DONE = "openhands:done https://github.com/o/r/pull/{0} task={0} attempt=a repo=o/r head=abc reason=ok"


def ready(number, **fields):
    return {"id": number, "labels": ["dev-job", "openhands:ready"], **fields}


def started(number, *results, **ago):
    dispatch = (f"openhands:dispatch task={number} attempt=a", utc(**ago))
    return {"id": number, "project_id": 90, "labels": ["openhands"], "comments": [dispatch, *results]}


def test_decide_sends_the_fixed_prompt_first_and_binds_the_answer_to_the_schema(work_loop, monkeypatch):
    router_io = sys.modules["router_io"]
    monkeypatch.setenv("WORK_LOOP_MODEL", "judge-model")
    sent = []
    monkeypatch.setattr(router_io, "chat", lambda body: sent.append(body) or '{"verdict": "pass", "reason": "none"}')
    entry = work_loop.DECISIONS["dev_validate"]

    assert router_io.decide(entry, {"id": 7}) == {"verdict": "pass", "reason": "none"}

    assert sent[0]["model"] == "judge-model"
    assert [message["role"] for message in sent[0]["messages"]] == ["system", "user"]
    assert sent[0]["messages"][1]["content"] == '{"id": 7}'
    assert sent[0]["response_format"]["json_schema"]["schema"] == entry["schema"]


def test_dispatch_takes_the_highest_priority_then_the_oldest_and_comments_last(loop):
    vikunja = LoopVikunja(
        ready(2, priority=3, created="2026-12-02T00:00:00Z"),
        ready(3, priority=3, created="2026-12-01T00:00:00Z"),
        ready(4, priority=5, created="2026-12-03T00:00:00Z"),
        {"id": 5, "priority": 5, "labels": ["openhands:ready", "dev-job:blocked"]},
    )

    assert loop("dispatch", vikunja)["dispatched"] == [4, 3]

    assert vikunja.titles(4) == {"dev-job", "openhands"} and vikunja.tasks[4]["project_id"] == 90
    comments = [body["comment"] for _method, path, body in vikunja.writes if path.endswith("/comments")]
    attempts = [re.fullmatch(r"openhands:dispatch task=[43] attempt=([0-9a-f]{32})", text)[1] for text in comments]
    assert len(set(attempts)) == 2
    assert vikunja.writes[-1][1] == "v1/tasks/3/comments"
    assert vikunja.titles(2) == {"dev-job", "openhands:ready"}
    assert loop.model.asked == []


def test_a_task_waits_until_every_task_that_blocks_it_is_done(loop):
    waits, starts = ({"blocked": [{"id": 8, "done": True}, {"id": 9, "done": last}]} for last in (False, True))
    vikunja = LoopVikunja(ready(2, related_tasks=waits), ready(3, related_tasks=starts))
    assert loop("dispatch", vikunja)["dispatched"] == [3]


def test_the_dispatch_comment_repeats_the_latest_plan_and_the_other_comments(loop, work_loop):
    old, new = (f"<pre>dev-job plan:\nrepo: o/r\n{text}</pre>" for text in ("1. Old.", "1. Add &lt;x&gt;."))
    vikunja = LoopVikunja(ready(2, comments=["first", old, DONE.format(2), new, "a &lt;b&gt; remark"]))
    loop("dispatch", vikunja)
    first, rest = vikunja.texts(2)[0].split("\n", 1)
    assert first.startswith("<pre>openhands:dispatch task=2 attempt=") and rest == (
        "dev-job plan:\nrepo: o/r\n1. Add &lt;x&gt;.\nEarlier comments, newest first:\na &lt;b&gt; remark\n---\nfirst</pre>"
    )
    assert work_loop.job_state({"id": 2})["plan"] == "dev-job plan:\nrepo: o/r\n1. Add <x>."


def test_only_a_fresh_dispatch_without_a_result_takes_a_slot(loop):
    vikunja = LoopVikunja(
        started(10, minutes=5),
        started(11, DONE.format(11), minutes=5),
        started(12, "openhands:failed the login was refused", minutes=5),
        started(13, hours=3),
        ready(2),
        ready(3),
    )
    result = loop("dispatch", vikunja)
    assert result["running"] == [10] and len(result["dispatched"]) == 1


@pytest.mark.parametrize(("recorded", "started_runs"), [(1, 1), (9, 2)])
def test_the_latest_audit_comment_sets_the_limit_below_the_maximum(loop, recorded, started_runs):
    vikunja = LoopVikunja(ready(2), ready(3), ready(4))
    text = f"work-loop audit: limit {recorded}; passed 4 of 10 reviewed; stale none."
    vikunja.comments[1] = [{"comment": text, "created": utc()}]
    assert len(loop("dispatch", vikunja)["dispatched"]) == started_runs


@pytest.mark.parametrize(("limit", "passed", "reviewed", "expected"), [
    (2, 7, 10, 3), (3, 10, 10, 3), (2, 6, 10, 2), (2, 5, 10, 2), (3, 4, 10, 1), (2, 0, 9, 2),
])
def test_the_limit_follows_the_last_ten_reviews(work_loop, monkeypatch, limit, passed, reviewed, expected):
    monkeypatch.setitem(work_loop.SETTINGS, "max_runs", "3")
    assert work_loop.next_limit(limit, passed, reviewed) == expected


def test_audit_records_the_limit_and_asks_once_about_each_stale_task(loop, monkeypatch):
    monkeypatch.setattr(loop.module, "count_outcomes", lambda pulls, ctx: (len(pulls), len(pulls)))
    answers = {"13": ("pending", ["a draft"], "abc"), "16": ("success", [], "abc")}  # GitHub refuses 15
    monkeypatch.setattr(loop.module, "pull_state", lambda _owner, _repo, number: answers[number])
    old_results = [started(number, (DONE.format(number), utc(days=2)), days=3) for number in (13, 14, 15, 16)]
    old_results[1]["labels"].append("review")
    vikunja = LoopVikunja(
        started(10, hours=3), {"id": 9, "project_id": 90, "labels": ["openhands"]}, started(11, minutes=30), started(12, DONE.format(12), hours=3),
        *old_results, ready(2, updated=utc(days=8)), ready(3),
    )

    assert loop("audit", vikunja) == {"limit": 2, "passed": 5, "reviewed": 5, "stale": [10, 9, 13, 15, 16, 2]}
    assert vikunja.texts(1) == [
        "work-loop audit: limit 2; passed 5 of 5 reviewed; "
        "stale 10 (no result), 9 (no result), 13 (a draft), 15 (GitHub error KeyError), "
        "16 (success, but the loop has not recorded it), 2 (not started); blocked none."
    ]
    loop("audit", vikunja)

    question = "work-loop audit: stale, what blocks this?"
    assert [vikunja.texts(number).count(question) for number in (10, 9, 11, 12, 13, 14, 2, 3)] == [1, 1, 0, 0, 1, 0, 1, 0]


@pytest.mark.parametrize("workflow", ["dispatch", "audit", "dev_job_run"])
@pytest.mark.parametrize("value", ["true", "invalid"])
def test_the_pause_stops_every_loop_workflow_before_its_first_request(loop, monkeypatch, workflow, value):
    monkeypatch.setenv("WORK_LOOP_DISPATCH_PAUSED", value)

    def no_request(*_args):
        raise AssertionError("a paused workflow sends no request")

    assert loop(workflow, no_request) == {}


@pytest.mark.parametrize(("waiting", "started_runs"), [(4, 1), (5, 0)])
def test_nothing_starts_while_five_pull_requests_wait_for_a_reader(loop, waiting, started_runs):
    vikunja = LoopVikunja(ready(2), *({"id": number, "labels": ["review"]} for number in range(20, 20 + waiting)))
    assert len(loop("dispatch", vikunja)["dispatched"]) == started_runs


def test_a_dispatch_that_cannot_move_the_task_leaves_it_ready(loop):
    vikunja = LoopVikunja(ready(2))

    def api(path, body=None, method=None):
        if method == "PATCH":
            raise OSError("refused")
        return vikunja(path, body, method)

    with pytest.raises(OSError):
        loop("dispatch", api)
    assert vikunja.titles(2) == {"dev-job", "openhands:ready"} and vikunja.texts(2) == []


def test_dispatch_stops_when_the_pause_starts_mid_run(loop, monkeypatch):
    vikunja = LoopVikunja(ready(2), ready(3))

    def api(path, body=None, method=None):
        if path.endswith("/comments") and method:
            monkeypatch.setenv("WORK_LOOP_DISPATCH_PAUSED", "true")
        return vikunja(path, body, method)

    assert len(loop("dispatch", api)["dispatched"]) == 1


def test_each_run_logs_its_outcome_and_keeps_it_in_both_memory_banks(loop, monkeypatch, capsys):
    monkeypatch.setenv("WORK_LOOP_HINDSIGHT_URL", "https://memory.example.invalid")
    monkeypatch.setenv("WORK_LOOP_HINDSIGHT_SHARED_BANK", "shared-bank")
    kept = []
    monkeypatch.setattr(sys.modules["hindsight"], "memory_post", lambda path, body: kept.append((path, body)))

    loop("dispatch", LoopVikunja(ready(2)))

    outcome = {"run": "dispatch-run-1", "running": [], "ready": 1, "in_review": 0, "dispatched": [2]}
    event = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert event == {"source": "hatchet-work-loop", "event": "dispatch", **outcome}
    assert [path for path, _body in kept] == ["work-loop-dispatch/memories", "shared-bank/memories"]
    assert json.loads(kept[0][1]["items"][0]["content"]) == outcome


def test_a_run_that_names_a_duplicate_offers_the_candidates_and_reports_every_write(work_loop, monkeypatch):
    module, ctx, vikunja = sys.modules["task_item"], FakeContext(), LoopVikunja(
        {"id": 7, "title": "Photo backup stops because the disk is full"},
        {"id": 3, "title": "Nightly backup of the photo server fails with disk full"},
        {"id": 4, "title": "Closed photo backup", "done": True, "priority": 5},
    )
    check = work_loop.FANOUTS["triage"]["check"]
    facts = {name: {"words": "", "answer": name == "broken"} for name in check["schema"]["properties"]}
    judged = {"triage": {"priority": 3, "gpu": "gpu:no", "size": "size:small", "labels": [], "duplicate_of": 3}}
    model = FakeModel({**judged, "triage-check": facts})
    monkeypatch.setattr(module, "api", vikunja)
    monkeypatch.setattr(module, "decide", model)
    snapshot, one, offered = work_loop.fanout_snapshot, work_loop.fanout_item, []

    async def run_snapshot(value):
        return snapshot(value, ctx)

    async def run_items(items, return_exceptions):
        offered.extend(items)
        return [one(value, ctx) for value in items]

    monkeypatch.setattr(work_loop, "fanout_snapshot", SimpleNamespace(aio_run=run_snapshot))
    monkeypatch.setattr(
        work_loop, "fanout_item", SimpleNamespace(create_bulk_run_item=lambda input: input, aio_run_many=run_items)
    )
    result = asyncio.run(work_loop.fanouts[1]({"ids": [7, 4]}, ctx))
    older = [{"id": 3, "title": "Nightly backup of the photo server fails with disk full"}]
    # A listed task that is no longer open is offered nothing and, its priority set, is not asked.
    assert [(item["id"], item["similar"]) for item in offered] == [(7, older), (4, [])]
    assert [name for name, _data in model.asked] == ["triage", "triage-check"] and model.asked[0][1]["similar_tasks"] == older
    assert result["changed"] == {"7": {"labels": [[], ["check:duplicate", "gpu:no", "size:small"]], "priority": [0, 3]}}
    assert vikunja.texts(7) == [f"Possible duplicate of #3: {older[0]['title']}. Sorting closes nothing; a person or a session decides."]
    assert result["written"] == 1 and vikunja.titles(4) == set() and vikunja.texts(4) == []


def test_the_labels_a_duplicate_run_writes_are_expected_by_the_comparison(work_loop):
    compare = sys.modules["task_item"].compare
    before = [{"id": 7, "priority": 0, "labels": [{"id": 1, "title": "old"}]}]
    after = [{"id": 7, "priority": 3, "labels": [{"id": 1, "title": "old"}, {"id": 2, "title": "check:duplicate"}]}]
    wrote = {7: {"priority": 3, "labels": ["check:duplicate", "old"]}}
    assert compare(before, after, wrote) == ({"7": {"labels": [["old"], ["check:duplicate", "old"]], "priority": [0, 3]}}, {})


def test_every_catalog_entry_has_a_closed_schema_and_no_unfilled_setting(work_loop):
    assert set(work_loop.DECISIONS) == {"dev_plan", "dev_validate"}
    assert set(work_loop.FANOUTS) == {"coding", "triage"}
    for entry in [*work_loop.DECISIONS.values(), *work_loop.FANOUTS.values()]:
        schema = entry["schema"]
        assert schema["additionalProperties"] is False
        assert schema["required"] == list(schema["properties"])
        assert not any(placeholder in entry["prompt"] for placeholder in SETTING_PLACEHOLDERS)
    for entry in work_loop.FANOUTS.values():
        assert set(entry["fill"] + entry["add_labels"]) <= set(entry["schema"]["properties"])


def test_a_filter_names_labels_by_title_and_lists_empty_fields_only_when_asked(work_loop, monkeypatch):
    listed, module, vikunja = [], sys.modules["task_item"], LoopVikunja()

    def api(path, body=None, method=None):
        if path.startswith("v1/tasks?"):
            listed.append(path)
            return []
        return vikunja(path)

    monkeypatch.setattr(module, "api", api)
    module.label_id.cache_clear()
    for name in ("coding", "triage"):
        module.list_ids(work_loop.FANOUTS[name], 50)
    coding, triage = listed
    assert "labels+not+in+103%2C+108%2C+101%2C+110" in coding and "filter_include_nulls=false" in coding
    assert "sort_by=priority&sort_by=id&order_by=desc&order_by=desc" in coding
    assert "filter_include_nulls=true" in triage


def test_no_search_returns_a_task_on_a_topic_that_belongs_to_a_person(loop):
    vikunja = LoopVikunja(
        ready(2), {**ready(3), "title": "Fix the Private-Thing"}, {**ready(4), "description": "for private thing"}
    )
    assert loop("dispatch", vikunja)["dispatched"] == [2]


def test_pause_default_reaches_worker_compose_environment():
    role = Path(__file__).resolve().parent.parent / "roles/hatchet_docker"
    defaults = yaml.safe_load((role / "defaults/main.yml").read_text())
    assert defaults["hatchet_docker_work_loop_dispatch_paused"] is True
    compose = (role / "templates/docker-compose.yml.j2").read_text()
    worker = compose.split("  hatchet-work-loop:", 1)[1].split("    volumes:", 1)[0]
    assert re.search(r"WORK_LOOP_DISPATCH_PAUSED:.*hatchet_docker_work_loop_dispatch_paused.*bool", worker)
