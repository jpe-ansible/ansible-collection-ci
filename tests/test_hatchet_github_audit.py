"""Tests for Hatchet audit outcomes and GitHub pull checks."""

import sys
from urllib.error import HTTPError

import pytest

from hatchet_work_loop_support import FakeContext, work_loop  # noqa: F401


def github_responses(monkeypatch, *, pull=None, checks=None, required=None, protection=None, statuses=None, next_pull=None):
    audit = sys.modules["github_audit"]
    current = {"state": "open", "draft": False, "mergeable": True, "mergeable_state": "clean", "head": {"sha": "abc"}, "base": {"ref": "develop"}}
    current.update(pull or {})
    checks = checks if checks is not None else [{"id": 1, "name": "ci", "status": "completed", "conclusion": "success", "app": {"id": 5}}]
    required = required if required is not None else [{"context": "ci", "integration_id": 5}]
    calls = []

    def reply(path):
        calls.append(path)
        if "/pulls/" in path:
            return next_pull if next_pull and calls.count(path) > 1 else current
        if "/rules/branches/" in path:
            return [{"type": "required_status_checks", "parameters": {"required_status_checks": required}}]
        if "/branches/" in path:
            return {"protection": {"required_status_checks": protection}} if protection else {"name": "develop"}
        page = int(path.rsplit("page=", 1)[1])
        if "/check-runs?" in path:
            return {"check_runs": checks[(page - 1) * 100:page * 100]}
        if "/statuses?" in path:
            return (statuses or [])[(page - 1) * 100:page * 100]
        raise AssertionError(path)

    monkeypatch.setattr(audit, "github_json", reply)
    return audit, calls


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


def test_a_head_known_to_be_ready_needs_one_request(work_loop, monkeypatch):
    audit, calls = github_responses(monkeypatch)
    assert audit.pull_checks("o", "r", "3", "abc", known=True) == "success" and len(calls) == 1


@pytest.mark.parametrize(("pull", "outcome"), [
    ({"state": "closed"}, "closed-unmerged"), ({"state": "closed", "merged": True}, "merged"),
    ({"draft": True}, "pending"), ({"mergeable": False}, "pending"), ({"mergeable": None}, "pending"),
    ({"mergeable_state": "blocked"}, "pending"), ({"mergeable_state": "unknown"}, "pending"),
    ({"mergeable_state": None}, "pending"), ({"mergeable_state": "clean"}, "success"),
    ({"head": {"sha": "changed"}}, "head-changed"), ({}, "success"),
])
def test_ready_requires_open_non_draft_mergeable_current_head(work_loop, monkeypatch, pull, outcome):
    audit, _ = github_responses(monkeypatch, pull=pull)
    assert audit.pull_checks("o", "r", "3", "abc") == outcome


def test_missing_mergeable_state_is_not_ready(work_loop, monkeypatch):
    audit, _ = github_responses(monkeypatch)
    reply = audit.github_json

    def missing_state(path):
        result = reply(path)
        if "/pulls/" in path:
            result = dict(result)
            result.pop("mergeable_state", None)
        return result

    monkeypatch.setattr(audit, "github_json", missing_state)
    assert audit.pull_checks("o", "r", "3", "abc") == "pending"


@pytest.mark.parametrize(("status", "conclusion", "outcome"), [
    ("completed", "success", "success"), ("completed", "failure", "failure"),
    ("in_progress", None, "pending"), ("completed", "skipped", "pending"), ("completed", "neutral", "pending"),
])
def test_required_checks_require_completed_success(work_loop, monkeypatch, status, conclusion, outcome):
    check = {"id": 1, "name": "ci", "status": status, "conclusion": conclusion, "app": {"id": 5}}
    audit, _ = github_responses(monkeypatch, checks=[check])
    assert audit.pull_checks("o", "r", "3", "abc") == outcome


def test_missing_required_check_and_wrong_app_are_pending(work_loop, monkeypatch):
    checks = [[], [{"id": 1, "name": "ci", "status": "completed", "conclusion": "success", "app": {"id": 99}}]]
    for rows in checks:
        audit, _ = github_responses(monkeypatch, checks=rows)
        assert audit.pull_checks("o", "r", "3", "abc") == "pending"


