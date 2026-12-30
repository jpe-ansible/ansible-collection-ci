"""ZCode refresh-stall guard behavior for the agent-sandbox entrypoint.

Split from test_agent_sandbox_job_execution.py to keep each file under the
per-file token budget. The shared sources fixture and bash helper live in
agent_sandbox_job_execution_support.
"""

import os

import pytest

from agent_sandbox_job_execution_support import DEFAULTS, bash

# Stops a test that hangs; every assertion is about the exit code and the messages.
HANG_GUARD_SECONDS = 60


def _zcode_guard_source(sources):
    source = sources["entrypoint"]
    start = source.index("    zcode_tools=()")
    end = source.index("\n    ;;", start)
    return source[start:end]


def _zcode_shim(tmp_path, body):
    binary = tmp_path / "bin/zcode"
    binary.parent.mkdir()
    binary.write_text("#!/bin/sh\n" + body)
    binary.chmod(0o755)
    return binary.parent


def test_zcode_healthy_not_due_refresh_sequence_succeeds(sources, tmp_path):
    assert DEFAULTS["agent_sandbox_zcode_refresh_stall_seconds"] == 2700
    assert "AGENT_ZCODE_REFRESH_STALL_SECONDS" in sources["entrypoint"]
    path = _zcode_shim(
        tmp_path,
        """printf '%s\\n' \\
'ZCode Built-in missing' \\
'ZCode Built-in skipped (not-due)' \\
'ZCode Built-in skipped (not-due)' \\
'ZCode Built-in skipped (not-due)' \\
'ZCode Built-in skipped (not-due)' \\
'ZCode Built-in skipped (not-due)' \\
'exact final answer'\nexit 0\n""",
    )
    script = (
        "status=0\n"
        + _zcode_guard_source(sources)
        + '\nexit "$status"\n'
    )
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="2",
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.count("ZCode Built-in skipped (not-due)") == 5
    assert "exact final answer" in result.stdout
    assert "agent-entrypoint: zcode printed only refresh skips" not in result.stderr


@pytest.mark.parametrize("output", [
    """while :; do
  printf '%s\\n' 'ZCode Built-in missing' 'ZCode Built-in skipped (not-due)'
  sleep 0.05
done
""",
    """printf '%s' 'ZCode Built-in missing'
while :; do sleep 0.05; done
""",
])
def test_zcode_refresh_noise_does_not_satisfy_first_response(sources, tmp_path, output):
    path = _zcode_shim(tmp_path, output)
    script = (
        "status=0\n"
        + _zcode_guard_source(sources)
        + '\nexit "$status"\n'
    )
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="30", AGENT_ZCODE_FIRST_RESPONSE_SECONDS="2",
    )

    assert result.returncode == 76
    assert "agent-entrypoint: last zcode API status: none seen" in result.stderr
    assert "agent-entrypoint: zcode gave no first model response within 2s; failing the job." in result.stderr


def test_zcode_real_output_resets_refresh_stall_timer(sources, tmp_path):
    path = _zcode_shim(
        tmp_path,
        """printf '%s\\n' 'ZCode Built-in skipped (not-due)'
sleep 1.8
printf '%s\\n' 'ordinary zcode output'
sleep 1.4
printf '%s\\n' 'final answer after progress'
exit 0
""",
    )
    script = (
        "status=0\n"
        + _zcode_guard_source(sources)
        + '\nexit "$status"\n'
    )
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="2", AGENT_ZCODE_FIRST_RESPONSE_SECONDS="2",
    )

    assert result.returncode == 0, result.stderr
    assert "ordinary zcode output" in result.stdout
    assert "final answer after progress" in result.stdout
    assert "agent-entrypoint: zcode printed only refresh skips" not in result.stderr


def test_zcode_refresh_noise_does_not_reset_stall_after_first_response(sources, tmp_path):
    path = _zcode_shim(
        tmp_path,
        "printf '%s\\n' 'first model response'\n"
        "while :; do printf '%s\\n' 'ZCode Built-in skipped (not-due)'; sleep 0.05; done\n",
    )
    script = "status=0\n" + _zcode_guard_source(sources) + '\nexit "$status"\n'
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="2", AGENT_ZCODE_FIRST_RESPONSE_SECONDS="2",
    )

    assert result.returncode == 75
    assert "agent-entrypoint: zcode made no workspace or output progress for the stall window; failing the job." in result.stderr


