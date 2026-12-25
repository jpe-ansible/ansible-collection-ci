"""OpenHands launcher unit contract: the rendered openhands-canvas.service, its
port and capability, credentials, Docker limits and the loopback health probe."""

from pathlib import Path
import re
import unittest

from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template
import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "openhands"
SERVICES = ROLE / "tasks" / "services.yml"
UNIT = ROLE / "templates" / "openhands-canvas.service.j2"
COMMON_CONF = ROLE / "templates" / "openhands-service-common.conf.j2"
RETIRED_TEMPLATES = (
    "openhands-agent-server.service.j2",
    "openhands-automation.service.j2",
    "openhands.env.j2",
)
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


class OpenHandsServiceUnit(unittest.TestCase):
    def test_the_retired_unit_and_environment_templates_are_gone(self):
        for name in RETIRED_TEMPLATES:
            self.assertFalse((ROLE / "templates" / name).exists(), name)

    def test_the_launcher_binds_the_published_port_with_only_the_bind_capability(self):
        text = UNIT.read_text(encoding="utf-8")
        self.assertIn("AmbientCapabilities=CAP_NET_BIND_SERVICE\n", text)
        self.assertIn("CapabilityBoundingSet=CAP_NET_BIND_SERVICE\n", text)

    def test_the_launcher_unit_wires_the_shared_hardening_template(self):
        text = UNIT.read_text(encoding="utf-8")
        self.assertIn(
            "{{ lookup('ansible.builtin.template', _service_common_template) }}", text
        )
        common = COMMON_CONF.read_text(encoding="utf-8")
        self.assertIn(
            "{{ lookup('ansible.builtin.file', _service_hardening_template) }}",
            common,
        )
        self.assertIn("ReadWritePaths={{ openhands_state_dir }}", common)
        self.assertIn("Restart=on-failure", common)
        self.assertIn("WantedBy=multi-user.target", text)
        install = _task(_load(SERVICES), "Install the Agent Canvas launcher unit")
        self.assertEqual(install["ansible.builtin.template"]["src"], "openhands-canvas.service.j2")
        self.assertEqual(
            install["ansible.builtin.template"]["dest"],
            "/etc/systemd/system/openhands-canvas.service",
        )
        self.assertEqual(
            install["vars"]["_service_hardening_template"],
            "{{ role_path }}/../_shared/templates/systemd-service-hardening.conf.j2",
        )
        self.assertEqual(
            install["vars"]["_service_common_template"],
            "{{ role_path }}/templates/openhands-service-common.conf.j2",
        )

    def test_the_launcher_runs_the_installed_node_and_canvas_bin_on_the_port(self):
        text = UNIT.read_text(encoding="utf-8")
        self.assertIn(
            "exec {{ openhands_node_dir }}/bin/node {{ openhands_canvas_dir }}/bin/agent-canvas"
            " --public --port {{ openhands_canvas_port }}'",
            text,
        )
        self.assertIn("ExecStart=/bin/sh -ec '", text)
        common = COMMON_CONF.read_text(encoding="utf-8")
        self.assertIn("User={{ openhands_user }}", common)
        self.assertIn("WorkingDirectory={{ openhands_state_dir }}", common)
        self.assertIn("Environment=HOME={{ openhands_state_dir }}", common)
        self.assertIn("Environment=PATH={{ openhands_node_dir }}/bin:", common)
        self.assertIn("/usr/local/bin", common)

    def test_the_launcher_loads_its_keys_only_while_enabled(self):
        text = UNIT.read_text(encoding="utf-8")
        blocks = re.findall(r"\{% if openhands_service_enabled \| bool %\}.*?\{% endif %\}", text, re.S)
        gate = "".join(blocks)
        outside = re.sub(r"\{% if openhands_service_enabled \| bool %\}.*?\{% endif %\}", "", text, flags=re.S)
        for credential in (
            "LoadCredential=openhands-backend-key:{{ openhands_backend_key_file }}",
            "LoadCredential=openhands-secret-key:{{ openhands_secrets_dir }}/secret-key",
            "LoadCredential=openhands-automation-kv-secret:"
            "{{ openhands_secrets_dir }}/automation-kv-secret",
        ):
            self.assertIn(credential, gate)
            self.assertNotIn(credential, outside)
        common = COMMON_CONF.read_text(encoding="utf-8")
        self.assertNotIn("EnvironmentFile", common)

    def test_the_launcher_selects_docker_and_the_role_resource_limits(self):
        defaults = _load(ROLE / "defaults" / "main.yml")
        text = UNIT.read_text(encoding="utf-8")
        self.assertEqual(defaults["openhands_conversation_memory_limit"], "4g")
        self.assertEqual(defaults["openhands_conversation_cpus"], "2.0")
        self.assertEqual(defaults["openhands_conversation_pids_limit"], 512)
        self.assertIn("Environment=OH_CONVERSATION_RUNTIME=docker", text)
        self.assertIn("Environment=OH_CONVERSATION_IMAGE={{ _openhands_conversation_image_built }}", text)
        # Any of these would switch off the launcher's own versions and constraints.
        for name in ("OH_AGENT_SERVER_VERSION", "OH_AUTOMATION_VERSION", "UV_CONSTRAINT"):
            self.assertNotIn(name, text)
        self.assertIn("Environment=UV_HTTP_TIMEOUT={{ openhands_uv_http_timeout }}", text)
        self.assertIn(
            "Environment=OH_CONVERSATION_CONTAINER_MEMORY={{ openhands_conversation_memory_limit }}",
            text,
        )
        self.assertIn(
            "Environment=OH_CONVERSATION_CONTAINER_CPUS={{ openhands_conversation_cpus }}",
            text,
        )
        self.assertIn(
            "Environment=OH_CONVERSATION_CONTAINER_PIDS_LIMIT={{ openhands_conversation_pids_limit }}",
            text,
        )

    def test_the_conversation_image_holds_the_package_age_rule_and_drops_root(self):
        tasks = _load(ROLE / "tasks" / "install.yml")
        build = _task(tasks, "Build the conversation image with the package age rule")
        # A failed build must stop the run before anything of the installed launcher changes.
        self.assertEqual([task["name"] for task in tasks[:tasks.index(build)]], ["Require the package caches be declared"])
        dockerfile = build["ansible.builtin.command"]["stdin"]
        # Before RUN, so a new age rule also builds that step again and the task reports a change.
        self.assertTrue(dockerfile.startswith('FROM {{ openhands_conversation_image }}\nENV UV_EXCLUDE_NEWER="7 days"\n'))
        self.assertIn("""echo 'exclude-newer = "7 days"' > /etc/uv/uv.toml""", dockerfile)
        self.assertIn(r"printf '[global]\nuploaded-prior-to = P7D\n' > /etc/pip.conf", dockerfile)
        self.assertEqual(dockerfile.splitlines()[-1], "USER openhands")
        templar = Templar(loader=DataLoader())
        for result, changed in (("CACHED", False), ("DONE 0.3s", True)):
            stderr = f"#4 [1/2] FROM x\n#4 CACHED\n\n#5 [2/2] RUN mkdir -p /etc/uv\n#5 {result}\n"
            templar.available_variables = {"openhands_conversation_image_build": {"stderr": stderr}}
            self.assertIs(templar.template(trust_as_template("{{ " + build["changed_when"] + " }}")), changed)

    def test_only_the_vikunja_task_automation_may_run_longer_than_30_minutes(self):
        defaults = _load(ROLE / "defaults" / "main.yml")
        self.assertEqual(defaults["openhands_vikunja_task_timeout"], 3600)
        self.assertIn(
            "Environment=AUTOMATION_MAX_RUN_DURATION={{ openhands_vikunja_task_timeout }}",
            UNIT.read_text(encoding="utf-8"),
        )
        ci_fix = _task(_load(ROLE / "tasks" / "ci_fix_bodies.yml"), "Build the CI-fix automation request bodies")
        others = [ci_fix["vars"]["_common"]] + defaults["openhands_scheduled_automations"]
        self.assertEqual({entry["timeout"] for entry in others}, {1800})

    def test_the_health_probe_hits_the_root_path_and_never_sends_the_key(self):
        defaults = _load(ROLE / "defaults" / "main.yml")
        self.assertEqual(defaults["openhands_canvas_health_statuses"], HEALTH_STATUSES)
        probe = _task(_load(SERVICES), "Verify the Agent Canvas launcher answers on loopback")
        uri = probe["ansible.builtin.uri"]
        self.assertEqual(uri["url"], "http://127.0.0.1:{{ openhands_canvas_port }}/")
        self.assertEqual(uri["status_code"], "{{ openhands_canvas_health_statuses }}")
        self.assertNotIn("headers", uri)
        self.assertNotIn("body", uri)
        self.assertIs(probe["check_mode"], False)
        self.assertIn("not ansible_check_mode", _condition(probe))
        self.assertEqual(
            probe["until"],
            "openhands_canvas_health.status in openhands_canvas_health_statuses",
        )
        guard = _task(
            _load(SERVICES), "Wait for the Agent Canvas launcher, and show why when it never listens"
        )
        self.assertIn("not ansible_check_mode", _condition(guard))
        wait = _task(guard["block"], "Wait for the Agent Canvas launcher to accept connections")
        self.assertEqual(wait["ansible.builtin.wait_for"]["port"], "{{ openhands_canvas_port }}")
        self.assertEqual(
            wait["ansible.builtin.wait_for"]["timeout"], "{{ openhands_canvas_start_timeout }}"
        )
        journal = _task(guard["rescue"], "Read the launcher's unit state and recent journal")
        self.assertIn("openhands-canvas.service", journal["ansible.builtin.command"]["argv"])
        self.assertIn("ansible.builtin.fail", _task(guard["rescue"], "Fail with the launcher's journal"))

    def test_a_dead_agent_server_gets_one_launcher_restart(self):
        # The launcher supervises only its ingress, so a dead agent server needs a restart from here.
        tasks = _load(SERVICES)
        guard = _task(tasks, "Wait for the agent server behind the launcher, restarting the launcher once")
        self.assertIn("not ansible_check_mode", _condition(guard))
        self.assertGreater(
            tasks.index(guard),
            tasks.index(_task(tasks, "Verify the Agent Canvas launcher answers on loopback")),
        )
        for task in (guard["block"][0], guard["rescue"][1]):
            uri = task["ansible.builtin.uri"]
            self.assertEqual(uri["url"], "http://127.0.0.1:{{ openhands_canvas_port }}/health")
            self.assertNotIn("headers", uri)
            self.assertEqual(task["until"], "openhands_agent_server_health.status == 200")
        restart = guard["rescue"][0]["ansible.builtin.systemd"]
        self.assertEqual((restart["name"], restart["state"]), ("openhands-canvas", "restarted"))
        self.assertEqual(_load(ROLE / "defaults" / "main.yml")["openhands_agent_server_start_timeout"], 480)
        # A second miss reads the launcher's journal and fails with it.
        journal = _task(guard["rescue"], "Read the launcher's journal when the agent server still never came up")
        self.assertIn("openhands-canvas.service", journal["ansible.builtin.command"]["argv"])
        self.assertIn("ansible.builtin.fail", _task(guard["rescue"], "Fail with the launcher's journal"))


if __name__ == "__main__":
    unittest.main()
