"""OpenHands service contract: the Agent Canvas launcher unit and its
credentials gated on openhands_service_enabled, retired units removed on every
converge, the router settings, and no key value anywhere in the repository."""

from pathlib import Path
import re
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "openhands"
SERVICES = ROLE / "tasks" / "services.yml"
# inventory/group_vars/openhands_host.yml of the deploying repository.
GROUP_VARS = ROOT / "tests" / "fixtures" / "openhands_host.yml"
UNIT = ROLE / "templates" / "openhands-canvas.service.j2"
COMMON_CONF = ROLE / "templates" / "openhands-service-common.conf.j2"
RETIRED_TEMPLATES = (
    "openhands-agent-server.service.j2",
    "openhands-automation.service.j2",
    "openhands.env.j2",
)
RETIRED_UNITS = ("openhands-agent-server", "openhands-automation")
HEALTH_STATUSES = [200, 204, 301, 302, 303, 307, 308, 401]


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _task(tasks, name):
    return next(task for task in tasks if task.get("name") == name)


def _condition(task):
    when = task.get("when", "")
    if isinstance(when, list):
        when = " ".join(map(str, when))
    return when


class OpenHandsServiceInstall(unittest.TestCase):
    def test_install_header_points_to_the_existing_service_tasks(self):
        header = (ROLE / "tasks" / "install.yml").read_text(encoding="utf-8").splitlines()[:5]
        self.assertIn("services.yml", " ".join(header))
        self.assertNotIn("later PR", " ".join(header))


