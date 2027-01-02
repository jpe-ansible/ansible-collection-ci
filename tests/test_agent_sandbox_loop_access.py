import re
from pathlib import Path
import subprocess

import jinja2
import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "agent_sandbox"
SCRIPT_TEMPLATE = ROLE / "templates" / "agent-loop-ssh.sh.j2"
JOB_ID = "j-0123456789abcdef"


@pytest.mark.parametrize(
    ("command", "accepted"),
    [
        ("start --profile trusted-local qwen-code-local owner/repo do the work", True),
        (f"status {JOB_ID}", True),
        ("", False),
        ("start zcode owner/repo work", False),
        ("start qwen-code-local owner/repo work", False),
        ("start --profile trusted-local qwen-code owner/repo work", False),
        ("start --profile trusted-local qwen-code-local --research owner/repo work", False),
        ("start --profile trusted-local --model x qwen-code-local owner/repo work", False),
        ("start --profile trusted-local qwen-code-local owner/repo --research work", False),
        ("start --profile trusted-local qwen-code-local owner/repo", False),
        ("start --profile trusted-local qwen-code-local owner work", False),
        ("tty qwen-code-local", False),
        ("fix qwen-code-local owner/repo branch sha work", False),
        (f"continue {JOB_ID} more", False),
        (f"cancel {JOB_ID}", False),
        ("refresh", False),
        ("bash", False),
        (f"status {JOB_ID}; id", False),
        (f"status {JOB_ID} extra", False),
        ("status j-0123456789abcde", False),
        ("status j-0123456789abcdeF", False),
        (f"status {JOB_ID}\ncancel {JOB_ID}", False),
        ("start --profile trusted-local qwen-code-local owner/repo first line\n\n- second line", True),
        ("start --profile trusted-local qwen-code-local owner/repo\n--research work", False),
        ("start --profile trusted-local qwen-code-local owner/repo\v--model x work", False),
        ("start --profile trusted-local qwen-code-local\nowner/repo work", False),
        ("start --profile trusted-local qwen-code-local owner/repo/extra work", False),
        ("start --profile trusted-local qwen-code-local owner/$(id) work", False),
    ],
)
def test_agent_loop_only_passes_allowed_commands_to_sudo(tmp_path, command, accepted):
    sudo = tmp_path / "sudo"
    command_capture = tmp_path / "command"
    args_capture = tmp_path / "args"
    sudo.write_text(
        "#!/bin/sh\n"
        "printf '%s' \"$SSH_ORIGINAL_COMMAND\" > \"$LOOP_COMMAND_CAPTURE\"\n"
        "printf '%s\\n' \"$@\" > \"$LOOP_ARGS_CAPTURE\"\n",
        encoding="utf-8",
    )
    sudo.chmod(0o755)

    rendered = jinja2.Environment().from_string(
        SCRIPT_TEMPLATE.read_text(encoding="utf-8")
    ).render(agent_sandbox_dispatch_root_command="/usr/local/lib/agent-sandbox/agent-dispatch-ssh-root")
    rendered = rendered.replace("/usr/bin/sudo", str(sudo))
    script = tmp_path / "agent-loop-ssh"
    script.write_text(rendered, encoding="utf-8")
    script.chmod(0o755)

    result = subprocess.run(
        [str(script)],
        env={
            "SSH_ORIGINAL_COMMAND": command,
            "LOOP_COMMAND_CAPTURE": str(command_capture),
            "LOOP_ARGS_CAPTURE": str(args_capture),
        },
        capture_output=True,
        text=True,
        check=False,
    )

    if accepted:
        assert result.returncode == 0
        assert result.stderr == ""
        assert command_capture.read_text(encoding="utf-8") == command
        assert args_capture.read_text(encoding="utf-8").splitlines() == [
            "-n",
            "/usr/local/lib/agent-sandbox/agent-dispatch-ssh-root",
        ]
    else:
        assert result.returncode == 64
        assert result.stderr == "agent-loop: refused\n"
        assert not command_capture.exists()
        assert not args_capture.exists()


