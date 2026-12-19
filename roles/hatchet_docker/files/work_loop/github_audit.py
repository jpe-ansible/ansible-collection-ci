"""GitHub API helpers for the Hatchet work-loop workflows."""

import json
import re
import urllib.request

from hatchet_sdk import Context

GITHUB_API = "https://api.github.com/repos/"
PR_URL = re.compile(r"https://github\.com/([^/\s]+)/([^/\s]+)/pull/(\d+)")


def github_json(path: str) -> dict:
    """GET one public GitHub API path without credentials and return its parsed JSON."""
    request = urllib.request.Request(
        GITHUB_API + path,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "hatchet-work-loop"},
    )
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.load(reply)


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


def pull_checks(owner: str, repo: str, number: str) -> str:
    """Return success, failure or pending for the check runs on the pull request's head commit."""
    pull = github_json(f"{owner}/{repo}/pulls/{number}")
    runs = github_json(f"{owner}/{repo}/commits/{pull['head']['sha']}/check-runs?per_page=100").get("check_runs", [])
    if not runs or any(check.get("status") != "completed" for check in runs):
        return "pending"
    if all(check.get("conclusion") in ("success", "neutral", "skipped") for check in runs):
        return "success"
    return "failure"


def pull_diff(owner: str, repo: str, number: str) -> str:
    """Return the pull request's unified diff, read without credentials."""
    request = urllib.request.Request(
        GITHUB_API + f"{owner}/{repo}/pulls/{number}",
        headers={"Accept": "application/vnd.github.diff", "User-Agent": "hatchet-work-loop"},
    )
    with urllib.request.urlopen(request, timeout=30) as reply:
        return reply.read().decode("utf-8", "replace")
