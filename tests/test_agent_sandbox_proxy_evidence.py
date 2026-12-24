"""The proxy evidence covers the probes of this run, however busy the sandbox is."""

import re
import subprocess
from pathlib import Path

import jinja2
import pytest
import yaml

TASKS = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "roles/agent_sandbox/tasks/main/validate_proxy.yml").read_text()
)
START = 1_800_000_000
PROBES = [
    "192.0.2.11 TCP_TUNNEL/200 5000 CONNECT api.z.ai:443",
    "192.0.2.12 TCP_TUNNEL/200 5000 CONNECT cdn-zcode.z.ai:443",
    "192.0.2.13 TCP_DENIED/403 3900 CONNECT example.com:443",
    "192.0.2.14 TCP_TUNNEL/200 5000 CONNECT cursor.sh:443",
]
REGISTERED = {
    "agent_sandbox_probe_start": {"stdout": str(START)},
    "agent_sandbox_allow_probe": {"stderr_lines": ["192.0.2.11"]},
    "agent_sandbox_zcode_config_probe": {"stderr_lines": ["192.0.2.12"]},
    "agent_sandbox_deny_probe": {"results": [{"stderr_lines": ["curl: (56) response 403", "192.0.2.13"]}]},
    "agent_sandbox_cursor_probe": {"stderr_lines": ["192.0.2.14"]},
}


def _index(name):
    return next(index for index, task in enumerate(TASKS) if task.get("name") == name)


def _lines(requests, time):
    return [f"{time}.123    250 {request} - HIER_DIRECT/203.0.113.7 -" for request in requests]


def _missing_evidence(tmp_path, lines):
    """Run the role's own log filter over `lines` and return the assertions without a match."""
    log = tmp_path / "access.log"
    log.write_text("\n".join(lines) + "\n")
    read = TASKS[_index("Read squid access evidence for the egress probes")]
    argv = read["community.docker.docker_container_exec"]["argv"]
    command = [jinja2.Template(part, undefined=jinja2.StrictUndefined).render(REGISTERED) for part in argv]
    assert command[-1] == "/var/log/squid/access.log"
    evidence = subprocess.run([*command[:-1], str(log)], capture_output=True, text=True, check=True).stdout
    checks = TASKS[_index("Assert squid allowed the model and config endpoints and denied the unrelated domain")]
    patterns = [re.search(r"search\('(.+)'\)", check)[1] for check in checks["ansible.builtin.assert"]["that"]]
    assert len(patterns) == 4
    return [pattern for pattern in patterns if not re.search(pattern, evidence)]


def test_the_time_is_read_before_the_first_probe():
    first_probe = _index("Probe an allowlisted domain through the proxy")
    assert _index("Read the proxy's time before the first probe") < first_probe


def test_two_hundred_later_lines_of_other_jobs_do_not_hide_the_probes(tmp_path):
    busy = ["192.0.2.50 TCP_TUNNEL/200 900 CONNECT registry.example.test:443"] * 200
    assert _missing_evidence(tmp_path, _lines(PROBES, START) + _lines(busy, START + 5)) == []


def test_probe_lines_of_an_earlier_run_are_no_evidence(tmp_path):
    assert len(_missing_evidence(tmp_path, _lines(PROBES, START - 1))) == 4


@pytest.mark.parametrize("probe", PROBES)
def test_each_probe_needs_its_own_line_from_this_run(tmp_path, probe):
    others = [other for other in PROBES if other != probe]
    assert len(_missing_evidence(tmp_path, _lines([probe], START - 1) + _lines(others, START))) == 1


def test_a_request_of_another_job_to_the_same_host_is_no_evidence(tmp_path):
    other_job = [re.sub(r"^\S+", "192.0.2.50", probe) for probe in PROBES]
    assert len(_missing_evidence(tmp_path, _lines(other_job, START))) == 4
