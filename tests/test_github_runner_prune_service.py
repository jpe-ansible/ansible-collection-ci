"""A changed Docker reclaim unit starts its one-shot service."""

from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class GithubRunnerPruneService(unittest.TestCase):
    def test_changed_service_template_notifies_its_handler(self):
        tasks = yaml.safe_load(
            (ROOT / "roles/github_runner/tasks/data_disk_timers.yml").read_text(encoding="utf-8")
        )
        service_task = next(
            task
            for task in tasks
            if task.get("name") == "Deploy the Docker data reclaim service"
        )
        handler_name = "Run the Docker data reclaim service"
        self.assertEqual(service_task.get("notify"), handler_name)

        handlers = yaml.safe_load(
            (ROOT / "roles/github_runner/handlers/main.yml").read_text(encoding="utf-8")
        )
        handler = next(task for task in handlers if task.get("name") == handler_name)
        self.assertEqual(handler["ansible.builtin.systemd"]["name"], "github-runner-docker-prune.service")
        self.assertEqual(handler["ansible.builtin.systemd"]["state"], "started")
        self.assertEqual(handler.get("when"), "not ansible_check_mode")


if __name__ == "__main__":
    unittest.main()
