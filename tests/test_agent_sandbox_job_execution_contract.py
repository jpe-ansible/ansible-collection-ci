"""Contract tests for agent_sandbox job execution defaults, templates and container args."""

import yaml

from agent_sandbox_job_execution_support import CHANGES, DEFAULTS, ROLE, bash, sources


def test_default_and_mount_contract(sources):
    """Verify default settings, template exports, and container argument ordering."""
    # Verify default values
    assert DEFAULTS["agent_sandbox_job_github_write"] is False
    assert DEFAULTS["agent_sandbox_opencode_context_tokens"] == 98304
    assert DEFAULTS["agent_sandbox_opencode_output_tokens"] == 8192
    assert DEFAULTS["agent_sandbox_job_backstop_seconds"] == 14400
    assert DEFAULTS["agent_sandbox_zcode_first_response_seconds"] == 300
    assert DEFAULTS["agent_sandbox_zcode_refresh_stall_seconds"] == 2700

    # Verify template exports
    profile = (ROLE / "templates/agent-dispatch-profile.sh.j2").read_text()
    assert 'agent_sandbox_job_github_write | bool | ternary("true", "false")' in profile
    assert 'agent_sandbox_job_entrypoint | quote' in profile
    assert (
        "export AGENT_OPENCODE_CONTEXT_TOKENS="
        "{{ agent_sandbox_opencode_context_tokens | int }}" in profile
    )
    assert (
        "export AGENT_OPENCODE_OUTPUT_TOKENS="
        "{{ agent_sandbox_opencode_output_tokens | int }}" in profile
    )
    assert "export AGENT_JOB_BACKSTOP_SECONDS={{ agent_sandbox_job_backstop_seconds | int }}" in profile
    assert (
        "export AGENT_ZCODE_FIRST_RESPONSE_SECONDS={{ agent_sandbox_zcode_first_response_seconds | int }}"
        in profile
    )
    assert (
        "export AGENT_ZCODE_REFRESH_STALL_SECONDS={{ agent_sandbox_zcode_refresh_stall_seconds | int }}"
        in profile
    )

    # Verify container argument ordering in dispatcher patches
    patch = next(c for c in CHANGES["dispatcher"] if c["before"] == '    --name "agent-$1-$2"')
    container_args = patch["after"].splitlines()
    github_write = container_args.index('    -e "AGENT_JOB_GITHUB_WRITE=${AGENT_JOB_GITHUB_WRITE:-false}"')
    assert container_args[github_write + 1] == '    -e "AGENT_OPENCODE_CONTEXT_TOKENS=${AGENT_OPENCODE_CONTEXT_TOKENS:-}"'
    assert container_args[github_write + 2] == '    -e "AGENT_OPENCODE_OUTPUT_TOKENS=${AGENT_OPENCODE_OUTPUT_TOKENS:-}"'
    assert container_args[github_write + 3] == '    -e "AGENT_ZCODE_FIRST_RESPONSE_SECONDS=${AGENT_ZCODE_FIRST_RESPONSE_SECONDS:-}"'
    assert container_args[github_write + 4] == '    -e "AGENT_ZCODE_REFRESH_STALL_SECONDS=${AGENT_ZCODE_REFRESH_STALL_SECONDS:-}"'
    assert container_args[github_write + 5] == '    -e "AGENT_JOB_RUN=$2"'
    assert 'DISPATCH_BACKSTOP_SECONDS=${AGENT_JOB_BACKSTOP_SECONDS:?' in sources["dispatcher"]
    assert "AGENT_MODEL_CLASS" not in sources["dispatcher"]

    # Verify task configuration
    execution = yaml.safe_load((ROLE / "tasks/main/job_execution.yml").read_text())
    assert any("--network" in t.get("ansible.builtin.command", {}).get("argv", []) for t in execution)
    install = yaml.safe_load((ROLE / "tasks/main/job_source.yml").read_text())[-1]
    assert install["ansible.builtin.copy"]["validate"] == "bash -n %s"
