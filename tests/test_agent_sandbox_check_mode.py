"""A check-mode run of the sandbox role reads, but changes nothing and starts no missing unit."""

from pathlib import Path

import pytest
import yaml

from check_mode_support import _tasks_in

ROLE = Path(__file__).resolve().parents[1] / "roles/agent_sandbox"
CHANGING = {
    "ansible.builtin.file",
    "ansible.builtin.systemd",
    "ansible.posix.mount",
    "community.docker.docker_container",
    "community.general.filesystem",
}
CHANGING_COMMANDS = ("cp ", "mv ", "docker system prune", "docker network connect ", "docker run ")
UNITS = [
    # task file, stat task, registered name, unit file, start task, handler
    ("nftables", "Check for the container-egress filter systemd unit", "agent_sandbox_nft_unit_file",
     "{{ agent_sandbox_nft_service }}.service", "Enable and start the container-egress filter",
     "Reload agent sandbox nftables"),
    ("ci_resolver", "Check for the CI resolver systemd service unit", "agent_sandbox_ci_resolver_unit_file",
     "ci-resolver.service", "Enable CI resolver and its workbook timers", "Restart CI resolver"),
    ("dispatcher_install", "Check for the dispatcher credential-check timer unit",
     "agent_sandbox_dispatch_check_timer_unit_file", "agent-dispatch-check.timer",
     "Enable the hourly dispatcher credential check", None),
    ("docs", "Check for the public docs refresh timer unit", "agent_sandbox_docs_refresh_timer_unit_file",
     "agent-sandbox-docs-refresh.timer", "Enable the public docs refresh timer", None),
    ("validate_and_prune", "Check for the session-log spool-prune timer unit",
     "agent_sandbox_spool_prune_timer_unit_file", "agent-sandbox-spool-prune.timer",
     "Enable session-log spool prune timer", None),
]


def tasks_of(path):
    return list(_tasks_in(yaml.safe_load((ROLE / path).read_text(encoding="utf-8"))))


def named(path, name):
    return next(task for task in tasks_of(path) if task["name"] == name)


def conditions(task):
    when = task.get("when", [])
    return [" ".join(str(item).split()) for item in ([when] if isinstance(when, str) else when)]


def throwaway(task):
    return "block" in task and any(
        "throwaway" in inner["name"].lower()
        and inner.get("community.docker.docker_container", {}).get("state") == "started"
        for inner in _tasks_in(task["block"])
    )


def changes(task):
    command = task.get("ansible.builtin.command", {})
    command = command.get("cmd", "") if isinstance(command, dict) else command
    inside = task.get("community.docker.docker_container_exec", {}).get("command", "")
    return (
        bool(CHANGING & task.keys())
        or command.startswith(CHANGING_COMMANDS)
        or inside.startswith("ip route replace ")
    )


@pytest.mark.parametrize("name", ["probe", "probe_egress", "validate_and_prune"])
def test_state_changes_never_force_a_real_run(name):
    changing = [task for task in tasks_of(f"tasks/main/{name}.yml") if changes(task)]
    assert changing
    assert [task["name"] for task in changing if task.get("check_mode") is False] == []


def test_service_file_probe_reads_in_check_mode():
    name = "Check the ZCode Web service file contains no OpenBao address or workstation credential name"
    assert named("tasks/main/probe.yml", name)["check_mode"] is False


def test_throwaway_containers_are_skipped_and_never_forced():
    blocks = [task for path in (ROLE / "tasks").rglob("*.yml") for task in tasks_of(path) if throwaway(task)]
    assert len(blocks) == 2
    for block in blocks:
        assert conditions(block) == ["not ansible_check_mode"]
        forced = [
            task["name"]
            for section in ("block", "rescue", "always")
            for task in _tasks_in(block.get(section, []))
            if "community.docker.docker_container_exec" in task and task.get("check_mode") is False
        ]
        assert forced == []


@pytest.mark.parametrize("file, probe, register, unit, start, handler", UNITS, ids=[row[0] for row in UNITS])
def test_a_missing_unit_is_not_started_in_check_mode(file, probe, register, unit, start, handler):
    stat = named(f"tasks/main/{file}.yml", probe)
    assert stat["register"] == register
    assert stat["ansible.builtin.stat"]["path"] == f"/etc/systemd/system/{unit}"
    assert "ansible_check_mode" in " ".join(conditions(stat))
    gate = f"not ansible_check_mode or {register}.stat.exists"
    assert gate in conditions(named(f"tasks/main/{file}.yml", start))
    if handler:
        assert gate in conditions(named("handlers/main.yml", handler))
