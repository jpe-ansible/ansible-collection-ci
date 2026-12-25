"""Only the LLM profile of the Vikunja task automation limits the thinking of the model."""

from pathlib import Path

import pytest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

TASKS = Path(__file__).resolve().parents[1] / "roles/openhands/tasks/ci_fix_profiles.yml"


@pytest.mark.parametrize(("profile", "body"), [("task", {"thinking_token_budget": 6000}), ("ci-fix-public", {})])
def test_only_the_task_profile_limits_the_thinking(profile, body):
    tasks = yaml.safe_load(TASKS.read_text(encoding="utf-8"))
    block = next(t for t in tasks if t["name"] == "Create the missing CI-fix profiles")["block"]
    save = next(t for t in block if t["name"] == "Save an LLM profile on each missing profile's route")
    limit = trust_as_template(save["ansible.builtin.uri"]["body"]["llm"]["litellm_extra_body"])
    templar = Templar(loader=DataLoader(), variables={"openhands_vikunja_task_profile": "task", "item": profile})
    assert templar.template(limit) == body
