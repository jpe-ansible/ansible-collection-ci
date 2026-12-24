"""The ARC k3s host is wired as a standalone server using upstream role facts."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
K3S_TASKS = yaml.safe_load(
    (ROOT / "roles" / "github_runner_arc" / "tasks" / "k3s.yml").read_text(
        encoding="utf-8"
    )
)


def test_k3s_role_uses_upstream_single_node_control_node_selection():
    matches = [
        task
        for task in K3S_TASKS
        if task.get("name") == "Install k3s (single-node server)"
    ]

    assert len(matches) == 1
    include_role = matches[0]["ansible.builtin.include_role"]
    role_vars = matches[0]["vars"]

    assert include_role["name"] == "xanmanning.k3s"
    assert role_vars["k3s_build_cluster"] is False
    assert "k3s_control_node" not in role_vars

    gather_facts = next(
        task
        for task in K3S_TASKS
        if task.get("name") == "Gather the minimal facts the k3s role reads"
    )
    assert "ansible_facts.fqdn is not defined" in gather_facts["when"]