class OpenHandsServiceGate(unittest.TestCase):
    def test_service_defaults_to_disabled(self):
        defaults = _load(ROLE / "defaults" / "main.yml")
        self.assertIs(defaults["openhands_service_enabled"], False)

    def test_every_secret_touching_task_is_gated_on_the_flag(self):
        tasks = _load(SERVICES)
        for name in (
            "Create the service secrets directory",
            "Read the generate-once service secrets",
            "Generate the service secrets a first enable is missing",
            "Resolve the effective service secrets",
        ):
            self.assertIn("openhands_service_enabled", _condition(_task(tasks, name)), name)

    def test_only_the_launcher_secrets_are_generated(self):
        tasks = _load(SERVICES)
        read = _task(tasks, "Read the generate-once service secrets")
        self.assertEqual(
            read["loop"], ["secret-key", "automation-kv-secret"]
        )
        require = _task(tasks, "Require the resolved service secrets")
        self.assertEqual(
            require["ansible.builtin.assert"]["that"],
            [
                "openhands_service_secrets['secret-key'] | length > 0",
                "openhands_service_secrets['automation-kv-secret'] | length > 0",
            ],
        )

    def test_the_service_gate_requires_both_key_files_only_when_enabled(self):
        defaults = _load(ROLE / "defaults" / "main.yml")
        self.assertEqual(defaults["openhands_router_key_file"], "")
        self.assertEqual(defaults["openhands_backend_key_file"], "")
        gate = _task(
            _load(ROLE / "tasks" / "assert_service_inputs.yml"),
            "Assert the service startup inputs",
        )
        self.assertIn("openhands_service_enabled | bool", _condition(gate))
        that = gate["ansible.builtin.assert"]["that"]
        self.assertIn("openhands_router_key_file | trim | length > 0", that)
        self.assertIn("openhands_backend_key_file | trim | length > 0", that)

    def test_the_launcher_stays_disabled_and_stopped_when_the_flag_is_off(self):
        manage = _task(_load(SERVICES), "Set the Agent Canvas launcher's enable state")
        systemd = manage["ansible.builtin.systemd_service"]
        self.assertEqual(systemd["name"], "openhands-canvas")
        self.assertEqual(systemd["enabled"], "{{ openhands_service_enabled | bool }}")
        self.assertEqual(
            systemd["state"],
            "{{ 'started' if (openhands_service_enabled | bool) else 'stopped' }}",
        )
        self.assertIs(systemd["daemon_reload"], True)

    def test_retired_units_and_environment_file_are_removed_on_every_converge(self):
        tasks = _load(SERVICES)
        find = _task(tasks, "Find the retired OpenHands units")
        self.assertIs(find["check_mode"], False)
        self.assertEqual(find["loop"], list(RETIRED_UNITS))
        stop = _task(tasks, "Stop and disable the retired OpenHands units")
        self.assertNotIn("when", stop)
        self.assertIn("stat.exists", stop["loop"])
        systemd = stop["ansible.builtin.systemd_service"]
        self.assertEqual(systemd["state"], "stopped")
        self.assertIs(systemd["enabled"], False)
        remove = _task(tasks, "Remove the retired OpenHands units, environment file, venv and secrets")
        self.assertNotIn("when", remove)
        # The previous launcher needs one of these files until the new one answers.
        self.assertIs(remove, tasks[-1])
        self.assertEqual(remove["ansible.builtin.file"]["state"], "absent")
        paths = " ".join(remove["loop"])
        for unit in RETIRED_UNITS:
            self.assertIn(f"/etc/systemd/system/{unit}.service", paths)
        for path in ("openhands.env", "services-py312", "python", "uv-constraints.txt"):
            self.assertIn("{{ openhands_install_dir }}/" + path, remove["loop"])
        for secret in ("session-api-key", "automation-local-api-key"):
            self.assertIn(f"{{{{ openhands_secrets_dir }}}}/{secret}", paths)

    def test_the_generate_once_secrets_are_never_regenerated_behind_a_file(self):
        tasks = _load(SERVICES)
        read = _task(tasks, "Read the generate-once service secrets")
        self.assertIn("openhands_secrets_dir", read["ansible.builtin.slurp"]["src"])
        generate = _task(tasks, "Generate the service secrets a first enable is missing")
        loop = " ".join(str(part) for part in generate["loop"].split())
        self.assertIn("rejectattr('content', 'defined')", loop)
        store = _task(tasks, "Store the generated service secrets")
        self.assertEqual(store["ansible.builtin.copy"]["mode"], "0600")
        self.assertIs(store["no_log"], True)
        self.assertEqual(store["notify"], "Restart the OpenHands launcher")

    def test_a_key_on_disk_is_never_replaced(self):
        tasks = _load(SERVICES)
        read = _task(tasks, "Read the generate-once service secrets")
        self.assertIn("'file not found' not in", read["failed_when"])
        self.assertIn("| lower)", read["failed_when"])
        store = _task(tasks, "Store the generated service secrets")
        self.assertIs(store["ansible.builtin.copy"]["force"], False)

    def test_a_requested_reset_sets_aside_every_store_under_the_key(self):
        tasks = _load(SERVICES)
        names = [task.get("name") for task in tasks]
        reset_name = "Set aside the agent server stores a lost secret key left unreadable, when asked"
        self.assertLess(names.index(reset_name), names.index("Restart the Agent Canvas launcher before probing it"))
        reset = _task(tasks, reset_name)
        self.assertEqual(reset["loop"], ["secrets.json", "settings.json", "profiles", "agent-profiles"])
        self.assertEqual(reset["ansible.builtin.command"]["removes"], "{{ _home }}/{{ item }}")
        self.assertEqual(reset["vars"]["_home"], "{{ openhands_state_dir }}/.openhands")
        self.assertIn(".unreadable-", reset["ansible.builtin.command"]["argv"][-1])
        for gate in ("openhands_secrets_store_reset | bool", "not ansible_check_mode"):
            self.assertIn(gate, _condition(reset))
        self.assertEqual(reset["notify"], "Restart the OpenHands launcher")
        self.assertIs(_load(ROLE / "defaults" / "main.yml")["openhands_secrets_store_reset"], False)
        restart = _task(
            _load(ROLE / "tasks" / "vikunja_task.yml"),
            "Restart the launcher key agent so it stores the GitHub tokens again after the stores were set aside",
        )
        self.assertIn("openhands_stores_set_aside | default({}) is changed", _condition(restart))


