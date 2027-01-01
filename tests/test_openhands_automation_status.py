"""The automation status report runs only on its tag and never shows a secret."""

from pathlib import Path

import pytest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1] / "roles/openhands"
REPORT = "Report the Vikunja task automation's status"


def _tasks(name):
    return yaml.safe_load((ROLE / "tasks" / name).read_text(encoding="utf-8"))


def test_the_status_include_runs_only_on_its_tag():
    (include,) = [t for t in _tasks("main.yml") if t.get("name", "").startswith("Report the Vikunja task automation")]
    assert include["tags"] == ["never", "openhands_automation_status"]
    assert include["ansible.builtin.include_tasks"]["apply"]["tags"] == ["openhands_automation_status"]


def test_the_status_tasks_write_nothing():
    for task in _tasks("automation_status.yml"):
        uri = task.get("ansible.builtin.uri")
        if uri:
            assert uri.get("method", "GET") == "GET"


@pytest.mark.parametrize("name", ["automation_status.yml", "vikunja_task.yml"])
def test_the_first_automation_api_call_waits_out_a_restart(name):
    first = next(t for t in _tasks(name)
                 if t.get("ansible.builtin.uri", {}).get("url", "").startswith("{{ _openhands_ci_fix_api }}"))
    assert first["retries"] >= 30 and first["delay"] >= 10
    assert first["until"] == f"{first['register']}.status == 200"


def test_the_report_hides_secret_fields_and_keeps_the_runs():
    (task,) = [t for t in _tasks("automation_status.yml") if t["name"] == REPORT]
    templar = Templar(loader=DataLoader())
    templar.available_variables = {
        "openhands_vikunja_task_event_source": "vikunja",
        "openhands_vikunja_task_name": "vikunja-task-to-pr",
        "_openhands_status_sources": {"json": {"webhooks": [
            {"id": "w1", "source": "vikunja", "webhook_secret": "s3cret", "api_token": "t0ken"},
            {"id": "w2", "source": "github"},
        ]}},
        "_openhands_status_automations": {"json": {"automations": [
            {"id": "a1", "name": "vikunja-task-to-pr-org-one", "enabled": True, "prompt": "long"},
            {"id": "a2", "name": "vikunja-task-to-pr-org-two", "enabled": True, "prompt": "long"},
            {"id": "a3", "name": "ci-fix-public", "enabled": True, "prompt": "long"},
        ]}},
        "_openhands_status_runs": {"results": [
            {"json": {"runs": [{"id": "r1", "status": "COMPLETED", "env": "x"}]}},
            {"json": {"runs": [{"id": "r2", "status": "FAILED"}]}},
        ]},
        "_openhands_status_events": {"json": {"items": [
            {"kind": "ObservationEvent", "content": "ghp_0123456789abcdefghijABCDEFGHIJ0123"},
        ]}},
        "_openhands_status_journal": {"stdout_lines": [
            "POST /api/automation/v1/events/o/vikunja 202", "POST /api/conversations HTTP/1.1 422", "noise"]},
        "_openhands_status_secrets": {"json": {"secrets": [{"name": "GITHUB_TOKEN", "value": "v4lue"}]}},
        "_openhands_status_key_agent_journal": {"stdout_lines": ["agent: rendered ghs_0123456789abcdefghijABCDEFGHIJ"]},
    }
    msg = {k: templar.template(trust_as_template(v)) for k, v in task["ansible.builtin.debug"]["msg"].items()}
    assert msg["event_sources"] == [{"id": "w1", "source": "vikunja"}]
    assert [a["id"] for a in msg["automation"]] == ["a1", "a2"]
    assert msg["runs"] == [{"id": "r1", "status": "COMPLETED"}, {"id": "r2", "status": "FAILED"}]
    assert msg["events_journal"] == ["POST /api/automation/v1/events/o/vikunja 202",
                                     "POST /api/conversations HTTP/1.1 422"]
    assert msg["stored_secret_names"] == ["GITHUB_TOKEN"]
    assert msg["key_agent_journal"] == ["agent: rendered <redacted>"]
    assert msg["conversation_events"] == ['{"kind": "ObservationEvent", "content": "<redacted>"}']
