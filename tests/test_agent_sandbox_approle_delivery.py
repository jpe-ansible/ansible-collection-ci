from pathlib import Path
import os
import pwd
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "agent_sandbox"
TASKS = ROLE / "tasks" / "main" / "approle.yml"
FIXTURE = ROOT / "tests" / "agent_sandbox_approle_delivery" / "missing_pair.yml"
ALERT_TOKEN_FIXTURE = "tk_" + "a" * 24


def _task(tasks, name):
    return next(task for task in tasks if task.get("name") == name)


class AgentSandboxCredentialContract(unittest.TestCase):
    def test_secret_reader_group_uses_name_keyed_getent_fields(self):
        tasks = yaml.safe_load(
            (ROLE / "tasks" / "main" / "deploy.yml").read_text()
        )
        lookup = _task(tasks, "Read the private ZCode service secret-reader group")
        self.assertEqual(
            lookup["ansible.builtin.getent"],
            {
                "database": "group",
                "key": "{{ agent_sandbox_zcode_web_secret_group }}",
            },
        )

        guard = _task(
            tasks, "Require the ZCode service secret-reader group to have no host members"
        )
        getent_facts = "{{ _agent_sandbox_zcode_secret_group.ansible_facts.getent_group }}"
        group_name = "{{ agent_sandbox_zcode_web_secret_group }}"
        self.assertEqual(guard["vars"]["_zcode_secret_group_facts"], getent_facts)
        self.assertEqual(guard["vars"]["_zcode_secret_group_name"], group_name)
        self.assertEqual(
            guard["vars"]["_zcode_secret_group_members"],
            "{{ _zcode_secret_group_facts[_zcode_secret_group_name][2] }}",
        )
        container = _task(
            tasks, "Set the ZCode service container's supplemental secret group"
        )
        self.assertEqual(
            container["vars"]["_zcode_secret_group_facts"], getent_facts
        )
        self.assertEqual(container["vars"]["_zcode_secret_group_name"], group_name)
        self.assertEqual(
            container["ansible.builtin.set_fact"]["agent_sandbox_zcode_web_secret_gid"],
            "{{ _zcode_secret_group_facts[_zcode_secret_group_name][1] }}",
        )

    def test_dispatcher_alert_settings_follow_dispatch_access_gate(self):
        role_tasks = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
        delivery = _task(role_tasks, "Deliver refused-login alert settings")
        self.assertEqual(
            delivery["when"], "agent_sandbox_dispatch_access_enabled | bool"
        )

    def test_credentials_are_tagged_and_restricted(self):
        defaults = (ROLE / "defaults/main/00-runtime.yml").read_text()
        self.assertIn("OPENBAO_APPROLE_OPEN_LLM_ROLE_ID", defaults)
        self.assertIn("OPENBAO_APPROLE_OPEN_LLM_SECRET_ID", defaults)

        role_tasks = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
        delivery = _task(role_tasks, "Deliver sandbox credentials")
        self.assertEqual(delivery["ansible.builtin.import_tasks"], "main/approle.yml")
        self.assertEqual(delivery["tags"], ["agent_sandbox", "agent_sandbox_credentials"])

        tasks = yaml.safe_load(TASKS.read_text())
        directory = _task(tasks, "Create dispatcher credential directory")["ansible.builtin.file"]
        self.assertEqual(
            (directory["owner"], directory["group"], directory["mode"]),
            ("root", "{{ agent_sandbox_dispatch_user }}", "0750"),
        )
        copies = [task["ansible.builtin.copy"] for task in tasks if "ansible.builtin.copy" in task]
        self.assertEqual(len(copies), 2)
        self.assertEqual(
            {copy["dest"] for copy in copies},
            {
                "/etc/agent-dispatch/approle/role_id",
                "/etc/agent-dispatch/approle/secret_id",
            },
        )
        for task, copy in zip(
            [task for task in tasks if "ansible.builtin.copy" in task], copies, strict=True
        ):
            self.assertIs(task["no_log"], True)
            self.assertEqual(
                (copy["owner"], copy["group"], copy["mode"]),
                ("root", "{{ agent_sandbox_dispatch_user }}", "0440"),
            )

        # Fixture of the deploying repository's
        # playbooks/site/03-notifications-and-core-apps.yml (agent_sandbox_host play).
        site = [
            {
                "name": "Deploy agent sandbox egress boundary",
                "hosts": "agent_sandbox_host",
                "become": True,
                "gather_facts": False,
                "tags": ["agent_sandbox"],
                "tasks": [
                    {
                        "name": "Converge agent_sandbox (isolated — failure does not abort downstream plays)",
                        "tags": ["agent_sandbox"],
                        "block": [
                            {
                                "name": "Gather host facts for the service bind address",
                                "ansible.builtin.include_tasks": {
                                    "file": "../tasks/gather.yml",
                                    "apply": {"tags": ["agent_sandbox"]},
                                },
                                "tags": ["agent_sandbox"],
                            },
                            {
                                "name": "Include agent_sandbox role",
                                "ansible.builtin.include_role": {
                                    "name": "agent_sandbox",
                                    "apply": {"tags": ["agent_sandbox"]},
                                },
                                "tags": ["agent_sandbox", "agent_sandbox_credentials"],
                            },
                        ],
                        "rescue": [
                            {
                                "name": "Record isolated failure and continue",
                                "ansible.builtin.include_tasks": "../tasks/record_isolated_failure.yml",
                                "vars": {"_isolated_play_name": "agent_sandbox"},
                            }
                        ],
                    }
                ],
            }
        ]
        play = next(play for play in site if play.get("hosts") == "agent_sandbox_host")
        self.assertNotIn("agent_sandbox_credentials", play["tags"])
        block = next(task for task in play["tasks"] if "block" in task)
        self.assertNotIn("agent_sandbox_credentials", block["tags"])
        include = _task(block["block"], "Include agent_sandbox role")
        self.assertIn("agent_sandbox_credentials", include["tags"])
        credential_tagged = [
            task
            for task in block["block"]
            if "agent_sandbox_credentials" in task.get("tags", [])
        ]
        self.assertEqual(
            credential_tagged,
            [include],
        )
        self.assertEqual(
            include["ansible.builtin.include_role"]["apply"]["tags"], ["agent_sandbox"]
        )

        compose = (ROLE / "templates" / "docker-compose.yml.j2").read_text()
        self.assertNotIn("/etc/agent-dispatch/approle", compose)

    def test_dispatcher_alert_secret_is_written_to_root_only_env_file(self):
        tasks = yaml.safe_load(
            (ROLE / "tasks" / "main" / "dispatcher_alert.yml").read_text()
        )
        directory = _task(tasks, "Create the private dispatcher alert settings directory")
        directory_settings = directory["ansible.builtin.file"]
        self.assertEqual(
            (directory_settings["owner"], directory_settings["group"], directory_settings["mode"]),
            ("root", "root", "0700"),
        )
        delivery = _task(tasks, "Install dispatcher refused-login alert settings")
        template = delivery["ansible.builtin.template"]
        self.assertEqual(
            (template["owner"], template["group"], template["mode"]),
            ("root", "root", "0600"),
        )
        self.assertIs(delivery["no_log"], True)

        alert_template = (ROLE / "templates" / "dispatcher-alert.env.j2").read_text()
        self.assertIn("AGENT_DISPATCH_NTFY_ALERT_URL=", alert_template)
        self.assertIn("AGENT_DISPATCH_NTFY_ALERT_TOKEN=", alert_template)
        self.assertIn("NTFY_AI_JOBS_TOKEN", (ROLE / "defaults/main/00-runtime.yml").read_text())

        ssh_wrapper = (ROLE / "templates" / "dispatch-ssh-with-alert.sh.j2").read_text()
        self.assertIn("sudo -n {{ agent_sandbox_dispatch_root_command }}", ssh_wrapper)
        ssh_root = (ROLE / "templates" / "dispatch-ssh-root.sh.j2").read_text()
        self.assertIn("done < \"{{ agent_sandbox_dispatch_alert_env_file }}\"", ssh_root)
        self.assertIn(
            'exec /usr/sbin/runuser --preserve-environment --user "{{ agent_sandbox_dispatch_user }}" -- "{{ agent_sandbox_dispatch_upstream_command }}"',
            ssh_root,
        )
        self.assertNotIn(". \"{{ agent_sandbox_dispatch_alert_env_file }}\"", ssh_root)
        self.assertNotIn("sudo", ssh_root)
        sudoers = (ROLE / "templates" / "dispatch-sudoers.j2").read_text()
        self.assertIn('env_keep += "SSH_ORIGINAL_COMMAND"', sudoers)

        # Fixtures of the deploying repository's
        # playbooks/tasks/publish_secret_domain_facts.yml (sandbox task) and
        # playbooks/site/00-resource-domain-secrets-prefetch.yml (import line).
        secret_scope = (
            "- name: Publish empty secret-domain facts to sandbox hosts\n"
            "  ansible.builtin.set_fact:\n"
            "    bao_observability_secrets: {}\n"
            "    bao_local_cloud_secrets: {}\n"
            "    bao_monitoring_secrets: {}\n"
            "    bao_local_llm_secrets: {}\n"
            "    bao_apps_secrets: {}\n"
            "    bao_db_consumer_secrets: {}\n"
            "    bao_postgres_backup_s3_secrets: {}\n"
            "    bao_postgres_backup_b2_secrets: {}\n"
            "    bao_homebox_backup_s3_secrets: {}\n"
            "    bao_homebox_backup_b2_secrets: {}\n"
            "    bao_nautobot_backup_b2_secrets: {}\n"
            "    bao_trace_archive_b2_secrets: {}\n"
            "    bao_ntfy_secrets: {}\n"
            "    bao_media_secrets: {}\n"
            "    bao_clickhouse_ingest_secrets: {}\n"
            "    bao_clickhouse_wall_secrets: {}\n"
            "  no_log: true\n"
            "  when: inventory_hostname in groups.get('agent_sandbox_host', [])\n"
        )
        prefetch_play = (
            "          ansible.builtin.import_tasks: ../tasks/publish_secret_domain_facts.yml\n"
        )
        self.assertIn(
            "ansible.builtin.import_tasks: ../tasks/publish_secret_domain_facts.yml",
            prefetch_play,
        )
        self.assertIn("bao_apps_secrets: {}", secret_scope)
        self.assertIn(
            "when: inventory_hostname in groups.get('agent_sandbox_host', [])",
            secret_scope,
        )

    def test_dispatcher_alert_helper_parses_env_without_shell_evaluation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            env_file = temp / "dispatcher-alert.env"
            result_file = temp / "result"
            upstream = temp / "dispatcher"
            runuser = temp / "runuser"
            marker = temp / "executed"
            getent = temp / "getent"
            dispatcher_home = temp / "dispatcher-home"
            dispatcher_home.mkdir()
            getent.write_text(
                "#!/bin/sh\n"
                '[ "$1" = passwd ] && [ "$2" = agent-dispatch ] || exit 2\n'
                f"printf '%s:x:1001:1001:Agent Dispatcher:{dispatcher_home}:/bin/sh\\n' \"$2\"\n"
            )
            getent.chmod(0o755)
            upstream.write_text(
                "#!/bin/sh\nprintf '%s|%s|%s|%s|%s' \"$AGENT_DISPATCH_NTFY_ALERT_URL\" "
                f'"$AGENT_DISPATCH_NTFY_ALERT_TOKEN" "$SSH_ORIGINAL_COMMAND" '
                f'"$HOME" "${{DOCKER_CONFIG-unset}}" > "{result_file}"\n'
            )
            upstream.chmod(0o755)
            runuser.write_text(
                "#!/bin/sh\n"
                "[ \"$1\" = --preserve-environment ] && [ \"$2\" = --user ] && "
                "[ \"$4\" = -- ] || exit 64\n"
                "shift 4\nexec \"$@\"\n"
            )
            runuser.chmod(0o755)
            helper = (
                (ROLE / "templates" / "dispatch-ssh-root.sh.j2")
                .read_text()
                .replace("{{ agent_sandbox_dispatch_alert_env_file }}", str(env_file))
                .replace("{{ agent_sandbox_dispatch_user }}", "agent-dispatch")
                .replace("{{ agent_sandbox_dispatch_upstream_command }}", str(upstream))
                .replace("/usr/sbin/runuser", str(runuser))
            )
            helper_file = temp / "dispatcher-root-helper"
            helper_file.write_text(helper)
            helper_file.chmod(0o755)
            env_file.write_text(
                "AGENT_DISPATCH_NTFY_ALERT_URL=https://ntfy.example.invalid\n"
                f"AGENT_DISPATCH_NTFY_ALERT_TOKEN={ALERT_TOKEN_FIXTURE}\n"
            )
            env_file.chmod(0o600)
            process_env = {
                "PATH": f"{temp}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                "SSH_ORIGINAL_COMMAND": "run fixture",
                "DOCKER_CONFIG": "/root/.docker/config.json",
            }

            result = subprocess.run(
                ["bash", str(helper_file)], env=process_env, capture_output=True, text=True, check=False
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result_file.read_text(),
                "https://ntfy.example.invalid|"
                f"{ALERT_TOKEN_FIXTURE}|run fixture|{dispatcher_home}|unset",
            )

            env_file.write_text(
                "AGENT_DISPATCH_NTFY_ALERT_URL="
                f"https://ntfy.example.invalid/$(touch {marker})\n"
                f"AGENT_DISPATCH_NTFY_ALERT_TOKEN={ALERT_TOKEN_FIXTURE}\n"
            )
            result = subprocess.run(
                ["bash", str(helper_file)], env=process_env, capture_output=True, text=True, check=False
            )
            self.assertEqual(result.returncode, 78)
            self.assertFalse(marker.exists())

    def test_dispatcher_alert_helper_drops_effective_uid_when_running_as_root(self):
        runuser_path = Path("/usr/sbin/runuser")
        if os.name != "posix" or os.geteuid() != 0 or not runuser_path.is_file():
            self.skipTest("requires a root Linux test runner with util-linux runuser")
        try:
            target = pwd.getpwnam("nobody")
        except KeyError:
            self.skipTest("requires the standard nobody account")

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            temp.chmod(0o755)
            env_file = temp / "dispatcher-alert.env"
            result_file = temp / "result"
            upstream = temp / "dispatcher"
            upstream.write_text(
                "#!/bin/sh\n"
                f"printf '%s|%s|%s' \"$(/usr/bin/id -u)\" "
                f'"$AGENT_DISPATCH_NTFY_ALERT_TOKEN" "$SSH_ORIGINAL_COMMAND" > "{result_file}"\n'
            )
            upstream.chmod(0o755)
            result_file.touch(mode=0o666)
            result_file.chmod(0o666)
            env_file.write_text(
                "AGENT_DISPATCH_NTFY_ALERT_URL=https://ntfy.example.invalid\n"
                f"AGENT_DISPATCH_NTFY_ALERT_TOKEN={ALERT_TOKEN_FIXTURE}\n"
            )
            env_file.chmod(0o600)
            helper = (
                (ROLE / "templates" / "dispatch-ssh-root.sh.j2")
                .read_text()
                .replace("{{ agent_sandbox_dispatch_alert_env_file }}", str(env_file))
                .replace("{{ agent_sandbox_dispatch_user }}", "nobody")
                .replace("{{ agent_sandbox_dispatch_upstream_command }}", str(upstream))
            )
            helper_file = temp / "dispatcher-root-helper"
            helper_file.write_text(helper)
            helper_file.chmod(0o755)

            result = subprocess.run(
                ["/bin/bash", str(helper_file)],
                env={"PATH": "/usr/bin:/bin", "SSH_ORIGINAL_COMMAND": "run fixture"},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result_file.read_text(), f"{target.pw_uid}|{ALERT_TOKEN_FIXTURE}|run fixture"
            )

    def test_missing_pair_fails_and_credential_tag_runs_alone(self):
        result = subprocess.run(
            [
                "ansible-playbook",
                str(FIXTURE),
                "-i",
                "localhost,",
                "-c",
                "local",
                "--tags",
                "agent_sandbox_credentials",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("The dispatcher credential pair must include non-empty role ID and secret ID values", output)
        self.assertNotIn("Prepare the restricted dispatcher account", output)
        self.assertNotIn("Deploy the egress boundary network", output)


if __name__ == "__main__":
    unittest.main()