def test_zcode_guard_removes_workspace_checkpoint_on_early_exit(sources, tmp_path):
    temp_dir = tmp_path / "tmp"
    temp_dir.mkdir()
    script = (
        "touch() { return 1; }\nstatus=0\n"
        + _zcode_guard_source(sources)
        + '\nexit "$status"\n'
    )
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, TMPDIR=str(temp_dir),
        PATH=os.environ["PATH"], AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="2",
    )

    assert result.returncode != 0
    assert list(temp_dir.iterdir()) == []


@pytest.mark.parametrize("research", ["1", ""])
def test_zcode_starts_without_file_and_command_tools_only_for_research(sources, tmp_path, research):
    path = _zcode_shim(tmp_path, """printf '%s\\n' "$@"\n""")
    result = bash(
        "status=0\n" + _zcode_guard_source(sources) + '\nexit "$status"\n', tmp_path, timeout=HANG_GUARD_SECONDS,
        PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture", AGENT_RESEARCH=research,
    )

    assert result.returncode == 0, result.stderr
    _, _, blocked = result.stdout.partition("--disallowed-tools\n")
    assert ({"Bash", "Read", "Write"} <= set(blocked.split())) is (research == "1")


def test_zcode_workspace_change_resets_refresh_stall_timer(sources, tmp_path):
    path = _zcode_shim(
        tmp_path,
        """printf '%s\\n' 'ZCode Built-in skipped (not-due)'
sleep 0.7
printf '%s\\n' 'correct workspace edit' > workspace-result.txt
sleep 1.6
printf '%s\\n' 'final answer after workspace progress'
exit 0
""",
    )
    script = (
        "status=0\n"
        + _zcode_guard_source(sources)
        + '\nexit "$status"\n'
    )
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="2", AGENT_ZCODE_FIRST_RESPONSE_SECONDS="2",
    )

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "workspace-result.txt").read_text().strip() == "correct workspace edit"
    assert "final answer after workspace progress" in result.stdout
    assert "no workspace or output progress" not in result.stderr


def test_zcode_no_first_response_fails_before_stall_window(sources, tmp_path):
    path = _zcode_shim(tmp_path, "while :; do sleep 0.05; done\n")
    script = "status=0\n" + _zcode_guard_source(sources) + '\nexit "$status"\n'
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="10", AGENT_ZCODE_FIRST_RESPONSE_SECONDS="2",
    )

    assert result.returncode == 76
    assert "agent-entrypoint: last zcode API status: none seen" in result.stderr
    assert "agent-entrypoint: zcode gave no first model response within 2s; failing the job." in result.stderr


def test_zcode_api_error_does_not_count_as_first_response(sources, tmp_path):
    path = _zcode_shim(
        tmp_path,
        "printf '%s\\n' 'error: code 1302 rate limit reached'\nwhile :; do sleep 0.05; done\n",
    )
    script = "status=0\n" + _zcode_guard_source(sources) + '\nexit "$status"\n'
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="10", AGENT_ZCODE_FIRST_RESPONSE_SECONDS="2",
    )

    assert result.returncode == 76
    assert "agent-entrypoint: last zcode API status: error: code 1302 rate limit reached" in result.stderr
    assert "agent-entrypoint: zcode> error: code 1302 rate limit reached" in result.stderr
    assert "agent-entrypoint: zcode gave no first model response within 2s; failing the job." in result.stderr


def test_zcode_api_error_resets_stall_timer_after_progress(sources, tmp_path):
    path = _zcode_shim(
        tmp_path,
        "printf '%s\\n' 'ordinary zcode output'\nsleep 1.4\n"
        "printf '%s\\n' 'error: code 1302 rate limit reached'\nsleep 1.4\n"
        "printf '%s\\n' 'final answer after progress'\nexit 0\n",
    )
    script = "status=0\n" + _zcode_guard_source(sources) + '\nexit "$status"\n'
    result = bash(
        script, tmp_path, timeout=HANG_GUARD_SECONDS, PATH=f"{path}:{os.environ['PATH']}", AGENT_PROMPT="fixture",
        AGENT_ZCODE_REFRESH_STALL_SECONDS="2", AGENT_ZCODE_FIRST_RESPONSE_SECONDS="2",
    )

    assert result.returncode == 0, result.stderr
    assert "ordinary zcode output" in result.stdout
    assert "error: code 1302 rate limit reached" in result.stdout
    assert "final answer after progress" in result.stdout
