"""A finished repo job stages and pushes the agent's output."""

import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).parents[2] / "roles/agent_guest/templates/agent-task.py.j2"


def _load():
    module = ModuleType("task_script_under_test")
    exec(compile(SCRIPT.read_text(), str(SCRIPT), "exec"), module.__dict__)
    return module


def _git(cwd, *args):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result


@pytest.mark.parametrize(
    ("change", "expected_file"),
    (("new", "new.txt"), ("none", None), ("existing", "tracked.txt")),
)
def test_git_flow_stages_agent_output(tmp_path, monkeypatch, change, expected_file):
    source = tmp_path / "source"
    source.mkdir()
    _git(source, "init", "--initial-branch=develop")
    _git(source, "config", "user.name", "Test")
    _git(source, "config", "user.email", "test@example.invalid")
    (source / "tracked.txt").write_text("before\n")
    _git(source, "add", "tracked.txt")
    _git(source, "commit", "-m", "test: initial source")

    module = _load()
    module.REPO_ALLOWLIST = ["example/*"]
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    agent_code = {
        "new": "from pathlib import Path; Path('new.txt').write_text('created\\n')",
        "none": "pass",
        "existing": "from pathlib import Path; Path('tracked.txt').write_text('updated\\n')",
    }[change]
    monkeypatch.setattr(
        module, "build_command", lambda fields, prompt: [sys.executable, "-c", agent_code]
    )

    events = []
    original_run = module.run

    def stand_in_run(cmd, cwd=None, check=True):
        cmd = list(cmd)
        if cmd[:2] == ["git", "clone"]:
            cmd[-2] = str(source)
        if cmd[0] == "gitleaks":
            events.append("gitleaks")
            assert not original_run(["git", "diff", "--cached", "--quiet", "HEAD"], cwd=cwd, check=False)[0]
            return True, ""
        if cmd[:2] == ["git", "push"]:
            events.append("push")
            return True, ""
        if cmd[:3] == ["gh", "pr", "create"]:
            events.append("pr")
            return True, "https://github.com/example/repo/pull/1"
        if cmd[:2] == ["git", "add"]:
            events.append("stage")
        elif cmd[:2] == ["git", "commit"]:
            events.append("commit")
        elif cmd[:2] == ["git", "diff"]:
            events.append("cached-check" if "--cached" in cmd else "working-check")
        return original_run(cmd, cwd=cwd, check=check)

    monkeypatch.setattr(module, "run", stand_in_run)
    ok, output = module.git_flow({"repo": "example/repo"}, "prompt", str(workspace), 42)

    assert ok
    checkout = workspace / "repo"
    if expected_file is None:
        assert "no changes produced" in output
        assert _git(checkout, "rev-list", "--count", "HEAD").stdout.strip() == "1"
        assert not {"gitleaks", "commit", "push", "pr"}.intersection(events)
    else:
        committed = _git(checkout, "show", "--format=", "--name-only", "HEAD").stdout.splitlines()
        assert expected_file in committed
        assert "push" in events
        assert [event for event in events if event in {"stage", "gitleaks", "commit", "push", "pr"}] == [
            "stage", "gitleaks", "commit", "push", "pr"
        ]
        if change == "new":
            assert events.index("stage") < events.index("cached-check") < events.index("gitleaks")
