from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]
ROLE = ROOT / "roles" / "herdr_remote"


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class HerdrRemoteContract(unittest.TestCase):
    def test_caller_inputs_and_relay_access_contract(self):
        defaults = _load(ROLE / "defaults/main.yml")
        specs = _load(ROLE / "meta/argument_specs.yml")["argument_specs"]["main"]["options"]
        for name in (
            "herdr_remote_flake_ref",
            "herdr_remote_host_attr",
            "herdr_remote_hostname",
            "herdr_remote_remotes",
        ):
            self.assertTrue(specs[name]["required"])
            self.assertNotIn(name, defaults)
        self.assertEqual(
            defaults["herdr_remote_trusted_origins"],
            "https://{{ herdr_remote_hostname }}",
        )
        self.assertEqual(defaults["herdr_remote_relay_token"], "")
        self.assertIs(defaults["herdr_remote_tunnel_enabled"], False)
        self.assertIs(defaults["herdr_remote_deploy_enabled"], True)
        self.assertNotIn("lookup('env'", str(defaults))
        self.assertNotIn("groups[", str(defaults))
        self.assertNotIn("hostvars", str(defaults))

        tasks = _load(ROLE / "tasks/main.yml")
        checks = tasks[:2]
        self.assertIn("herdr_remote_remotes | length > 0", str(checks[0]))
        self.assertIn("herdr_remote_relay_token | length > 0", str(checks[1]))
        deploy = next(task for task in tasks if task["name"] == "Converge the guest from its flake")
        self.assertEqual(
            deploy["ansible.builtin.include_role"]["name"],
            "jacobpevans.platform.nixos_deploy",
        )
        self.assertEqual(deploy["when"], "herdr_remote_deploy_enabled | bool")
        env_task = next(task for task in tasks if task["name"] == "Deploy the herdr-remote environment file")
        self.assertEqual(env_task["ansible.builtin.template"]["mode"], "0600")
        self.assertTrue(env_task["no_log"])
