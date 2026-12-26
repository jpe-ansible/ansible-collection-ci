"""Push planted commits through the gate's real hook and publish the accepted one to a stub."""

import json
import os
import shutil
import subprocess

from jinja2 import Environment
import pytest
import yaml

from git_mirror_gate_support import BRANCH, GATE, HEX, KEY, KEY_BLOCK, REPOSITORY, RULES, SECRET, branches, gate, git, publish, push, pushed  # noqa: F401

pytestmark = pytest.mark.skipif(not shutil.which("gitleaks") and "CI" not in os.environ, reason="gitleaks is not installed")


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


def test_the_gate_and_root_may_sign_in_beside_another_list(tmp_path):
    """The guest's own SSH setup allows only root. sshd adds the gate's line to it."""
    tasks = yaml.safe_load((GATE / "tasks/gate.yml").read_text())
    line = next(t["ansible.builtin.copy"]["content"] for t in tasks if "sshd_config.d" in str(t))
    line = Environment().from_string(line).render(git_mirror_gate_user="git-gate")
    key = tmp_path / "key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
    config = tmp_path / "sshd_config"
    for others in ("AllowUsers root\n", ""):
        config.write_text(f"HostKey {key}\n{line}\n{others}")
        sshd = shutil.which("sshd") or "/usr/sbin/sshd"
        shown = subprocess.run([sshd, "-T", "-f", config], check=True, capture_output=True, text=True).stdout.lower()
        assert {"allowusers root", "allowusers git-gate"} <= set(shown.splitlines())
