from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]
ROLE = ROOT / "roles" / "herdr_server"


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class HerdrServerContract(unittest.TestCase):
    def test_caller_inputs_and_secure_service_contract(self):
        defaults = _load(ROLE / "defaults/main.yml")
        specs = _load(ROLE / "meta/argument_specs.yml")["argument_specs"]["main"]["options"]
        for name in (
            "herdr_server_flake_ref",
            "herdr_server_host_attr",
            "herdr_server_model_base_url",
        ):
            self.assertTrue(specs[name]["required"])
            self.assertNotIn(name, defaults)

        self.assertEqual(defaults["herdr_server_model_api_key"], "")
        self.assertEqual(defaults["herdr_server_hail_slack_bot_token"], "")
        self.assertIs(defaults["herdr_server_deploy_enabled"], True)
        self.assertNotIn("lookup('env'", str(defaults))

        tasks = _load(ROLE / "tasks/main.yml")
        deploy = next(task for task in tasks if task["name"] == "Converge the guest from its flake")
        self.assertEqual(
            deploy["ansible.builtin.include_role"]["name"],
            "jacobpevans.platform.nixos_deploy",
        )
        self.assertEqual(deploy["when"], "herdr_server_deploy_enabled | bool")

        env_task = next(task for task in tasks if task["name"] == "Deploy the herdr environment file")
        hail_task = next(task for task in tasks if task["name"] == "Deploy the herdr-hail environment file")
        for task in (env_task, hail_task):
            self.assertEqual(task["ansible.builtin.template"]["mode"], "0600")
            self.assertTrue(task["no_log"])
        self.assertEqual(
            hail_task["when"],
            [f"herdr_server_hail_slack_{name}_token | length > 0" for name in ("bot", "app")],
        )
        self.assertEqual(
            _load(ROLE / "handlers/main.yml")[0]["when"],
            "herdr_server_deploy_enabled | bool",
        )
