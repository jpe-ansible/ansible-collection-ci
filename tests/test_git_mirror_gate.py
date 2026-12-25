"""Push planted commits through the gate's real hook, with git and gitleaks, and publish the accepted one to a stub."""

import json
import os
from pathlib import Path
import shutil
import subprocess

from jinja2 import Environment
import pytest

GATE = Path(__file__).resolve().parents[1] / "roles/git_mirror"
KEY = "AKIA" + "Z7QX3WLNT5RVB2KD"
RULES = """
[[rules]]
id = "git-gate-control"
description = "control"
regex = '''git-gate-control'''
[[rules]]
id = "name"
description = "a private name: write its role"
regex = '''(?i)planted[-_]?word'''
"""
REPOSITORY = "example-org/example"
BRANCH = "openhands/vikunja-7-a1"
GH = """#!/bin/bash
printf '%s\\n' "$*" >> "$GH_LOG"
case "$*" in
  *graphql*) cp "$4" "$GH_LOG.request"; echo "$GH_TREE" ;;
  *state=open*) ;;
  */pulls*) echo https://github.com/example-org/example/pull/1 ;;
  *default_branch*) echo main ;;
esac
"""

pytestmark = pytest.mark.skipif(not shutil.which("gitleaks"), reason="gitleaks is not installed")


def git(where, *arguments, check=True):
    return subprocess.run(["git", "-C", where, *arguments], check=check, capture_output=True, text=True)


