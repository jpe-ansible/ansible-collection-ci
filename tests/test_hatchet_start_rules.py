"""Unit tests for the tasks that the loop starts without a person."""

import pytest
from hatchet_work_loop_support import LoopVikunja

SIMPLE = "<p>repo: o/r</p>\n<p>Done-check: the unit test passes.</p>\n<p>Live-check: the page shows the unit.</p>"
PLAN_ANSWER = {"plan": "1. Show the unit.", "repo": "o/r"}


def new(description):
    return {"id": 7, "title": "Show the unit", "labels": ("dev-job",), "description": description}


@pytest.mark.parametrize("description", [
    SIMPLE, "repo: o/r\n<h3>Done-check</h3><ul><li>the unit test passes</li></ul><h3>Live-check</h3><p>the page shows it</p>",
    SIMPLE.replace("repo: o/r", "repo:&nbsp;<code>o/r</code>"),
    SIMPLE + "<p>This text is wip, the data follows.</p>",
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
    (("size:1",), "<p>repo: o/r</p><p>Live-check:</p><p>Done-check: the unit test passes.</p>"),
    (("size:1",), "<p>repo: o/r</p><p>Done-check: the unit test passes.</p><p>Live-check:</p><p>Notes</p>"),
    (("size:1",), SIMPLE.replace("the page shows the unit", "not proven live")),
    (("size:1",), SIMPLE.replace("Done-check: the unit test passes.", "")),
    (("size:1",), SIMPLE + "<p>repo: o/other</p>"),
])
def test_any_other_task_waits_for_an_approval(loop, labels, description):
    vikunja = LoopVikunja({**new(description), "labels": ("dev-job", *labels)})
    assert loop("dev_job_run", vikunja, dev_plan=PLAN_ANSWER) == {"jobs": {7: "planned"}}
    assert not {"approved", "operator:step"} & vikunja.titles(7)
    assert loop("dispatch", vikunja)["dispatched"] == []


@pytest.mark.parametrize("kind", ["delete", "firewall", "access", "major", "client"])
def test_a_kind_the_planner_names_goes_to_the_operator(loop, capsys, kind):
    vikunja = LoopVikunja({**new(SIMPLE), "labels": ("dev-job", "size:1")})
    assert loop("dev_job_run", vikunja, dev_plan={**PLAN_ANSWER, "excluded": kind}) == {"jobs": {7: "planned"}}
    assert "approved" not in vikunja.titles(7) and "operator:step" in vikunja.titles(7)
    assert f'"kind": "{kind}", "by": "planner"' in capsys.readouterr().out and kind in vikunja.texts(7)[0]
    assert loop("dispatch", vikunja)["dispatched"] == []


@pytest.mark.parametrize(("words", "plan", "kind"), [
    ("Delete <strong>the old daily</strong> snapshots.", "", "delete"),
    ("Destroy the old guest.", "", "delete"),
    ("Remove the VM and its disk.", "", "delete"),
    ("Shorten the retention to 30 days.", "", "delete"),
    ("", "1. Purge all stored data.", "delete"),
    ("Open a port in the firewall.", "", "firewall"),
    ("Show the API&nbsp;key.", "", "access"),
    ("Rotate the access token.", "", "access"),
    ("Add the secret.", "", "access"),
    ("Widen the policy.", "", "access"),
    ("Take the next major version.", "", "major"),
    ("Take the next major version.", "1. Remove the old pin.", "major"),
    ("How long to keep", "days: 30", "delete"),
])
def test_a_word_of_an_excluded_kind_stops_the_start_but_not_an_approval(loop, capsys, words, plan, kind):
    vikunja = LoopVikunja({**new(f"{SIMPLE}<p>{words}</p>"), "labels": ("dev-job", "size:1")})
    answer = {**PLAN_ANSWER, **({"plan": plan} if plan else {})}
    assert loop("dev_job_run", vikunja, dev_plan=answer) == {"jobs": {7: "planned"}}
    assert not {"approved", "operator:step"} & vikunja.titles(7)
    assert f'"kind": "{kind}", "by": "words"' in capsys.readouterr().out
    assert loop("dispatch", vikunja)["dispatched"] == []


@pytest.mark.parametrize(("answer", "words", "line"), [
    ({"excluded": "firewall"}, "", '"kind": "firewall", "by": "planner"'),
    ({}, "Rotate the access token.", '"kind": "access", "by": "words"'),
    ({}, "", '"kind": "no-plan", "by": "planner"'),
    ({"excluded": "delete", "repo": "x/y"}, "Delete the old log.", '"kind": "repository", "by": "allowlist"'),
])
def test_a_refusal_without_a_plan_leaves_one_line_with_its_kind(loop, capsys, answer, words, line):
    vikunja = LoopVikunja({**new(f"{words} Done-check: the unit test passes."), "labels": ("dev-job", "size:1")})
    assert loop("dev_job_run", vikunja, dev_plan={**PLAN_ANSWER, "plan": "", **answer}) == {"jobs": {7: "blocked"}}
    refusals = [row for row in capsys.readouterr().out.splitlines() if '"event": "refused"' in row]
    assert len(refusals) == 1 and line in refusals[0]


def test_a_repository_outside_the_allowlist_is_refused(loop, capsys):
    vikunja = LoopVikunja({**new(SIMPLE.replace("o/r", "client/app")), "labels": ("dev-job", "size:1")})
    loop("dev_job_run", vikunja, dev_plan={**PLAN_ANSWER, "repo": "client/app"})
    assert "approved" not in vikunja.titles(7) and loop("dispatch", vikunja)["dispatched"] == []
    assert '"kind": "repository", "by": "allowlist"' in capsys.readouterr().out


def test_a_result_for_a_foreign_repository_is_refused_once_before_github_is_asked(loop, capsys):
    done = "openhands:done https://github.com/evil/r/pull/3 task=7 attempt=a repo=evil/r head=abc reason=ok"
    planned = {"labels": ("dev-job", "dev-job:planned", "openhands"), "comments": ("openhands:dispatch task=7 attempt=a", done)}
    vikunja = LoopVikunja({**new(SIMPLE), **planned})
    for dummy in range(2):
        assert loop("dev_job_run", vikunja) == {"jobs": {7: "blocked"}}
    assert "not on the allowlist" in vikunja.texts(7)[0]
    assert capsys.readouterr().out.count('"kind": "repository", "by": "allowlist"') == 1
