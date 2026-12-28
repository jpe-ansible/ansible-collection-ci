"""A gate of local folders for the tests of the git_mirror role: planted commits, real git and gitleaks, stubs for the rest."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from jinja2 import Environment
import pytest

GATE = Path(__file__).resolve().parents[1] / "roles/git_mirror"
KEY = "AKIA" + "Z7QX3WLNT5RVB2KD"
HEX = hashlib.sha256(b"planted").hexdigest()
KEY_BLOCK = [
    "-----BEGIN RSA " + "PRIVATE KEY-----",
    *["MIIEowIBAAKCAQEAx7Qm3v9Kq2ZpT8sLw4YbNc6RfHd1GjUe5XoViPzAyBtCnMkS"] * 196,
    "-----END RSA " + "PRIVATE KEY-----",
]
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
[ "$GH_TOKEN" = one-repository ] || exit 9
case "$*" in
  *git/trees*) cat > "$GH_LOG.tree"; echo "$GH_TREE" ;;
  *git/commits*) cat > "$GH_LOG.commit"; echo new-commit ;;
  *state=open*) ;;
  */pulls*) echo https://github.com/example-org/example/pull/1 ;;
  *default_branch*) echo main ;;
esac
"""
BAO = """#!/bin/bash
[ "$BAO_ADDR $BAO_TOKEN $*" = "https://bao.example.test sample write -field=token github/token/coder-example-org-example" ] && echo one-repository
"""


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
        "git_mirror_gate_bao_token_file": config / "token",
        "git_mirror_gate_token_path": "github/token/coder",
        "git_mirror_bao_addr": "https://bao.example.test",
        "git_mirror_bao_bin": tools / "bao",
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
    for name, text in {"sudo": '#!/bin/bash\nshift 3\nexec "$@"\n', "gh": GH, "bao": BAO}.items():
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    (tmp_path / "gitconfig").write_text(
        "[user]\nname = Example\nemail = name@example.com\n[init]\ndefaultBranch = main\n"
        f'[url "{tmp_path}/github/"]\n'
        "insteadOf = https://github.com/\n"
        f"[safe]\ndirectory = {upstream}/.git\n"
        "[uploadpack]\nallowAnySHA1InWant = true\n[core]\nexcludesFile = /dev/null\n"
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
