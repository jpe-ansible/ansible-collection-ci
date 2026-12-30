"""Guard the read-only Git mirror's input, access and refresh contracts."""

import json
import os
from pathlib import Path
import re
import subprocess
import time

from jinja2 import Environment
import pytest
import yaml


ROLE = Path(__file__).resolve().parents[1] / "roles/git_mirror"
TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
VALID = {
    "git_mirror_owners": ["example-org"],
    "git_mirror_proxy_sources": ["192.0.2.1"],
    "git_mirror_public_repositories": ["example-owner/example.repo"],
}


def _task(name):
    return next(task for task in TASKS if task["name"] == name)


def _accepts(**changes):
    environment = Environment()
    environment.tests["match"] = lambda value, pattern: re.match(pattern, value) is not None
    conditions = _task("Validate mirror configuration")["ansible.builtin.assert"]["that"]
    return all(environment.compile_expression(item)(**{**VALID, **changes}) for item in conditions)


def test_valid_inputs_pass():
    assert _accepts()


@pytest.mark.parametrize(
    "changes",
    [
        {"git_mirror_owners": []},
        {"git_mirror_owners": ['a"; x']},
        {"git_mirror_proxy_sources": []},
        {"git_mirror_public_repositories": ["a/b; x"]},
        {"git_mirror_public_repositories": ["https://github.com/a/b"]},
    ],
)
def test_incomplete_or_unsafe_inputs_stop_the_role(changes):
    assert not _accepts(**changes)


def test_first_run_needs_no_finished_sync():
    link = _task("Create a node_exporter textfile link for Git mirror metrics")["ansible.builtin.file"]
    assert link["force"] and _task("Start the initial Git mirror sync")["ansible.builtin.systemd"]["no_block"]


def _sync(tmp_path, names, repositories=("outside/gone",)):
    """Run the rendered script. `names` maps each repository GitHub lists to its private flag, None gives no answer."""
    script = (
        Environment()
        .from_string((ROLE / "templates/git-mirror-sync.sh.j2").read_text())
        .render(git_mirror_owners=["owner"], git_mirror_public_repositories=repositories)
    )
    (tmp_path / "answer").write_text(json.dumps([{"name": k, "private": v} for k, v in (names or {}).items()]))
    tools = {
        "git": 'case "$*" in *outside/gone*) exit 1 ;; clone*) for last; do :; done; mkdir -p "$last" ;; esac',
        "curl": f'cat "{tmp_path}/answer"' if names is not None else "exit 22",
    }
    for name, body in tools.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / name).chmod(0o755)
    paths = {"METRICS_FILE": "metrics", "LAST_SUCCESS_FILE": "last", "ROOT": "root"}
    run = subprocess.run(
        ["bash", "-c", script],
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}"}
        | {f"GIT_MIRROR_{key}": str(tmp_path / value) for key, value in paths.items()},
        capture_output=True,
        text=True,
        check=False,
    )
    public = tmp_path / "root/public"
    return run, sorted(str(path.relative_to(public)) for path in public.glob("*/*"))


def _copy(tmp_path, name, hours):
    marker = tmp_path / "root/public" / f"{name}.git/confirmed-public"
    marker.parent.mkdir(parents=True)
    marker.touch()
    os.utime(marker, (time.time() - hours * 3600,) * 2)


def test_only_what_github_calls_public_is_copied_and_the_rest_leaves_at_once(tmp_path):
    _copy(tmp_path, "outside/gone", hours=1)
    run, copies = _sync(tmp_path, {"docs": False, ".turns-private": False, "secret": True})
    assert run.returncode == 0, run.stderr
    assert copies == ["outside/gone.git", "owner/.turns-private.git", "owner/docs.git"]
    assert "Not updated from GitHub: outside/gone" in run.stderr

    run, copies = _sync(tmp_path, {"docs": False, ".turns-private": True, "secret": True})
    assert run.returncode == 0, run.stderr
    assert copies == ["outside/gone.git", "owner/docs.git"]


@pytest.mark.parametrize("names", [None, {}, {f"r{number}": False for number in range(100)}])
def test_without_a_complete_answer_nothing_new_comes_and_copies_stay_one_day(tmp_path, names):
    _copy(tmp_path, "owner/recent", hours=23)
    _copy(tmp_path, "owner/.unconfirmed", hours=25)
    run, copies = _sync(tmp_path, names)
    assert run.returncode == 1
    assert copies == ["owner/recent.git"]


def test_the_mirror_holds_no_credential_and_refuses_pushes():
    """A key on this machine could read private repositories, so only the gate brings one."""
    files = [ROLE / "tasks/main.yml", *(ROLE / "templates").glob("git-mirror*")]
    assert not [file.name for file in files if re.search(r"token|secret|password|openbao", file.read_text(), re.I)]
    receivepack = _task("Disable Git receive-pack for all mirror repositories")["community.general.git_config"]
    assert (receivepack["name"], receivepack["value"]) == ("http.receivepack", "false")


def test_agent_token_mode_is_a_number():
    """OpenBao Agent does not start when the sink mode is a quoted string."""
    agent = (ROLE / "templates/openbao-agent.hcl.j2").read_text()
    assert re.findall(r"^ +mode += (.+)$", agent, re.M) == ["0600"]
