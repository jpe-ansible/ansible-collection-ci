"""Run coding jobs over SSH and publish their patches as pull requests."""

import asyncio
import base64
import json
import os
import re
import shlex
import urllib.error
from urllib.parse import quote, urlencode

import asyncssh
from dulwich.patch import apply_patch_hunks, parse_unified_diff
from router_io import bao_read, http_json

JOB_ID = re.compile(r"j-[0-9a-f]{16}")
MODES = {0o100644, 0o100755}
COMMIT = """
mutation ($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) { commit { oid } }
}
"""


def ask(command: str) -> dict:
    """Sign an ephemeral key, pin the sandbox host key, and run one bounded command."""
    host = os.environ["WORK_LOOP_SANDBOX_HOST"]
    host_key = os.environ["WORK_LOOP_SANDBOX_HOST_KEY"]
    key = asyncssh.generate_private_key("ssh-ed25519")
    signed = bao_read(
        "ssh-client-ca/sign/automation-work-loop",
        {"public_key": key.export_public_key().decode("ascii"), "valid_principals": "agent-loop"},
    )

    async def run() -> str:
        async with asyncssh.connect(
            host,
            username="agent-loop",
            client_keys=[(key, signed["signed_key"].encode())],
            known_hosts=f"{host} {host_key}".encode(),
            agent_path=None,
            config=None,
        ) as connection:
            return (await connection.run(command, check=True, timeout=60)).stdout

    return json.loads(asyncio.run(run()))


def _safe_prompt(prompt: str) -> str:
    prompt = "".join(char for char in prompt if char in "\t\n" or not (ord(char) < 32 or 127 <= ord(char) < 160))
    prompt = prompt.lstrip("-")
    return prompt.encode("utf-8")[:16000].decode("utf-8", "ignore")


def start(repo: str, brief: str) -> str:
    """Start one trusted local coding job with a bounded, shell-safe prompt."""
    command = shlex.join(["start", "--profile", "trusted-local", "qwen-code-local", repo, _safe_prompt(brief)])
    answer = ask(command)
    job = answer.get("id", "")
    if not JOB_ID.fullmatch(job):
        raise ValueError("sandbox returned an invalid job id")
    return job


def status(job: str) -> dict:
    """Read one sandbox job state without allowing an id to change the command."""
    if not JOB_ID.fullmatch(job):
        raise ValueError("invalid sandbox job id")
    return ask(f"status {job}")


def _path(value: bytes | None, prefix: bytes = b"") -> str | None:
    if value is None or value == b"/dev/null":
        return None
    if prefix and value.startswith(prefix):
        value = value[len(prefix) :]
    return value.decode("utf-8")


