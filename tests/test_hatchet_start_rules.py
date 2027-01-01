"""Unit tests for what the loop starts without a person and what it refuses."""

import sys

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
])
def test_a_word_of_an_excluded_kind_stops_the_start_but_not_an_approval(loop, capsys, words, plan, kind):
    vikunja = LoopVikunja({**new(f"{SIMPLE}<p>{words}</p>"), "labels": ("dev-job", "size:1")})
    answer = {**PLAN_ANSWER, **({"plan": plan} if plan else {})}
    assert loop("dev_job_run", vikunja, dev_plan=answer) == {"jobs": {7: "planned"}}
    assert not {"approved", "operator:step"} & vikunja.titles(7)
    assert f'"kind": "{kind}", "by": "words"' in capsys.readouterr().out
    assert loop("dispatch", vikunja)["dispatched"] == []


@pytest.mark.parametrize(("lines", "kind"), [
    ("+  state: absent", "delete"),
    ("+rm -rf /srv/data", "delete"),
    ("-  prevent_destroy = true", "delete"),
    ("-log_retention: 365d", "delete"),
    ("+++ b/roles/edge/templates/nftables.conf.j2", "firewall"),
    ("diff --git a/roles/edge/firewall.yml b/roles/edge/rules.yml\nrename from roles/edge/firewall.yml", "firewall"),
    ("+  db_password: x", "access"),
    ('+  capabilities = ["update"]', "access"),
    ("+++ b/policies/reader.hcl", "access"),
    ("-  image: app:1.9.2\n+  image: app:2.0.0", "major"),
    ("-  image: app:1.9.2\n+  image: app:1.10.0", ""),
    ("   state: absent\n+  color: blue", ""),
])
def test_the_diff_shows_a_change_only_the_operator_may_merge(loop, lines, kind):
    assert sys.modules["start_rules"].excluded_change(f"diff --git a/x b/x\n@@ -1 +1 @@\n{lines}\n") == kind


def test_a_pass_with_an_excluded_diff_waits_for_the_operator(loop, monkeypatch, capsys):
    done = "openhands:done https://github.com/o/r/pull/3 task=7 attempt=a repo=o/r head=abc reason=ok"
    labels = ("dev-job", "dev-job:planned", "openhands")
    vikunja = LoopVikunja({**new(SIMPLE), "labels": labels, "comments": ("openhands:dispatch task=7 attempt=a", done)})
    monkeypatch.setattr(sys.modules["dev_job"], "pull_state", lambda *args: ("success", [], "abc"))
    monkeypatch.setattr(sys.modules["dev_job"], "pull_diff", lambda *args: "+  state: absent")

    assert loop("dev_job_run", vikunja, dev_validate={"verdict": "pass"}) == {"jobs": {7: "ready"}}

    assert {"review", "operator:step"} <= vikunja.titles(7) and "dev-job:validated" not in vikunja.titles(7)
    assert '"kind": "delete", "by": "diff"' in capsys.readouterr().out
