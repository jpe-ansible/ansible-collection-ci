"""Tests for Hatchet audit outcomes and GitHub pull checks."""

import sys
from urllib.error import HTTPError

import pytest

from hatchet_work_loop_support import FakeContext, work_loop  # noqa: F401


def check(name="ci", conclusion="SUCCESS", id=1, run=1, workflow="CI", suite="COMPLETED"):
    file = {"path": f"{workflow.lower()}.yml"}
    workflow_run = {"databaseId": run, "event": "pull_request", "file": file, "workflow": {"name": workflow}}
    suite = {"status": suite, "workflowRun": workflow_run}
    return {"databaseId": id, "name": name, "conclusion": conclusion, "url": "https://log", "checkSuite": suite}


def thread(author="Bot", association="NONE", resolved=False):
    first = {"body": "Add a test.", "authorAssociation": association, "author": {"__typename": author}}
    return {"id": "T1", "isResolved": resolved, "path": "a.py", "line": 4, "comments": {"nodes": [first]}}


def review(state="CHANGES_REQUESTED", head="abc"):
    return {"state": state, "body": "Wrong default.", "commit": {"oid": head}}


VERDICT = check("openhands / openhands/verdict", workflow="Review")
REVIEW = check("openhands / openhands/review", workflow="Review")
GATE = {"type": "workflows", "parameters": {"workflows": [{"path": "ci.yml"}, {"path": "gate.yml"}]}}


@pytest.fixture
def pull_state(work_loop, monkeypatch):  # noqa: F811
    """Ask for the state of one pull request that GitHub describes with the given fields, 100 checks per answer."""
    audit = sys.modules["github_audit"]

    def ask(checks=(check(), REVIEW, VERDICT), threads=(), reviews=(), rules=(), **fields):
        def graphql(url, key, body):
            start = int(body["variables"]["after"] or 0)
            page = {"hasNextPage": len(checks) > start + 100, "endCursor": str(start + 100)}
            contexts = {"nodes": list(checks[start:start + 100]), "pageInfo": page}
            pull = {
                "state": "OPEN", "isDraft": False, "headRefOid": "abc", "baseRefName": "develop",
                "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
                "reviewThreads": {"nodes": list(threads)}, "latestOpinionatedReviews": {"nodes": list(reviews)},
                "commits": {"nodes": [{"commit": {"statusCheckRollup": {"contexts": contexts} if checks else None}}]},
                **fields,
            }
            return {"data": {"repository": {"pullRequest": pull}}}

        required = {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "ci"}]}}
        monkeypatch.setattr(audit, "read_token", lambda _half_hour: "t")
        monkeypatch.setattr(audit, "http_json", graphql)
        monkeypatch.setattr(audit, "github_json", lambda path: [required, *rules])
        state, found, head = audit.pull_state("o", "r", "3")
        assert head == "abc"
        return state, found

    return ask


def test_outcomes_count_only_pull_requests_that_have_a_review(work_loop, monkeypatch):
    conclusions = {"1": "success", "2": "failure", "3": None}

    def fake_github(path):
        if "/pulls/" in path:
            return {"head": {"sha": path.rsplit("/", 1)[-1]}}
        conclusion = conclusions[path.split("/commits/")[1].split("/")[0]]
        return {"check_runs": [] if conclusion is None else [{"id": 1, "conclusion": conclusion}]}

    audit = sys.modules["github_audit"]
    monkeypatch.setattr(audit, "github_json", fake_github)
    assert audit.count_outcomes([("o", "r", number) for number in conclusions], FakeContext()) == (1, 2)


def test_check_pages_from_different_heads_are_unknown(work_loop, monkeypatch):
    audit = sys.modules["github_audit"]
    checks = [check(f"optional-{number}") for number in range(98)] + [check(), REVIEW, VERDICT]
    heads = []

    def graphql(_url, _token, body):
        start = int(body["variables"]["after"] or 0)
        head = "abc" if start == 0 else "def"
        heads.append(head)
        contexts = {
            "nodes": checks[start:start + 100],
            "pageInfo": {"hasNextPage": start == 0, "endCursor": "100"},
        }
        pull = {
            "state": "OPEN", "isDraft": False, "headRefOid": head, "baseRefName": "develop",
            "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
            "reviewThreads": {"nodes": []}, "latestOpinionatedReviews": {"nodes": []},
            "commits": {"nodes": [{"commit": {"statusCheckRollup": {"contexts": contexts}}}]},
        }
        return {"data": {"repository": {"pullRequest": pull}}}

    required = {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "ci"}]}}
    monkeypatch.setattr(audit, "read_token", lambda _half_hour: "t")
    monkeypatch.setattr(audit, "http_json", graphql)
    monkeypatch.setattr(audit, "github_json", lambda _path: [required])

    assert audit.pull_state("o", "r", "3") == ("unknown", [], "")
    assert heads == ["abc", "def"]


@pytest.mark.parametrize(("pull", "state", "reasons"), [
    ({}, "success", []),
    ({"mergeStateStatus": "BLOCKED", "rules": [{"type": "update"}]}, "success", []),
    ({"mergeStateStatus": "BLOCKED", "rules": [{"type": "update"}, GATE]}, "pending", ["no success from gate.yml"]),
    ({"mergeStateStatus": "BLOCKED"}, "pending", ["GitHub says BLOCKED"]),
    ({"mergeStateStatus": "BEHIND"}, "pending", ["GitHub says BEHIND"]),  # the sweep that merges brings the base in
    ({"state": "MERGED"}, "merged", []), ({"state": "CLOSED"}, "closed-unmerged", []),
    ({"mergeable": "UNKNOWN"}, "unknown", []), ({"isDraft": True}, "pending", ["a draft"]),
    ({"reviews": [review(head="old")]}, "pending", ["changes requested at an earlier head"]),
    ({"threads": [thread(resolved=True)]}, "success", []),
])
def test_ready_means_that_github_would_merge_this_head(pull_state, pull, state, reasons):
    assert pull_state(**pull) == (state, reasons)


