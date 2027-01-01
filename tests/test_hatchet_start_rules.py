"""Unit tests for what the loop starts without a person and what it refuses."""

import pytest

from hatchet_work_loop_support import LoopVikunja

SIMPLE = "<p>repo: o/r</p>\n<p>Done-check: the unit test passes.</p>\n<p>Live-check: the page shows the unit.</p>"
PLAN_ANSWER = {"plan": "1. Show the unit.", "repo": "o/r"}


def new(description):
    return {"id": 7, "title": "Show the unit", "labels": ("dev-job",), "description": description}


@pytest.mark.parametrize("description", [
    SIMPLE, "repo: o/r\n<h3>Done-check</h3><ul><li>the unit test passes</li></ul><h3>Live-check</h3><p>the page shows it</p>",
])
def test_a_simple_task_is_approved_by_the_loop_and_dispatched(loop, description):
    vikunja = LoopVikunja({**new(description), "labels": ("dev-job", "size:2")})
    assert loop("dev_job_run", vikunja, dev_plan=PLAN_ANSWER) == {"jobs": {7: "planned"}}
    assert "approved" in vikunja.titles(7)
    assert loop("dispatch", vikunja)["dispatched"] == [7]


@pytest.mark.parametrize(("labels", "description"), [
    (("size:5",), SIMPLE), ((), SIMPLE), (("size:1", "size:2"), SIMPLE),
    *((("size:1", stop), SIMPLE) for stop in ("needs:split", "needs:info", "check:stale", "check:duplicate", "from:untrusted")),
    (("size:1",), SIMPLE.replace("Live-check: the page shows the unit.", "Live-check:")),
    (("size:1",), SIMPLE.replace("Done-check: the unit test passes.", "")),
    (("size:1",), SIMPLE + "<p>repo: o/other</p>"),
])
def test_any_other_task_waits_for_an_approval(loop, labels, description):
    vikunja = LoopVikunja({**new(description), "labels": ("dev-job", *labels)})
    assert loop("dev_job_run", vikunja, dev_plan=PLAN_ANSWER) == {"jobs": {7: "planned"}}
    assert not {"approved", "operator:step"} & vikunja.titles(7)
    assert loop("dispatch", vikunja)["dispatched"] == []


@pytest.mark.parametrize(("words", "answer", "kind"), [
    ("Delete the old snapshots.", {}, "delete"),
    ("Open a port in the firewall.", {}, "firewall"),
    ("Give the reader a new password.", {}, "access"),
    ("Take the next major version.", {}, "major"),
    ("Change the client's page.", {"excluded": "client"}, "client"),
    ("", {"plan": "1. Purge all stored data."}, "delete"),
])
def test_an_excluded_kind_is_refused_and_never_dispatched(loop, capsys, words, answer, kind):
    vikunja = LoopVikunja({**new(f"{SIMPLE}<p>{words}</p>"), "labels": ("dev-job", "size:1")})
    assert loop("dev_job_run", vikunja, dev_plan={**PLAN_ANSWER, **answer}) == {"jobs": {7: "planned"}}
    assert "approved" not in vikunja.titles(7) and "operator:step" in vikunja.titles(7)
    assert f'"kind": "{kind}"' in capsys.readouterr().out and kind in vikunja.texts(7)[0]
    assert loop("dispatch", vikunja)["dispatched"] == []
