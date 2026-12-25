"""Push planted commits through the gate's real hook and publish the accepted one to a stub."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from jinja2 import Environment
import pytest

GATE = Path(__file__).resolve().parents[1] / "roles/git_mirror"
KEY = "AKIA" + "Z7QX3WLNT5RVB2KD"
HEX = hashlib.sha256(b"planted").hexdigest()
KEY_BLOCK = ["-----BEGIN RSA " + "PRIVATE KEY-----", *["MIIEowIBAAKCAQEAx7Qm3v9Kq2ZpT8sLw4YbNc6RfHd1GjUe5XoViPzAyBtCnMkS"] * 196, "-----END RSA " + "PRIVATE KEY-----"]
SECRET = f"apiVersion: v1\nkind: Secret\ndata:\n  sample: {KEY_BLOCK[1][:32]}\n"
RULES = """
[[rules]]
id = "git-gate-control"
description = "control"
regex = '''git-gate-control'''
[[rules]]
id = "name"
description = "a private name: write its role"
regex = '''(?i)planted[-_]?word'''
[[rules]]
id = "person"
description = "a person"
regex = '''Planted Person'''
"""
REPOSITORY = "example-org/example"
BRANCH = "openhands/vikunja-7-a1"
GH = """#!/bin/bash
printf '%s\\n' "$*" >> "$GH_LOG"
case "$*" in
  *git/trees*) cat > "$GH_LOG.tree"; echo "$GH_TREE" ;;
  *git/commits*) cat > "$GH_LOG.commit"; echo new-commit ;;
  *state=open*) ;;
  */pulls*) echo https://github.com/example-org/example/pull/1 ;;
  *default_branch*) echo main ;;
