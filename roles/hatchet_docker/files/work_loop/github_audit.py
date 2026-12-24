"""GitHub API helpers for the Hatchet work-loop workflows."""

import json
import os
import re
import time
import urllib.request
from functools import lru_cache
from urllib.parse import quote
from urllib.error import HTTPError

from hatchet_sdk import Context

from router_io import http_json

GITHUB_API = "https://api.github.com/repos/"
PR_URL = re.compile(r"https://github\.com/([^/\s]+)/([^/\s]+)/pull/(\d+)")


@lru_cache(maxsize=1)
def read_token(_half_hour: int) -> str:
    """Log in to OpenBao and mint the read-only GitHub token. It lives an hour and is used for half of that."""
    base = os.environ["OPENBAO_ADDR"].rstrip("/") + "/v1/"
    identity = {"role_id": os.environ["WORK_LOOP_OPENBAO_ROLE_ID"], "secret_id": os.environ["WORK_LOOP_OPENBAO_SECRET_ID"]}
    try:
        login = http_json(base + "auth/approle/login", "", identity)["auth"]["client_token"]
        return http_json(base + "github-openhands/token/work-loop-read", login)["data"]["token"]
    except (OSError, ValueError, KeyError) as error:
        raise RuntimeError(f"no GitHub read token from OpenBao: {error}") from error


def github_read(path: str, kind: str) -> bytes:
    """GET one GitHub API path in the given media type."""
    headers = {
        "Accept": f"application/vnd.github{kind}",
        "Authorization": f"Bearer {read_token(int(time.time() // 1800))}",
        "User-Agent": "hatchet-work-loop",
    }
    with urllib.request.urlopen(urllib.request.Request(GITHUB_API + path, headers=headers), timeout=30) as reply:
        return reply.read()


def github_json(path: str) -> dict | list:
    return json.loads(github_read(path, "+json"))


def review_outcome(owner: str, repo: str, number: str) -> str | None:
    """Return pass, fail, or None when the pull request has no PR Agent review check yet."""
    pull = github_json(f"{owner}/{repo}/pulls/{number}")
    runs = github_json(
        f"{owner}/{repo}/commits/{pull['head']['sha']}/check-runs?check_name=PR%20Agent%20-%20Review"
    ).get("check_runs", [])
    if not runs:
        return None
    latest = max(runs, key=lambda check: check.get("id", 0))
    conclusion = latest.get("conclusion")
    if conclusion in ("success", "neutral"):
        return "pass"
    if conclusion == "failure":
        return "fail"
    return None


def count_outcomes(pulls: list[tuple[str, str, str]], ctx: Context) -> tuple[int, int]:
    passed = reviewed = 0
    for owner, repo, number in pulls:
        try:
            outcome = review_outcome(owner, repo, number)
        except Exception as error:  # a GitHub error for one pull request counts as not reviewed
            ctx.log(f"warning: review check for {owner}/{repo} pull {number} failed: {type(error).__name__}")
            continue
        if outcome is None:
            continue
        reviewed += 1
        if outcome == "pass":
            passed += 1
    return passed, reviewed


def pull_checks(owner: str, repo: str, number: str, expected_head: str = "", known: bool = False) -> str:
    """Read readiness on one head; a changed head invalidates the result. A head known to be ready needs one request."""
    try:
        return _pull_checks(owner, repo, number, expected_head, known)
    except (OSError, ValueError, KeyError) as error:
        if isinstance(error, HTTPError) and (error.code == 401 or error.headers.get("x-ratelimit-remaining") == "0"):
            raise  # the job log then names the refused token or GitHub's request limit
        return "pending"


def _pull_checks(owner: str, repo: str, number: str, expected_head: str, known: bool) -> str:
    pull = github_json(f"{owner}/{repo}/pulls/{number}")
    if pull.get("merged"):
        return "merged"
    if pull.get("state") == "closed":
        return "closed-unmerged"
    head = pull["head"]["sha"]
    if expected_head and head != expected_head:
        return "head-changed"
    if (
        pull.get("state") != "open"
        or pull.get("draft")
        or pull.get("mergeable") is not True
        or pull.get("mergeable_state") != "clean"
    ):
        return "pending"
    if known:
        return "success"
    rules = github_json(f"{owner}/{repo}/rules/branches/{quote(pull['base']['ref'], safe='')}")
    required = {
        (check["context"], check.get("integration_id"))
        for rule in rules if rule.get("type") == "required_status_checks"
        for check in rule.get("parameters", {}).get("required_status_checks", [])
    }
    # The branch itself shows its classic required checks to every reader; the protection endpoint needs admin rights.
    branch = github_json(f"{owner}/{repo}/branches/{quote(pull['base']['ref'], safe='')}")
    classic = (branch.get("protection") or {}).get("required_status_checks") or {}
    required.update((check["context"], check.get("app_id")) for check in classic.get("checks", []))
    names = {name for name, _ in required}
    required.update((name, None) for name in classic.get("contexts", []) if name not in names)
    runs = []
    page = 1
    while True:
        batch = github_json(f"{owner}/{repo}/commits/{head}/check-runs?per_page=100&page={page}").get("check_runs", [])
        runs.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    latest = {}
    for check in sorted(runs, key=lambda item: item.get("id", 0)):
        latest[(check["name"], (check.get("app") or {}).get("id"))] = check
    page = 1
    statuses = {}
    while True:
        batch = github_json(f"{owner}/{repo}/commits/{head}/statuses?per_page=100&page={page}")
        for status in batch:
            statuses.setdefault(status["context"], status)
        if len(batch) < 100:
            break
        page += 1
    for name, status in statuses.items():
        latest.setdefault((name, None), {"status": "completed" if status["state"] != "pending" else "pending", "conclusion": status["state"]})
    checks = []
    for name, app in required:
        matches = [check for (context, source), check in latest.items() if context == name and (app in (None, -1) or app == source)]
        if not matches:
            return "pending"
        checks.extend(matches)
    if any(check.get("conclusion") in ("failure", "error", "cancelled", "timed_out", "action_required") for check in checks):
        return "failure"
    if any(check.get("status") != "completed" or check.get("conclusion") != "success" for check in checks):
        return "pending"
    current = github_json(f"{owner}/{repo}/pulls/{number}")
    if current["head"]["sha"] != head:
        return "head-changed"
    return "success" if (
        current.get("state") == "open"
        and not current.get("draft")
        and current.get("mergeable") is True
        and current.get("mergeable_state") == "clean"
    ) else "pending"


def pull_diff(owner: str, repo: str, number: str) -> str:
    """Return the pull request's unified diff."""
    return github_read(f"{owner}/{repo}/pulls/{number}", ".diff").decode("utf-8", "replace")
