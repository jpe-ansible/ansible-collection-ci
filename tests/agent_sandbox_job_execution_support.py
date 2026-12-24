"""Shared sources fixture and bash helper for the agent-sandbox job tests.

Not a test module itself. Kept separate so each test file stays under the per-file token budget.
"""

import hashlib
import os
import subprocess
import urllib.request
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/agent_sandbox"
DEFAULTS = yaml.safe_load((ROLE / "defaults/main/00-runtime.yml").read_text())
CHANGES = yaml.safe_load((ROLE / "vars/job_execution.yml").read_text())[
    "agent_sandbox_job_source_changes"
]


@pytest.fixture(scope="module")
def sources():
    result = {}
    for kind, filename in (("dispatcher", "agent-dispatch.sh"), ("entrypoint", "entrypoint.sh")):
        url = (
            "https://raw.githubusercontent.com/dryvist/nix-agent-sandbox/"
            f"{DEFAULTS['agent_sandbox_dispatch_source_commit']}/scripts/{filename}"
        )
        with urllib.request.urlopen(url, timeout=30) as response:
            raw = response.read()
        if kind == "dispatcher":
            pin = next(p for p in DEFAULTS["agent_sandbox_dispatch_sources"] if p["name"] == filename)
            assert hashlib.sha256(raw).hexdigest() == pin["sha256"]
        source = raw.decode()
        result[kind + "_original"] = source
        for change in CHANGES[kind]:
            assert source.count(change["before"]) == change.get("count", 1)
            source = source.replace(change["before"], change["after"])
        if kind == "entrypoint":
            source = source.replace(
                "{{ agent_sandbox_zcode_first_response_seconds | default(300) }}",
                str(DEFAULTS["agent_sandbox_zcode_first_response_seconds"]),
            )
        checked = subprocess.run(
            ["bash", "-n"], check=False, input=source, text=True, capture_output=True,
        )
        assert checked.returncode == 0, checked.stderr
        result[kind] = source
    return result


def bash(script, tmp_path, *, timeout=None, **values):
    # The dispatcher profile exports these role settings on the host; the tests stand in for it.
    env = {
        **os.environ,
        "AGENT_JOB_BACKSTOP_SECONDS": str(DEFAULTS["agent_sandbox_job_backstop_seconds"]),
        "AGENT_ZCODE_REFRESH_STALL_SECONDS": str(DEFAULTS["agent_sandbox_zcode_refresh_stall_seconds"]),
        **values,
    }
    env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
    return subprocess.run(
        ["bash", "-euo", "pipefail", "-c", script],
        check=False, cwd=tmp_path, env=env, text=True, capture_output=True, timeout=timeout,
    )