@pytest.fixture
def gate(tmp_path, monkeypatch):
    """GitHub, the push tree and the coder's clone as local folders; sudo and gh are stubs."""
    tools = tmp_path / "bin"
    config = tmp_path / "config"
    upstream = tmp_path / "github" / REPOSITORY
    bare = tmp_path / "gate" / f"{REPOSITORY}.git"
    values = {
        "git_mirror_gate_bin_dir": tools,
        "git_mirror_gate_config_dir": config,
        "git_mirror_gate_root": tmp_path / "gate",
        "git_mirror_gate_check_user": "check",
        "git_mirror_gate_token_file": config / "token",
    }
    for folder in (tools, tmp_path / "hooks", upstream):
        folder.mkdir(parents=True)
    shutil.copytree(GATE / "files/gate", config)
    (config / "private.toml").write_text(RULES)
    (config / "token").write_text("sample")
    for template in (GATE / "templates/gate").glob("*.j2"):
        target = (tmp_path / "hooks" if template.stem == "pre-receive" else tools) / template.stem
        target.write_text(Environment(keep_trailing_newline=True).from_string(template.read_text()).render(values))
        target.chmod(0o755)
    for name, text in {"sudo": '#!/bin/bash\nshift 3\nexec "$@"\n', "gh": GH}.items():
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    (tmp_path / "gitconfig").write_text(
        "[user]\nname = Example\nemail = name@example.com\n[init]\ndefaultBranch = main\n"
        f'[url "{tmp_path}/github/"]\ninsteadOf = https://github.com/\n[uploadpack]\nallowAnySHA1InWant = true\n'
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GH_LOG", str(tmp_path / "gh.log"))
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    git(upstream, "init", "-q")
    (upstream / "run.sh").write_text("echo old\n")
    (upstream / "old.txt").write_text("old\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "feat: start")
    git(tmp_path, "clone", "-q", "--bare", "-c", f"core.hooksPath={tmp_path}/hooks", upstream, bare)
    git(tmp_path, "clone", "-q", bare, "work")
    return tmp_path


def push(gate, files, message="fix: change one line\n\nThe script prints a new line.", refs=(BRANCH,)):
    work = gate / "work"
    for name, content in files.items():
        (work / name).parent.mkdir(parents=True, exist_ok=True)
        (work / name).write_bytes(content.encode() if isinstance(content, str) else content)
    git(work, "add", "-A")
    git(work, "commit", "-qm", message)
    return git(work, "push", "origin", *(f"HEAD:refs/heads/{ref}" for ref in refs), check=False)


def branches(gate):
    return git(gate / "gate" / f"{REPOSITORY}.git", "for-each-ref", "refs/heads/openhands").stdout


@pytest.mark.parametrize(
    ("change", "answer"),
    [
        ({"files": {"a.txt": f"key = {KEY}\n"}}, "a.txt:1: "),
        ({"files": {"a.txt": f"key = {KEY} # gitleaks:allow\n"}}, "a.txt:1: "),
        ({"files": {"a.txt": "one\non planted-word\n"}}, "a.txt:2: a private name: write its role (planted-word)"),
        ({"files": {"a.txt": "one\n++ b/planted-word\ntwo\n"}}, "a.txt:2: a private name"),
        ({"files": {"package-lock.json": "Planted_Word\n"}}, "package-lock.json:1: a private name"),
        ({"files": {"plantedword.txt": "one\n"}}, "path:1: a private name"),
        ({"files": {"a.txt": "one\n"}, "message": "fix: planted-word"}, "message:1: a private name"),
        ({"files": {"a.txt": "one\n"}, "message": "fix: one\n\nOn plantedword."}, "message:3: a private name"),
        ({"files": {"a.txt": "one\n"}, "message": f"fix: one\n\n{KEY}"}, "message:3: "),
        ({"files": {"a.png": b"\x89PNG\0\1"}}, "no binary files: a.png"),
        ({"files": {".github/workflows/a.yml": "on: push\n"}}, "belong to a person: .github/workflows/a.yml"),
        ({"files": {"sub/.gitleaksignore": "a\n"}}, "belong to a person: sub/.gitleaksignore"),
        ({"files": {"a.txt": "one\n"}, "refs": ("other",)}, "name the branch"),
        ({"files": {"a.txt": "one\n"}, "refs": (BRANCH, "openhands/vikunja-7-a2")}, "one branch at a time"),
    ],
)
def test_a_planted_commit_is_refused_with_its_place_and_a_hint(gate, change, answer):
    result = push(gate, **change)
    assert result.returncode != 0
    assert answer in result.stderr
    assert KEY not in result.stderr
    assert branches(gate) == ""


@pytest.mark.parametrize("rules", ["", "[[rules]\n", None])
def test_a_rule_set_that_is_empty_broken_or_missing_refuses(gate, rules):
    path = gate / "config/private.toml"
    path.unlink() if rules is None else path.write_text(rules)
    result = push(gate, {"a.txt": "one\n"})
    assert "the private rule set did not run" in result.stderr
    assert branches(gate) == ""


def test_a_second_commit_or_an_old_base_is_refused(gate):
    git(gate / "work", "commit", "-qm", "fix: first", "--allow-empty")
    assert "only parent is the default branch" in push(gate, {"a.txt": "one\n"}).stderr
    assert branches(gate) == ""


def publish(gate, commit, tree):
    environment = {**os.environ, "GH_TREE": tree}
    return subprocess.run(
        [gate / "bin/git-gate-publish", REPOSITORY, commit], env=environment, capture_output=True, text=True, check=False
    )


def test_an_accepted_commit_is_published_with_exactly_its_files(gate):
    (gate / "work/old.txt").unlink()
    assert push(gate, {"run.sh": "echo new\n", "new/ä b.txt": "one\n"}).returncode == 0
    commit, tree = git(gate / "work", "log", "-1", "--format=%H %T").stdout.split()
    result = publish(gate, commit, tree)
    assert (result.returncode, result.stdout) == (0, f"https://github.com/{REPOSITORY}/pull/1\n"), result.stderr
    sent = json.loads((gate / "gh.log.request").read_text())["variables"]["input"]
    assert sent["message"]["headline"] == "fix: change one line"
    assert sent["branch"]["branchName"] == "agent/vikunja-7"
    assert sorted(item["path"] for item in sent["fileChanges"]["additions"]) == ["new/ä b.txt", "run.sh"]
    assert sent["fileChanges"]["deletions"] == [{"path": "old.txt"}]


@pytest.mark.parametrize("case", ["not accepted", "rule added", "base moved", "other files"])
def test_the_publisher_stops_by_itself(gate, case):
    assert push(gate, {"a.txt": "one later-word\n"}).returncode == 0
    commit, tree = git(gate / "work", "log", "-1", "--format=%H %T").stdout.split()
    if case == "not accepted":
        commit = git(gate / "work", "rev-parse", "HEAD^").stdout.strip()
    elif case == "rule added":
        (gate / "config/private.toml").write_text(RULES.replace("planted", "later"))
    elif case == "base moved":
        git(gate / "github" / REPOSITORY, "commit", "-qm", "fix: other", "--allow-empty")
    else:
        tree = "0" * 40
    result = publish(gate, commit, tree)
    assert result.returncode != 0
    log = gate / "gh.log"
    calls = log.read_text() if log.exists() else ""
    assert ("-X DELETE" in calls) if case == "other files" else calls == ""
    assert "/pulls" not in calls


@pytest.mark.parametrize(
    ("command", "served"),
    [(f"git-upload-pack '{REPOSITORY}.git'", True), ("git-upload-pack '../secret.git'", False), ("bash", False), ("", False)],
)
def test_a_key_only_fetches_and_pushes_and_gets_the_newest_default_branch(gate, monkeypatch, command, served):
    git(gate / "github" / REPOSITORY, "commit", "-qm", "fix: other", "--allow-empty")
    (gate / "bin/git-shell").write_text('#!/usr/bin/env bash\necho "$2"\n')
    (gate / "bin/git-shell").chmod(0o755)
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", command)
    result = subprocess.run([gate / "bin/git-gate-shell"], capture_output=True, text=True, check=False)
    assert (result.returncode == 0, command in result.stdout and command != "") == (served, served), result.stderr
    newest = git(gate / "github" / REPOSITORY, "rev-parse", "HEAD").stdout
    assert (git(gate / "gate" / f"{REPOSITORY}.git", "rev-parse", "HEAD").stdout == newest) == served