class OpenHandsRouterLLM(unittest.TestCase):
    def test_the_router_settings_stay_defaults_and_no_unit_reads_the_router_key(self):
        defaults = _load(ROLE / "defaults" / "main.yml")
        self.assertEqual(
            defaults["openhands_router_base_url"],
            "https://llm.{{ ingress_domain }}/v1",
        )
        self.assertEqual(defaults["openhands_router_model"], "medium")
        text = UNIT.read_text(encoding="utf-8")
        self.assertNotIn("openhands_router_key_file", text)
        self.assertNotIn("LLM_API_KEY", text)
        self.assertFalse((ROLE / "templates" / "openhands.env.j2").exists())


class OpenHandsNoKeyValues(unittest.TestCase):
    def test_no_role_file_assigns_a_key_value(self):
        scanned = (
            sorted(ROLE.rglob("*.yml"))
            + sorted(ROLE.rglob("*.j2"))
            + [GROUP_VARS, ROLE / "README.md"]
        )
        self.assertGreaterEqual(len(scanned), 8)
        quoted_secret_assignment = re.compile(
            r"(key|secret|password)\s*[:=]\s*[\"'](?![\{\[])[^\"']{8,}[\"']",
            re.IGNORECASE,
        )
        for path in scanned:
            for line in path.read_text(encoding="utf-8").splitlines():
                self.assertIsNone(
                    quoted_secret_assignment.search(line),
                    f"{path.relative_to(ROOT)} carries a literal: {line.strip()!r}",
                )

    def test_the_verify_fixture_declares_no_secret_values(self):
        verify = _load(ROOT / "tests" / "template_render" / "verify" / "openhands.yml")
        play = verify[0]
        self.assertNotIn("openhands_router_key", play["vars"])
        self.assertNotIn("openhands_service_secrets", play["vars"])
        self.assertNotIn("openhands_backend_key", play["vars"])

    def test_the_units_render_without_any_key_value(self):
        text = UNIT.read_text(encoding="utf-8")
        for marker in (
            "Environment=LOCAL_BACKEND_API_KEY=",
            "Environment=OH_SECRET_KEY=",
            "Environment=AUTOMATION_KV_SECRET=",
            "LLM_API_KEY={{",
        ):
            self.assertNotIn(marker, text)

    def test_the_launcher_reads_each_key_only_through_a_loaded_credential(self):
        text = UNIT.read_text(encoding="utf-8")
        self.assertEqual(text.count("openhands_backend_key_file"), 1)
        self.assertIn(
            "LoadCredential=openhands-backend-key:{{ openhands_backend_key_file }}",
            text,
        )
        self.assertIn('"$$CREDENTIALS_DIRECTORY/openhands-backend-key"', text)
        self.assertIn('"$$CREDENTIALS_DIRECTORY/openhands-secret-key"', text)
        self.assertIn('"$$CREDENTIALS_DIRECTORY/openhands-automation-kv-secret"', text)
        self.assertNotIn("Environment=LOCAL_BACKEND_API_KEY", text)

    def test_the_launcher_exports_traces_over_otlp_http_only_when_configured(self):
        text = UNIT.read_text(encoding="utf-8")
        self.assertIn("{% if openhands_otel_traces_endpoint | length > 0 %}", text)
        self.assertIn(
            "Environment=OTEL_EXPORTER_OTLP_TRACES_ENDPOINT={{ openhands_otel_traces_endpoint }}",
            text,
        )
        self.assertIn("Environment=OTEL_EXPORTER_OTLP_TRACES_PROTOCOL=http/protobuf", text)


if __name__ == "__main__":
    unittest.main()
