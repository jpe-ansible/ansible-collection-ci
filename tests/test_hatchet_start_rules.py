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


def diff(path, *lines):
    return "\n".join([f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}", "@@ -1 +1 @@", *lines])


@pytest.mark.parametrize(("change", "kind"), [
    (diff("x.yml", "+  state: absent"), "delete"),
    (diff("x.sh", "+rm -rf /srv/data"), "delete"),
    (diff("x.tf", "-  prevent_destroy = true"), "delete"),
    (diff("x.yml", "-log_retention: 365d"), "delete"),
    (diff("x.tf", '-resource "vm" "a" {', '-  name = "a"', "-}"), "delete"),
    ("diff --git a/vms.tf b/vms.tf\ndeleted file mode 100644\n--- a/vms.tf\n+++ /dev/null\n@@ -1 +0,0 @@\n-  a = 1", "delete"),
    ("diff --git a/edge/firewall.yml b/edge/rules.yml\nrename from edge/firewall.yml\nrename to edge/rules.yml", "firewall"),
    (diff("x.yml", "+  db_password: x"), "access"),
    (diff("policies/reader.hcl", "+  color = 1"), "access"),
    (diff("x.yml", "-  image: app:1.9.2", "+  image: app:2.0.0"), "major"),
    (diff("x.yml", "-  image: app:2.1.0", "+  image: app:1.9.0"), "major"),
    (diff("x.yml", "-  version: v5", "+  version: v6"), "major"),
    (diff("x.yml", f"-  image: db:16@sha256:{'a' * 64}", f"+  image: db:17@sha256:{'b' * 64}"), "major"),
    (diff(".github/workflows/ci.yml", "+  timeout-minutes: 30"), "guard"),
    (diff("roles/hatchet_docker/files/work_loop/start_rules.py", "+x = 1"), "guard"),
    (diff("tests/test_a.py", "-def test_limit():", "-    assert x"), "guard"),
    (diff("x.sql", "--- a/notes.md", "+drop table users;"), "delete"),
    (diff("x.yml", "-  image: app:1.9.2", "+  image: app:1.10.0"), ""),
    (diff("x.yml", "   state: absent", "-  color: red", "+  color: blue", "+# the password stays"), ""),
    (diff("README.md", "+It never deletes data."), ""),
    (diff("tests/test_a.py", "+    password = 'x'"), ""),
])
def test_the_diff_shows_a_change_the_loop_may_not_merge(loop, change, kind):
    assert sys.modules["start_rules"].excluded_change(change) == kind


def test_a_pass_with_an_excluded_diff_waits_for_a_person(loop, monkeypatch, capsys):
    done = "openhands:done https://github.com/o/r/pull/3 task=7 attempt=a repo=o/r head=abc reason=ok"
    labels = ("dev-job", "dev-job:planned", "openhands")
    vikunja = LoopVikunja({**new(SIMPLE), "labels": labels, "comments": ("openhands:dispatch task=7 attempt=a", done)})
    monkeypatch.setattr(sys.modules["dev_job"], "pull_state", lambda *args: ("success", [], "abc"))
    monkeypatch.setattr(sys.modules["dev_job"], "pull_diff", lambda *args: "+  state: absent")

    assert loop("dev_job_run", vikunja, dev_validate={"verdict": "pass"}) == {"jobs": {7: "ready"}}

    assert "review" in vikunja.titles(7) and not {"operator:step", "dev-job:validated"} & vikunja.titles(7)
    assert '"kind": "delete", "by": "diff"' in capsys.readouterr().out
