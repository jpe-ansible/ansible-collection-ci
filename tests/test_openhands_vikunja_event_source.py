"""The Vikunja event source lookup reads the automation API's webhook list shape."""

from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

TASKS = Path(__file__).resolve().parents[1] / "roles/openhands/tasks/vikunja_task.yml"
NAME = "Create or update the Vikunja event source"


def _existing(response_json):
    task = next(t for t in yaml.safe_load(TASKS.read_text(encoding="utf-8")) if t.get("name") == NAME)
    templar = Templar(loader=DataLoader())
    templar.available_variables = {
        "_openhands_vikunja_task_sources": {"json": response_json},
        "openhands_vikunja_task_event_source": "vikunja",
    }
    return templar.template(trust_as_template(task["vars"]["_existing"]))


def test_matches_the_vikunja_source_in_the_webhooks_list():
    listed = {"webhooks": [{"id": "a", "source": "github"}, {"id": "b", "source": "vikunja"}], "total": 2}
    assert [w["id"] for w in _existing(listed)] == ["b"]


def test_an_empty_or_missing_list_means_create():
    assert _existing({"webhooks": [], "total": 0}) == []
    assert _existing(None) == []


def _body(existing):
    task = next(t for t in yaml.safe_load(TASKS.read_text(encoding="utf-8")) if t.get("name") == NAME)
    templar = Templar(loader=DataLoader())
    templar.available_variables = {
        "_existing": existing,
        "openhands_vikunja_task_event_source": "vikunja",
        "_openhands_vikunja_task_files": {"results": [{}, {"content": "c2lnbmluZy1zZWNyZXQ="}]},
    }
    return templar.template(trust_as_template(task["ansible.builtin.uri"]["body"]))


def test_create_sets_the_source_and_secret():
    body = _body([])
    assert body["source"] == "vikunja"
    assert body["webhook_secret"] == "signing-secret"


def test_update_sends_neither_source_nor_secret():
    body = _body([{"id": "b", "source": "vikunja"}])
    assert "webhook_secret" not in body
    assert "source" not in body
    assert body["signature_scheme"] == "hmac_sha256_hex"