def _lines(content: bytes) -> list[bytes]:
    if not content:
        return []
    parts = content.split(b"\n")
    return [part + b"\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def patched(diff: str, read) -> dict[str, bytes | None]:
    """Apply supported text hunks to default-branch contents in memory."""
    try:
        files = parse_unified_diff(diff.encode("utf-8"))
    except (UnicodeError, ValueError):
        raise ValueError("unreadable patch") from None
    headers = sum(line.startswith("diff --git ") for line in diff.split("\n"))
    if not files or len(files) != headers:
        raise ValueError("unreadable patch")

    result: dict[str, bytes | None] = {}
    for file in files:
        if file.binary or file.copy_from is not None or file.copy_to is not None:
            raise ValueError("binary files and copies are not supported")
        if any(mode not in MODES for mode in (file.old_mode, file.new_mode) if mode is not None):
            raise ValueError("unsupported file mode")
        if file.old_mode is not None and file.new_mode is not None and file.old_mode != file.new_mode:
            raise ValueError("file mode changes are not supported")
        if file.rename_from is not None or file.rename_to is not None:
            old = _path(file.rename_from)
            new = _path(file.rename_to)
            if old is None or new is None:
                raise ValueError("incomplete rename")
        else:
            old = _path(file.old_path, b"a/")
            new = _path(file.new_path, b"b/")
        if old is None and (new is None or file.new_mode != 0o100644):
            raise ValueError("new files must use mode 100644")
        if old is None and new is None:
            raise ValueError("missing file path")

        original = read(old) if old is not None else None
        if old is not None and original is None:
            raise ValueError("original file is missing")
        lines = apply_patch_hunks(file, _lines(original or b""))
        if lines is None:
            raise ValueError("patch hunks do not fit")
        if old is not None and old != new:
            result[old] = None
        if new is not None:
            result[new] = b"".join(lines)
        elif old is not None:
            result[old] = None
    return result


def github_json(path: str, token: str, body: dict | None = None, method: str | None = None) -> dict | list:
    """Send one authenticated GitHub JSON request."""
    return http_json("https://api.github.com/" + path, token, body, method)


def _content(repo_path: str, token: str, path: str, ref: str) -> bytes | None:
    url = f"repos/{repo_path}/contents/{quote(path, safe='/')}?{urlencode({'ref': ref})}"
    try:
        value = github_json(url, token)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    if value.get("encoding") != "base64":
        raise ValueError("GitHub did not return a file blob")
    return base64.b64decode(value["content"])


def _one_line(value: str) -> str:
    return " ".join(value.split())


def publish(repo: str, task_id: int, title: str, summary: str, diff: str) -> tuple[str, str]:
    """Commit a patch on its task branch, restore unrelated branch edits, and reuse one pull request."""
    owner, name = repo.split("/", 1)
    repo_path = f"{quote(owner, safe='')}/{quote(name, safe='')}"
    token = bao_read(f"github-merge/token/work-loop-merge-{owner.lower()}-{name}")["token"]
    repository = github_json(f"repos/{repo_path}", token)
    default = repository["default_branch"]
    default_head = github_json(f"repos/{repo_path}/branches/{quote(default, safe='')}", token)["commit"]["sha"]
    branch = f"fix/task-{task_id}"
    try:
        branch_head = github_json(f"repos/{repo_path}/branches/{quote(branch, safe='')}", token)["commit"]["sha"]
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        try:
            github_json(
                f"repos/{repo_path}/git/refs",
                token,
                {"ref": f"refs/heads/{branch}", "sha": default_head},
            )
        except urllib.error.HTTPError as create_error:
            if create_error.code != 422:
                raise
        branch_head = github_json(f"repos/{repo_path}/branches/{quote(branch, safe='')}", token)["commit"]["sha"]

    tree = github_json(f"repos/{repo_path}/git/trees/{default_head}?recursive=1", token)
    if tree["truncated"]:
        raise ValueError("the repository has too many files to read their modes")
    modes = {entry["path"]: int(entry["mode"], 8) for entry in tree["tree"]}
    base_files: dict[str, bytes | None] = {}
    branch_files: dict[str, bytes | None] = {}

    def read_default(path: str) -> bytes | None:
        if path in modes and modes[path] not in MODES:  # the contents API follows a symlink to its target
            raise ValueError("only regular files are supported")
        if path not in base_files:
            base_files[path] = _content(repo_path, token, path, default_head)
        return base_files[path]

    def read_branch(path: str) -> bytes | None:
        if path not in branch_files:
            branch_files[path] = _content(repo_path, token, path, branch)
        return branch_files[path]

    changes = patched(diff, read_default)
    comparison = quote(f"{default}...{branch}", safe="")
    compared = github_json(f"repos/{repo_path}/compare/{comparison}", token).get("files") or []
    for file in compared:
        for path in (file["filename"], file.get("previous_filename")):
            if path and path not in changes:
                changes[path] = read_default(path)

    additions, deletions = [], []
    for path, content in sorted(changes.items()):
        current = read_branch(path)
        if content is None:
            if current is not None:
                deletions.append({"path": path})
        elif current != content:
            additions.append({"path": path, "contents": base64.b64encode(content).decode("ascii")})

    if additions or deletions:
        reply = github_json(
            "graphql",
            token,
            {
                "query": COMMIT,
                "variables": {
                    "input": {
                        "branch": {"repositoryNameWithOwner": repo, "branchName": branch},
                        "expectedHeadOid": branch_head,
                        "message": {"headline": title, "body": "Assisted-by: qwen-code-local"},
                        "fileChanges": {"additions": additions, "deletions": deletions},
                    }
                },
            },
        )
        if reply.get("errors"):
            raise RuntimeError("GitHub rejected the sandbox patch commit")
        head = reply["data"]["createCommitOnBranch"]["commit"]["oid"]
    else:
        head = branch_head

    query = urlencode({"state": "open", "head": f"{owner}:{branch}", "base": default})
    pulls = github_json(f"repos/{repo_path}/pulls?{query}", token)
    if pulls:
        pull = pulls[0]
    else:
        paths = sorted(changes)
        body = (
            f"## Objective\n\n{_one_line(summary)}\n\n## Changes\n\n"
            + "\n".join(f"- `{path}`" for path in paths)
            + "\n\n## Verification\n\nRepository checks run on this pull request.\n\nAuthor: qwen-code-local"
        )
        try:
            pull = github_json(
                f"repos/{repo_path}/pulls",
                token,
                {"title": _one_line(title), "head": branch, "base": default, "body": body},
            )
        except urllib.error.HTTPError as error:
            if error.code != 422:
                raise
            pulls = github_json(f"repos/{repo_path}/pulls?{query}", token)
            if not pulls:
                raise
            pull = pulls[0]
    return pull["html_url"], head