@pytest.mark.parametrize(("checks", "reasons"), [
    ([], ["no check has started"]),
    ([check(), REVIEW], ["no success from openhands / openhands/verdict"]),
    ([REVIEW, VERDICT], ["no success from ci"]),
    ([check(conclusion="SKIPPED"), REVIEW, VERDICT], ["no success from ci"]),
    ([check(), check("lint", "FAILURE"), check("slow", None), REVIEW, VERDICT], ["checks run"]),
    ([check(suite="IN_PROGRESS"), REVIEW, VERDICT], ["checks run"]),  # the run has not started all its jobs
])
def test_a_missing_or_running_check_waits(pull_state, checks, reasons):
    assert pull_state(checks) == ("pending", reasons)


@pytest.mark.parametrize("checks", [
    [check("ci", "FAILURE", id=9), check(id=1, run=2)],
    [check(), check("Gate", "CANCELLED"), check("gate / Gate", run=2), check(run=2)],
])
def test_a_check_that_a_newer_run_replaced_does_not_count(pull_state, checks):
    assert pull_state([*checks, REVIEW, VERDICT]) == ("success", [])


def test_a_repair_names_everything_the_coder_can_settle(pull_state):
    passed = [check(f"optional-{number}") for number in range(100)]
    red = [*passed, check("ci", "FAILURE"), {"name": "legacy", "conclusion": "ERROR", "url": "https://status"}, VERDICT]
    threads = [thread(), thread("User", "MEMBER"), thread("User", "NONE")]
    assert pull_state(red, threads, [review()], mergeable="CONFLICTING") == ("repair", [
        "merge conflict with develop", "check failed: ci https://log", "check failed: legacy https://status",
        "open thread T1 at a.py:4: Add a test.", "open thread T1 at a.py:4: Add a test.",
        "changes requested: Wrong default.",
    ])
    assert pull_state([], mergeable="CONFLICTING") == ("repair", ["merge conflict with develop"])


def test_an_open_thread_by_an_outsider_waits_for_a_person(pull_state):
    state, found = pull_state(threads=[thread("User", "CONTRIBUTOR")])
    assert state == "failure" and "a person decides" in found[0] and "Add a test." not in found[0]


@pytest.mark.parametrize(("checks", "names"), [
    ([check(), check("openhands / openhands/review", "FAILURE")], "openhands / openhands/review"),
    ([check(), check("lint", "CANCELLED"), REVIEW], "lint"),
    ([check()], "openhands / openhands/review"),  # the repository has no review workflow
])
def test_a_check_that_the_coder_cannot_turn_green_is_a_failure(pull_state, checks, names):
    assert pull_state(checks) == ("failure", [f"no result from {names}"])


def test_an_answer_with_errors_is_an_error(work_loop, monkeypatch):  # noqa: F811
    audit = sys.modules["github_audit"]
    monkeypatch.setattr(audit, "read_token", lambda _half_hour: "t")
    monkeypatch.setattr(audit, "http_json", lambda *_args: {"errors": [{"message": "not accessible"}]})
    with pytest.raises(RuntimeError, match="not accessible"):
        audit.pull_state("o", "r", "3")


@pytest.mark.parametrize(("code", "left", "raised"), [(403, "0", True), (401, "12", True), (403, "12", False)])
def test_only_a_refused_token_and_the_request_limit_are_errors(work_loop, monkeypatch, code, left, raised):
    def refuse(url, key, body):
        raise HTTPError(url, code, "refused", {"x-ratelimit-remaining": left}, None)

    audit = sys.modules["github_audit"]
    monkeypatch.setattr(audit, "read_token", lambda _half_hour: "t")
    monkeypatch.setattr(audit, "http_json", refuse)
    if raised:
        with pytest.raises(HTTPError, match="refused"):
            audit.pull_state("o", "r", "3")
    else:
        assert audit.pull_state("o", "r", "3") == ("unknown", [], "")


def test_the_read_token_is_minted_once_and_a_failed_login_is_an_error(work_loop, monkeypatch):
    audit = sys.modules["github_audit"]
    for name, value in {"OPENBAO_ADDR": "https://store", "WORK_LOOP_OPENBAO_ROLE_ID": "r", "WORK_LOOP_OPENBAO_SECRET_ID": "s"}.items():
        monkeypatch.setenv(name, value)
    calls = []

    def store(url, key, body=None):
        calls.append((url, key, body))
        return {"auth": {"client_token": "login"}} if body else {"data": {"token": "read"}}

    monkeypatch.setattr(sys.modules["router_io"], "http_json", store)
    assert audit.read_token(1) == audit.read_token(1) == "read"
    assert calls == [
        ("https://store/v1/auth/approle/login", "", {"role_id": "r", "secret_id": "s"}),
        ("https://store/v1/github-openhands/token/work-loop-read", "login", None),
    ]

    def down(*_args):
        raise OSError("down")

    monkeypatch.setattr(sys.modules["router_io"], "http_json", down)
    monkeypatch.setattr(audit.time, "time", lambda: 0)
    with pytest.raises(RuntimeError, match="no GitHub read token"):
        audit.pull_state("o", "r", "3")
