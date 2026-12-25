"""Each agent profile the role made on a retired LLM profile is deleted before it; other profiles are kept."""

from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1] / "roles/openhands"
TASK = "Delete each retired agent profile, then its LLM profile"


def _task():
    tasks = yaml.safe_load((ROLE / "tasks/ci_fix_profiles.yml").read_text(encoding="utf-8"))
    return next(t for t in tasks if t.get("name") == TASK)


def _loop(absent, vikunja_profile):
    task = _task()
    templar = Templar(loader=DataLoader())
    templar.available_variables = {
        "openhands_profiles_absent": absent,
        "_openhands_ci_fix": {"profile_public": "ci-fix-public", "profile_private": "ci-fix-private"},
        "openhands_vikunja_task_profile": vikunja_profile,
        "_openhands_ci_fix_profile_list": {"json": {"profiles": [
            {"name": name, "llm_profile_ref": ref}
            for ref in ("forced-failure-probe", "vikunja-task") for name in (ref, f"{ref}-repo-a", "my-own")
        ]}},
    }
    templar.available_variables["_retired"] = templar.template(trust_as_template(task["vars"]["_retired"]))
    return templar.template(trust_as_template(task["loop"]))


def test_the_default_retires_the_forced_failure_probe():
    defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
    assert defaults["openhands_profiles_absent"] == ["failure-probe", "forced-failure-probe"]


def test_the_agent_profiles_go_before_their_llm_profile():
    assert _loop(["forced-failure-probe"], "vikunja-task") == [
        ["agent-profiles", "forced-failure-probe"],
        ["agent-profiles", "forced-failure-probe-repo-a"],
        ["profiles", "forced-failure-probe"],
    ]


def test_a_profile_the_run_uses_is_kept():
    assert _loop(["forced-failure-probe", "ci-fix-public"], "forced-failure-probe") == []


def test_the_delete_writes_nothing_in_check_mode_and_hides_the_key():
    task = _task()
    assert task["when"] == "not ansible_check_mode"
    assert task["no_log"] is True
    assert task["ansible.builtin.uri"]["status_code"] == [200, 204, 404]
