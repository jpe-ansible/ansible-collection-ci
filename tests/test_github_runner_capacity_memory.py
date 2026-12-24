"""The runner capacity gate uses declared guest memory before the live fact."""

from pathlib import Path

import yaml

from app_agent_helpers import _render


ROLE = Path(__file__).resolve().parents[1] / "roles" / "github_runner"
DEFAULTS = {
    name: value
    for path in sorted((ROLE / "defaults" / "main").glob("*.yml"))
    for name, value in yaml.safe_load(path.read_text(encoding="utf-8")).items()
}
VALIDATION_TASKS = yaml.safe_load((ROLE / "tasks" / "validate_pool_limits.yml").read_text(encoding="utf-8"))
MEMORY_CONDITION = next(
    condition
    for task in VALIDATION_TASKS
    if task.get("name") == "Fail when the pools overcommit this host"
    for condition in task["ansible.builtin.assert"]["that"]
    if "github_runner_capacity_total_memory_mb" in condition
)


def _memory_gate_variables(tofu_data, live_memory_mb, capacity_memory_mb):
    variables = {
        "ansible_memtotal_mb": live_memory_mb,
        "github_runner_capacity_total_memory_mb": capacity_memory_mb,
        "github_runner_host_memory_reserve_mb": 2048,
        "inventory_hostname": "runner-host",
        "tofu_data": tofu_data,
    }
    variables["github_runner_host_memory_mb"] = _render(
        DEFAULTS["github_runner_host_memory_mb"], variables
    )
    return variables


def test_capacity_gate_uses_declared_memory_when_live_fact_is_smaller():
    declared_memory_mb = 8192
    live_memory_mb = 6000
    variables = _memory_gate_variables(
        {"docker_vms": {"runner-host": {"memory_mb": declared_memory_mb}}},
        live_memory_mb,
        5500,
    )

    assert int(variables["github_runner_host_memory_mb"]) == declared_memory_mb
    assert _render("{{ " + MEMORY_CONDITION + " }}", variables) is True
    assert _render(
        "{{ " + MEMORY_CONDITION + " }}",
        {**variables, "github_runner_host_memory_mb": live_memory_mb},
    ) is False


def test_capacity_gate_falls_back_to_live_memory_without_declared_value():
    live_memory_mb = 6000
    variables = _memory_gate_variables(
        {"docker_vms": {"runner-host": {}}},
        live_memory_mb,
        3953,
    )

    assert int(variables["github_runner_host_memory_mb"]) == live_memory_mb
    assert _render("{{ " + MEMORY_CONDITION + " }}", variables) is False