def test_loop_account_is_off_by_default_and_all_account_tasks_are_gated():
    defaults = yaml.safe_load(
        (ROLE / "defaults" / "main" / "00-runtime.yml").read_text(encoding="utf-8")
    )
    assert defaults["agent_sandbox_loop_access_enabled"] is False
    assert defaults["agent_sandbox_loop_user"] == "agent-loop"
    assert defaults["agent_sandbox_loop_authorized_keys"] == []

    environment = jinja2.Environment()
    environment.filters["bool"] = bool
    sshd_template = (
        ROLE / "templates" / "dispatch-sshd.conf.j2"
    ).read_text(encoding="utf-8")
    rendered = environment.from_string(sshd_template).render(
        agent_sandbox_dispatch_user="agent-dispatch",
        agent_sandbox_dispatch_command="/usr/local/bin/agent-dispatch-ssh-with-alert",
        agent_sandbox_allow_access_enabled=False,
        agent_sandbox_allow_user="agent-allow",
        agent_sandbox_allow_authorized_keys_file="/etc/ssh/agent-sandbox-allow-keys/agent-allow",
        agent_sandbox_allow_command="/usr/local/bin/agent-allow",
        agent_sandbox_loop_access_enabled=False,
        agent_sandbox_loop_user="agent-loop",
        agent_sandbox_loop_authorized_keys_file="/etc/ssh/agent-sandbox-loop-keys/agent-loop",
        agent_sandbox_loop_command="/usr/local/bin/agent-loop-ssh",
    )
    assert "agent-loop" not in rendered

    tasks = yaml.safe_load(
        (ROLE / "tasks" / "main" / "dispatch_access.yml").read_text(encoding="utf-8")
    )
    loop_tasks = [task for task in tasks if "agent-loop" in task["name"]]
    assert loop_tasks
    assert all(
        task.get("when") == "agent_sandbox_loop_access_enabled | bool"
        for task in loop_tasks
    )
    user = next(
        task["ansible.builtin.user"]
        for task in loop_tasks
        if task["name"] == "Create the agent-loop account"
    )
    assert user["group"] == "{{ agent_sandbox_loop_user }}"
    assert user["groups"] == ""


def test_only_the_loop_account_takes_certificates_and_meets_its_command():
    environment = jinja2.Environment()
    environment.filters["bool"] = bool
    rendered = environment.from_string(
        (ROLE / "templates" / "dispatch-sshd.conf.j2").read_text(encoding="utf-8")
    ).render(
        agent_sandbox_dispatch_user="agent-dispatch",
        agent_sandbox_allow_access_enabled=True,
        agent_sandbox_allow_user="agent-allow",
        agent_sandbox_loop_access_enabled=True,
        agent_sandbox_loop_user="agent-loop",
        agent_sandbox_loop_authorized_keys_file="/etc/ssh/keys/agent-loop",
        agent_sandbox_loop_command="/usr/local/bin/agent-loop-ssh",
    )
    blocks = {block.split()[0]: block for block in rendered.split("Match User ")[1:]}
    assert {user for user, block in blocks.items() if "AuthorizedPrincipalsFile none" not in block} == {"agent-loop"}
    assert "AuthorizedPrincipalsFile /etc/ssh/keys/agent-loop-principals\n" in blocks["agent-loop"]
    assert "ForceCommand /usr/local/bin/agent-loop-ssh\n" in blocks["agent-loop"]


@pytest.mark.parametrize(
    ("variable", "writable_by_the_account"),
    [
        ("agent_sandbox_loop_command", "/home/agent-loop/agent-loop-ssh"),
        ("agent_sandbox_loop_command", "/usr/local/bin/../../../home/agent-loop/run"),
        ("agent_sandbox_loop_authorized_keys_file", "/home/agent-loop/.ssh/authorized_keys"),
    ],
)
def test_command_and_keys_stay_in_directories_that_root_owns(variable, writable_by_the_account):
    defaults = yaml.safe_load((ROLE / "defaults" / "main" / "00-runtime.yml").read_text(encoding="utf-8"))
    tasks = yaml.safe_load((ROLE / "tasks" / "main" / "dispatch_access.yml").read_text(encoding="utf-8"))
    checks = next(
        task["ansible.builtin.assert"]["that"]
        for task in tasks
        if task["name"] == "Validate agent-loop SSH access configuration"
    )
    pattern = next(check.split("'")[1] for check in checks if check.startswith(f"{variable} is match"))
    assert re.match(pattern, defaults[variable])
    assert not re.match(pattern, writable_by_the_account)
