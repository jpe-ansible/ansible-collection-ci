"""OpenHands skeleton contract: a role that loads its router key from
a root-only runtime credential file."""

from pathlib import Path
import unittest

import yaml

from app_agent_helpers import _task


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "openhands"
# inventory/group_vars/openhands_host.yml of the deploying repository.
GROUP_VARS = ROOT / "tests" / "fixtures" / "openhands_host.yml"


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class OpenHandsRoleContract(unittest.TestCase):
    def test_defaults_pin_versions_port_state_dir_and_conversation_limits(self):
        defaults = _load(ROLE / "defaults" / "main.yml")
        self.assertEqual(defaults["openhands_canvas_version"], "1.46.0")
        self.assertEqual(defaults["openhands_agent_server_version"], "1.64.1")
        self.assertEqual(defaults["openhands_automation_version"], "1.36.0")
        self.assertEqual(defaults["openhands_port"], 443)
        self.assertEqual(defaults["openhands_canvas_port"], "{{ openhands_port }}")
        self.assertEqual(defaults["openhands_backend_key_file"], "")
        self.assertIs(defaults["openhands_service_enabled"], False)
        self.assertEqual(defaults["openhands_user"], "openhands")
        self.assertEqual(defaults["openhands_state_dir"], "/var/lib/docker/openhands")
        self.assertEqual(defaults["openhands_conversation_memory_limit"], "4g")
        self.assertEqual(defaults["openhands_conversation_cpus"], "2.0")
        self.assertEqual(defaults["openhands_conversation_pids_limit"], 512)

    def test_main_tasks_set_up_identity_then_include_the_install(self):
        tasks = _load(ROLE / "tasks" / "main.yml")
        modules = [
            key for task in tasks for key in task if key.startswith("ansible.builtin.")
        ]
        self.assertEqual(
            sorted(set(modules)),
            [
                "ansible.builtin.apt",
                "ansible.builtin.file",
                "ansible.builtin.group",
                "ansible.builtin.include_tasks",
                "ansible.builtin.user",
            ],
        )
        include = _task(tasks, "Install Agent Canvas and its runtimes")
        self.assertEqual(include["ansible.builtin.include_tasks"], "install.yml")
        # The install needs the user and its home to exist first.
        self.assertGreater(
            tasks.index(include),
            tasks.index(_task(tasks, "Create the OpenHands state directory")),
        )

        user = _task(tasks, "Create the OpenHands system user")["ansible.builtin.user"]
        self.assertEqual(user["groups"], "docker")
        self.assertTrue(user["append"])
        self.assertEqual(user["home"], "{{ openhands_state_dir }}")
        self.assertIs(user["create_home"], False)

        state_dir = _task(tasks, "Create the OpenHands state directory")["ansible.builtin.file"]
        self.assertEqual(state_dir["mode"], "0750")
        self.assertEqual(
            (state_dir["owner"], state_dir["group"]),
            ("{{ openhands_user }}", "{{ openhands_user }}"),
        )

        # Docker's root is 0710 root:root; the user needs search on it to reach its home.
        traverse = _task(
            tasks, "Let the service user pass through the Docker root to its state directory"
        )
        acl = traverse["ansible.posix.acl"]
        self.assertEqual(acl["path"], "{{ openhands_state_dir | dirname }}")
        self.assertEqual((acl["entity"], acl["etype"], acl["permissions"]), ("{{ openhands_user }}", "user", "x"))
        self.assertLess(
            tasks.index(_task(tasks, "Install the ACL tools")), tasks.index(traverse)
        )
        self.assertLess(tasks.index(traverse), tasks.index(include))

    def test_role_uses_runtime_key_files_and_no_bao_lookup(self):
        role_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted(ROLE.rglob("*.yml")) + sorted(ROLE.rglob("*.j2"))
        )
        group_vars = GROUP_VARS.read_text(encoding="utf-8")
        self.assertNotIn("bao_", role_text)
        self.assertNotIn("bao_apps_secrets", group_vars)
        defaults = _load(ROLE / "defaults" / "main.yml")
        self.assertEqual(defaults["openhands_router_key_file"], "")
        self.assertEqual(defaults["openhands_backend_key_file"], "")
        unit = (ROLE / "templates" / "openhands-canvas.service.j2").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "LoadCredential=openhands-backend-key:{{ openhands_backend_key_file }}",
            unit,
        )
        # Nothing in the unit reads the router key; the Canvas LLM profile uses it.
        self.assertNotIn("openhands_router_key_file", unit)

    def test_role_depends_on_the_shared_docker_engine(self):
        meta = _load(ROLE / "meta" / "main.yml")
        self.assertEqual(
            meta["dependencies"],
            [{"role": "jacobpevans.platform.docker_engine", "docker_engine_configure_daemon_json": True}],
        )


if __name__ == "__main__":
    unittest.main()
