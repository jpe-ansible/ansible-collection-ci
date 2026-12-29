"""Failed unit starts release the task for another poll."""

import subprocess
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

SCRIPT = Path(__file__).parents[2] / "roles/agent_guest/templates/agent-task.py.j2"


def _poll(start_error=None):
    module = ModuleType("task_script_under_test")
    exec(compile(SCRIPT.read_text(), str(SCRIPT), "exec"), module.__dict__)
    module.VIKUNJA_URL = "https://vikunja.example.invalid"
    module.VIKUNJA_TOKEN = "test-token"
    calls = []

    def fake_api(method, path, body=None, version="v1"):
        calls.append((method, path, body))
        if path == "/projects":
            return [{"id": 12, "title": "AI Jobs"}]
        if path == "/user":
            return {"id": 23}
        if path == "/projects/12/tasks":
            return [{"id": 99, "done": False, "assignees": [], "labels": []}]
        return None

    with patch.object(module, "api", side_effect=fake_api):
        with patch.object(module.subprocess, "run", side_effect=start_error):
            assert module.poll() == 0
    return calls


def test_poll_releases_only_a_claim_whose_unit_did_not_start():
    failed_start = subprocess.CalledProcessError(1, ["systemctl", "start"])
    failed_calls = _poll(start_error=failed_start)
    assert ("PUT", "/tasks/99/assignees", {"user_id": 23}) in failed_calls
    assert ("DELETE", "/tasks/99/assignees/23", None) in failed_calls

    started_calls = _poll()
    assert ("PUT", "/tasks/99/assignees", {"user_id": 23}) in started_calls
    assert not any(method == "DELETE" for method, _, _ in started_calls)