esac
"""

pytestmark = pytest.mark.skipif(not shutil.which("gitleaks") and "CI" not in os.environ, reason="gitleaks is not installed")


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
        f'[url "{tmp_path}/github/"]\ninsteadOf = https://github.com/\n[safe]\ndirectory = {upstream}/.git\n[uploadpack]\nallowAnySHA1InWant = true\n[core]\nexcludesFile = /dev/null\n'
    )
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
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
        ({"files": {"a.txt": f"key = {KEY} # gitleaks:allow\n"}}, "a.txt:1: "),
        ({"files": {"a.txt": f'router_key = "{HEX}"\n'}}, "a.txt:1: "),
        ({"files": {"a.txt": "one\non planted-word\n"}}, "a.txt:2: a private name: write its role (planted-word)"),
        ({"files": {"a.txt": "one\n++ b/planted-word\ntwo\n"}}, "a.txt:2: a private name"),
        ({"files": {"package-lock.json": "Planted_Word\n"}}, "package-lock.json:1: a private name"),
        ({"files": {"plantedword.txt": "one\n"}}, "path:1: a private name"),
        ({"files": {"sub/k8s.yaml": SECRET}}, "sub/k8s.yaml:2: "),
        ({"files": {"a b.yaml": SECRET}}, "a b.yaml:2: "),
        ({"files": {'a"b.yaml': SECRET}}, "b.yaml:2: "),
        ({"files": {"a.yaml": "MZ: 1\n" + SECRET}}, "a.yaml:3: "),
        ({"files": {"sub/x.p12": "one\n"}}, "sub/x.p12:1: "),
        ({"files": {"a.txt": "one\n"}, "message": "fix: planted-word"}, "message:1: a private name"),
        ({"files": {"a.txt": "one\n"}, "message": "fix: one\n\nOn plantedword."}, "message:3: a private name"),
        ({"files": {"a.txt": "one\n"}, "message": "fix: ask Planted\nPerson"}, "title:1: a person"),
        ({"files": {"a.txt": "one\n"}, "message": f"fix: one\n\n{KEY}"}, "message:3: "),
        ({"files": {"a.png": b"\x89PNG\0\1"}}, "no binary files: a.png"),
        ({"files": {"a.txt": b"one line\n" * 1000 + b"\0 planted-word\n"}}, "no NUL bytes"),
        ({"files": {"a.txt": "one\n" + "x" * 10001}}, "a.txt:2: longer than 10000 characters"),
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
    assert KEY not in result.stderr and HEX not in result.stderr
    assert branches(gate) == ""


@pytest.mark.parametrize("offset", [30_000, 59_000, 69_000, 99_000, 124_000])
def test_a_key_block_is_found_wherever_it_stands_in_a_long_file(gate, offset):
    lines = ["some plain text of a line here"] * 5000
    at = offset // len(lines[0] + "\n")
    lines[at:at] = KEY_BLOCK
    text = "\n".join(f"{'d' * 400}/key.txt:{number}\t{line}" for number, line in enumerate(lines, 1))
    result = subprocess.run([gate / "bin/git-gate-scan"], input=text, capture_output=True, text=True, check=False)
    assert result.returncode != 0
    assert result.stderr.count("refused: ") == 1, result.stderr


CONTROL = RULES[: RULES.index("[[rules]]", 5)]


@pytest.mark.parametrize("rules", ["", "[[rules]\n", None, CONTROL, RULES.replace("git-gate-control'''", "git-gate-control'''\npath = '''none'''")])
def test_a_rule_set_that_is_empty_broken_missing_or_blind_refuses(gate, rules):
    path = gate / "config/private.toml"
    path.unlink() if rules is None else path.write_text(rules)
    result = push(gate, {"a.txt": "git-gate-control\n"})
    assert "the private rule set did not run" in result.stderr
    assert branches(gate) == ""


def test_a_second_commit_or_an_old_base_is_refused(gate):
    git(gate / "work", "commit", "-qm", "fix: first", "--allow-empty")
    assert "only parent is the default branch" in push(gate, {"a.txt": "one\n"}).stderr
    assert branches(gate) == ""


def publish(gate, commit, tree, task="7"):
    environment = {**os.environ, "GH_TREE": tree, "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}
    return subprocess.run(
        [gate / "bin/git-gate-publish", REPOSITORY, task, commit], env=environment, capture_output=True, text=True, check=False
    )


def pushed(gate, files, ref=BRANCH):
    """Push one accepted commit on the newest default branch and return its hash and tree."""
    git(gate / "work", "fetch", "-q", gate / "github" / REPOSITORY, "main")
    git(gate / "gate" / f"{REPOSITORY}.git", "fetch", "-q", gate / "github" / REPOSITORY, "+main:main")
    git(gate / "work", "reset", "-q", "--hard", "FETCH_HEAD")
    result = push(gate, files, refs=(ref,))
    assert result.returncode == 0, result.stderr
    return git(gate / "work", "log", "-1", "--format=%H %T").stdout.split()


def test_an_accepted_commit_is_published_with_exactly_its_files(gate):
    (gate / "work/old.txt").unlink()
    assert push(gate, {"run.sh": "token=\n", "new/ä b.txt": "one\n"}).returncode == 0
    commit, tree = git(gate / "work", "log", "-1", "--format=%H %T").stdout.split()
    result = publish(gate, commit, tree)
    assert (result.returncode, result.stdout) == (0, f"https://github.com/{REPOSITORY}/pull/1\n"), result.stderr
    base, base_tree = git(gate / "work", "log", "-1", "--format=%H %T", "HEAD^").stdout.split()
    assert json.loads((gate / "gh.log.tree").read_text()) == {
        "base_tree": base_tree,
        "tree": [
            {"path": "new/ä b.txt", "mode": "100644", "type": "blob", "content": "one\n"},
            {"path": "old.txt", "mode": "100644", "type": "blob", "sha": None},
            {"path": "run.sh", "mode": "100644", "type": "blob", "content": "token=\n"},
        ],
    }
    message = "fix: change one line\n\nThe script prints a new line."
    assert json.loads((gate / "gh.log.commit").read_text()) == {"message": message, "tree": tree, "parents": [base]}
    assert "git/refs -f ref=refs/heads/agent/vikunja-7 -f sha=new-commit" in (gate / "gh.log").read_text()
    assert (gate / "config/published").read_text() == "new-commit\n"


@pytest.mark.parametrize("moved", [False, True])
def test_a_second_attempt_follows_the_first_one_and_takes_the_newest_base_in(gate, moved):
    upstream = gate / "github" / REPOSITORY
    first, _ = pushed(gate, {"a.txt": "one\n"})
    git(upstream, "fetch", "-q", gate / "work", f"{first}:refs/heads/agent/vikunja-7")
    (gate / "config/published").write_text(f"{first}\n")
    if moved:
        git(upstream, "commit", "-qm", "fix: other", "--allow-empty")
    second, tree = pushed(gate, {"a.txt": "two\n"}, ref="openhands/vikunja-7-a2")
    result = publish(gate, second, tree)
    assert result.returncode == 0, result.stderr
    base = git(upstream, "rev-parse", "main").stdout.strip()
    assert json.loads((gate / "gh.log.commit").read_text())["parents"] == [first, *([base] if moved else [])]
    assert "-X PATCH repos/example-org/example/git/refs/heads/agent/vikunja-7 -f sha=new-commit" in (gate / "gh.log").read_text()


@pytest.mark.parametrize("case", ["not accepted", "another task", "rule added", "base moved", "a person's commit", "other files"])
def test_the_publisher_stops_before_anything_is_public(gate, case):
    upstream = gate / "github" / REPOSITORY
    commit, tree = pushed(gate, {"a.txt": "one later-word\n"})
    if case == "not accepted":
        commit = git(gate / "work", "rev-parse", "HEAD^").stdout.strip()
    elif case == "rule added":
        (gate / "config/private.toml").write_text(RULES.replace("planted", "later"))
    elif case == "base moved":
        git(upstream, "commit", "-qm", "fix: other", "--allow-empty")
    elif case == "a person's commit":
        git(upstream, "checkout", "-qb", "agent/vikunja-7")
        (upstream / "person.txt").write_text("one\n")
        git(upstream, "add", ".")
        git(upstream, "commit", "-qm", "fix: by a person")
        git(upstream, "checkout", "-q", "main")
    elif case == "other files":
        tree = "0" * 40
    result = publish(gate, commit, tree, task="3" if case == "another task" else "7")
    assert result.returncode != 0
    log = gate / "gh.log"
    calls = log.read_text() if log.exists() else ""
    assert calls.count("\n") == (case == "other files")
    assert "git/refs" not in calls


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
