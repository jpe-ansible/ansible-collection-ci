"""Only the LLM profile of the Vikunja task automation takes the coder's own model settings."""

from pathlib import Path

import pytest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1] / "roles/openhands"


@pytest.mark.parametrize(("profile", "own"), [("task", True), ("ci-fix-public", False)])
def test_only_the_task_profile_takes_the_coders_settings(profile, own):
    settings = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))["openhands_vikunja_task_llm"]
    tasks = yaml.safe_load((ROLE / "tasks/ci_fix_profiles.yml").read_text(encoding="utf-8"))
    block = next(t for t in tasks if t["name"] == "Create the missing CI-fix profiles")["block"]
    save = next(t for t in block if t["name"] == "Save an LLM profile on each missing profile's route")
    variables = {
        "item": profile,
        "openhands_vikunja_task_profile": "task",
        "openhands_vikunja_task_llm": settings,
        "openhands_router_base_url": "https://router.example.com/v1",
        "_routes": {profile: "alias"},
        "_openhands_ci_fix_router_key": {"content": "a2V5"},
    }
    llm = Templar(loader=DataLoader(), variables=variables).template(
        trust_as_template(save["ansible.builtin.uri"]["body"]["llm"])
    )
    assert llm == {
        "model": "litellm_proxy/alias",
        "base_url": "https://router.example.com/v1",
        "api_key": "key",
        "max_input_tokens": 110000,
    } | (settings if own else {})
