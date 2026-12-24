"""The runner capacity gate uses the memory a deployment sets, else the live fact."""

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


def _fits(host_memory_mb, capacity_memory_mb):
    return _render(
        "{{ " + MEMORY_CONDITION + " }}",
        {
            "github_runner_capacity_total_memory_mb": capacity_memory_mb,
            "github_runner_host_memory_mb": host_memory_mb,
            "github_runner_host_memory_reserve_mb": 2048,
        },
    )


def test_capacity_gate_counts_the_memory_a_deployment_sets():
    assert _fits(8192, 5500) is True
    assert _fits(6000, 5500) is False


def test_host_memory_defaults_to_the_live_fact():
    host_memory_mb = _render(DEFAULTS["github_runner_host_memory_mb"], {"ansible_memtotal_mb": 6000})

    assert int(host_memory_mb) == 6000
    assert _fits(host_memory_mb, 3953) is False
