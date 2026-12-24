"""Every playbook under template_render/verify renders its templates and passes its own assertions."""

import os
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
# The other files under verify are task lists that these playbooks include.
PLAYBOOKS = [
    path
    for path in sorted(TESTS.glob("template_render/verify/*.yml"))
    if "\n  hosts:" in path.read_text(encoding="utf-8")
]
# This one proves a render whose inventory has more hosts than the run is limited to.
LIMITED = ["-i", TESTS / "template_render/inventory/agent_sandbox_limited.yml", "--limit", "sandbox_fixture,localhost"]


@pytest.mark.parametrize("playbook", PLAYBOOKS, ids=lambda path: path.stem)
def test_templates_render(playbook, tmp_path):
    result = subprocess.run(
        ["ansible-playbook", playbook, "-e", f"render_tmp={tmp_path}"]
        + (LIMITED if playbook.stem == "agent_sandbox_limited" else ["-c", "local"]),
        # Nothing resolves the domain, but the roles refuse an empty one.
        env={**os.environ, "PROXMOX_SUBDOMAIN": "example.invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
