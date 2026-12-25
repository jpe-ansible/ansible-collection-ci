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
# The checks of the review workflow. The coder has no right to write a check, so it cannot accept its own work.
REVIEW_CHECK = "openhands / openhands/review"
VERDICT_CHECK = "openhands / openhands/verdict"
PASSED = ("SUCCESS", "NEUTRAL", "SKIPPED")
REPAIRABLE = ("FAILURE", "ERROR", "TIMED_OUT")
COLLEAGUES = ("OWNER", "MEMBER", "COLLABORATOR")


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
    """Return pass, fail, or None when the reviewer gave no verdict on the head."""
    pull = github_json(f"{owner}/{repo}/pulls/{number}")
    runs = github_json(
        f"{owner}/{repo}/commits/{pull['head']['sha']}/check-runs?check_name={quote(VERDICT_CHECK, safe='')}"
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


PULL = """
query ($owner: String!, $repo: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $repo) { pullRequest(number: $number) {
    state isDraft headRefOid baseRefName mergeable mergeStateStatus
    latestOpinionatedReviews(first: 50, writersOnly: true) { nodes { state body commit { oid } } }
    reviewThreads(first: 100) { nodes {
      id isResolved path line comments(first: 1) { nodes { body authorAssociation author { __typename } } }
    } }
    commits(last: 1) { nodes { commit { statusCheckRollup { contexts(first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        ... on CheckRun { databaseId name conclusion url: detailsUrl
          checkSuite { status workflowRun { databaseId event file { path } workflow { name } } } }
        ... on StatusContext { name: context conclusion: state url: targetUrl }
      }
    } } } } }
  } }
}
"""


def read_pull(owner: str, repo: str, number: str) -> dict:
    """Read a pull request with its reviews, its threads and, as `checks`, every check on its head."""
    variables = {"owner": owner, "repo": repo, "number": int(number), "after": None}
    checks: list[dict] = []
    while True:
        token = read_token(int(time.time() // 1800))
        reply = http_json("https://api.github.com/graphql", token, {"query": PULL, "variables": variables})
        if reply.get("errors"):
            raise RuntimeError(f"GitHub did not answer the pull request query: {reply['errors'][0]['message']}")
        pull = reply["data"]["repository"]["pullRequest"]
        rollup = pull["commits"]["nodes"][0]["commit"]["statusCheckRollup"]
        if rollup:
            checks += rollup["contexts"]["nodes"]
        if not rollup or not rollup["contexts"]["pageInfo"]["hasNextPage"]:
            return {**pull, "checks": current_checks(checks)}
        variables["after"] = rollup["contexts"]["pageInfo"]["endCursor"]


def run(check: dict) -> dict:
    """Return the workflow run a check belongs to."""
    return (check.get("checkSuite") or {}).get("workflowRun") or {"databaseId": 0}


def current_checks(checks: list[dict]) -> list[dict]:
    """Leave out what a newer run of the same workflow, or a newer check of the same name, replaced."""
    newest, latest = {}, {}
    for check in sorted(checks, key=lambda item: (run(item)["databaseId"], item.get("databaseId") or 0), reverse=True):
        workflow = (run(check).get("event"), (run(check).get("workflow") or {}).get("name"))
        if newest.setdefault(workflow, run(check)["databaseId"]) == run(check)["databaseId"]:
            latest.setdefault((workflow, check["name"]), check)
    return list(latest.values())


def findings(pull: dict) -> list[str]:
    """Name everything on the pull request that the coder can repair, one entry each.

    The conflict comes first: the dispatch comment cuts a long list at its end.
    """
    found = [f"merge conflict with {pull['baseRefName']}"] if pull["mergeable"] == "CONFLICTING" else []
    found += [
        f"check failed: {check['name']} {check['url']}"
        for check in pull["checks"] if check["conclusion"] in REPAIRABLE and check["name"] != REVIEW_CHECK
    ]
    for thread in pull["reviewThreads"]["nodes"]:
        first = thread["comments"]["nodes"][0]
        # Anyone may write on a public pull request: only an App or a person with rights here gives the coder work.
        known = (first["author"] or {}).get("__typename") == "Bot" or first["authorAssociation"] in COLLEAGUES
        if known and not thread["isResolved"]:
            found.append(f"open thread {thread['id']} at {thread['path']}:{thread['line'] or ''}: {first['body'][:600]}")
    for review in pull["latestOpinionatedReviews"]["nodes"]:
        if review["state"] == "CHANGES_REQUESTED" and (review["commit"] or {}).get("oid") == pull["headRefOid"]:
            found.append(f"changes requested: {review['body'][:600]}")
    return found


def pull_state(owner: str, repo: str, number: str) -> tuple[str, list[str], str]:
    """Return the state of the pull request, the reasons for it, and the head they belong to.

    `success`: this head can be merged and the reviewer accepted it. `repair` comes with the findings for the coder,
    `failure` with the checks that only a new run can turn green, `pending` with what is still missing, and `unknown`
    means that GitHub has no answer yet.
    """
    try:
        pull = read_pull(owner, repo, number)
        rules = github_json(f"{owner}/{repo}/rules/branches/{quote(pull['baseRefName'], safe='')}")
    except (OSError, ValueError, KeyError) as error:
        if isinstance(error, HTTPError) and (error.code == 401 or error.headers.get("x-ratelimit-remaining") == "0"):
            raise  # the job log then names the refused token or GitHub's request limit
        return "unknown", [], ""
    return *merge_state(pull, rules), pull["headRefOid"]


def merge_state(pull: dict, rules: list[dict]) -> tuple[str, list[str]]:
    if pull["state"] != "OPEN":
        return "merged" if pull["state"] == "MERGED" else "closed-unmerged", []
    if "UNKNOWN" in (pull["mergeable"], pull["mergeStateStatus"]):
        return "unknown", []
    if any(
        check["conclusion"] in (None, "PENDING", "EXPECTED")
        or (check.get("checkSuite") or {}).get("status", "COMPLETED") != "COMPLETED"  # more jobs of this run can follow
        for check in pull["checks"]
    ):
        return "pending", ["checks run"]  # one repair then carries the findings of every check
    if not pull["checks"] and pull["mergeable"] != "CONFLICTING":  # GitHub starts no check on a conflict
        return "pending", ["no check has started"]
    if found := findings(pull):
        return "repair", found
    if not all(thread["isResolved"] for thread in pull["reviewThreads"]["nodes"]):
        return "failure", ["an open thread by an account without rights here, a person decides"]
    passed = {check["name"] for check in pull["checks"] if check["conclusion"] == "SUCCESS"}
    stuck = {check["name"] for check in pull["checks"] if check["conclusion"] not in PASSED}
    stuck |= {REVIEW_CHECK} - passed  # so a repository without the review workflow shows up, too
    if stuck:
        return "failure", ["no result from " + ", ".join(sorted(stuck))]
    required = {VERDICT_CHECK} | {
        check["context"] for rule in rules if rule["type"] == "required_status_checks"
        for check in rule["parameters"]["required_status_checks"]
    }
    workflows = {
        workflow["path"] for rule in rules if rule["type"] == "workflows" for workflow in rule["parameters"]["workflows"]
    }
    ran = {(run(check).get("file") or {}).get("path") for check in pull["checks"]}
    missing = sorted(required - passed) + sorted(workflows - ran)
    waits = [f"no success from {name}" for name in missing]
    if any(review["state"] == "CHANGES_REQUESTED" for review in pull["latestOpinionatedReviews"]["nodes"]):
        waits.append("changes requested at an earlier head")
    if pull["isDraft"]:
        waits.append("a draft")
    # GitHub shows every pull request as blocked to an account that the branch's `update` rule keeps from merging.
    kept_out = pull["mergeStateStatus"] == "BLOCKED" and any(rule["type"] == "update" for rule in rules)
    if not kept_out and pull["mergeStateStatus"] not in ("CLEAN", "HAS_HOOKS"):
        waits.append(f"GitHub says {pull['mergeStateStatus']}")
    return ("pending", waits) if waits else ("success", [])


def pull_diff(owner: str, repo: str, number: str) -> str:
    """Return the pull request's unified diff."""
    return github_read(f"{owner}/{repo}/pulls/{number}", ".diff").decode("utf-8", "replace")