def test_check_run_pagination_includes_required_check_after_first_hundred(work_loop, monkeypatch):
    checks = [{"id": i, "name": f"optional-{i}", "status": "completed", "conclusion": "success"} for i in range(100)]
    checks.append({"id": 101, "name": "ci", "status": "completed", "conclusion": "failure", "app": {"id": 5}})
    audit, calls = github_responses(monkeypatch, checks=checks)
    assert audit.pull_checks("o", "r", "3", "abc") == "failure"
    assert any("check-runs?per_page=100&page=2" in call for call in calls)


def test_ready_is_revoked_if_head_changes_during_check_read(work_loop, monkeypatch):
    latest = {"state": "open", "draft": False, "mergeable": True, "head": {"sha": "new"}}
    audit, _ = github_responses(monkeypatch, next_pull=latest)
    assert audit.pull_checks("o", "r", "3", "abc") == "head-changed"


def test_classic_required_status_is_checked(work_loop, monkeypatch):
    args = {"required": [], "checks": [], "protection": {"contexts": ["legacy"]}}
    audit, _ = github_responses(monkeypatch, **args, statuses=[{"context": "legacy", "state": "success"}])
    assert audit.pull_checks("o", "r", "3", "abc") == "success"
    audit, _ = github_responses(monkeypatch, **args)
    assert audit.pull_checks("o", "r", "3", "abc") == "pending"


@pytest.mark.parametrize("checks", [[], [{"id": 1, "name": "optional", "status": "completed", "conclusion": "failure"}]])
def test_known_empty_required_checks_are_ready_regardless_of_optional_runs(work_loop, monkeypatch, checks):
    audit, calls = github_responses(monkeypatch, required=[], protection={"contexts": [], "checks": []}, checks=checks)
    assert audit.pull_checks("o", "r", "3", "abc") == "success"
    assert calls.count("o/r/pulls/3") == 2


@pytest.mark.parametrize(("state", "outcome"), [(None, "pending"), ("failure", "failure"), ("success", "success")])
def test_a_classic_context_is_required_beside_the_ruleset_checks(work_loop, monkeypatch, state, outcome):
    statuses = [{"context": "legacy", "state": state}] if state else []
    audit, _ = github_responses(monkeypatch, statuses=statuses, protection={"contexts": ["legacy"]})
    assert audit.pull_checks("o", "r", "3", "abc") == outcome


@pytest.mark.parametrize(("code", "left", "raised"), [(403, "0", True), (401, "12", True), (403, "12", False)])
def test_only_a_refused_token_and_the_request_limit_are_errors(work_loop, monkeypatch, code, left, raised):
    def refuse(path):
        raise HTTPError(path, code, "refused", {"x-ratelimit-remaining": left}, None)

    audit = sys.modules["github_audit"]
    monkeypatch.setattr(audit, "github_json", refuse)
    if raised:
        with pytest.raises(HTTPError, match="refused"):
            audit.pull_checks("o", "r", "3", "abc")
    else:
        assert audit.pull_checks("o", "r", "3", "abc") == "pending"


def test_the_read_token_is_minted_once_and_a_failed_login_is_an_error(work_loop, monkeypatch):
    audit = sys.modules["github_audit"]
    for name, value in {"OPENBAO_ADDR": "https://store", "WORK_LOOP_OPENBAO_ROLE_ID": "r", "WORK_LOOP_OPENBAO_SECRET_ID": "s"}.items():
        monkeypatch.setenv(name, value)
    calls = []

    def store(url, key, body=None):
        calls.append((url, key, body))
        return {"auth": {"client_token": "login"}} if body else {"data": {"token": "read"}}

    monkeypatch.setattr(audit, "http_json", store)
    assert audit.read_token(1) == audit.read_token(1) == "read"
    assert calls == [
        ("https://store/v1/auth/approle/login", "", {"role_id": "r", "secret_id": "s"}),
        ("https://store/v1/github-openhands/token/work-loop-read", "login", None),
    ]

    def down(*_args):
        raise OSError("down")

    monkeypatch.setattr(audit, "http_json", down)
    monkeypatch.setattr(audit.time, "time", lambda: 0)
    with pytest.raises(RuntimeError, match="no GitHub read token"):
        audit.pull_checks("o", "r", "3")
