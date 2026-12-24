from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "agent_sandbox"
WORKBOOK_UNIT = ROLE / "templates" / "ci-resolver-workbook.service.j2"
GIT_COMMAND_PREFIX = "ExecStart=/usr/bin/git -C {{ agent_sandbox_ci_resolver_checkout_dir }} "


def _task(tasks, name):
    return next(task for task in tasks if task.get("name") == name)


def _workbook_refresh_arguments():
    """The git arguments of every refresh command in the workbook unit."""
    unit = WORKBOOK_UNIT.read_text()
    return [
        line.removeprefix(GIT_COMMAND_PREFIX).split()
        for line in unit.splitlines()
        if line.startswith(GIT_COMMAND_PREFIX)
    ]


def _git(repository, *arguments, check=False):
    """Runs git in a repository and returns the completed process."""
    return subprocess.run(
        ["git", "-C", str(repository), *arguments],
        capture_output=True,
        text=True,
        check=check,
    )


def _commit(repository, message):
    """Stages every change, then commits it with an identity that ignores the machine's git settings."""
    _git(repository, "add", "--all", check=True)
    return _git(
        repository,
        "-c",
        "user.name=CI Resolver Fixture",
        "-c",
        "user.email=ci-resolver@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--message",
        message,
        check=True,
    )


class AgentSandboxCiResolverContract(unittest.TestCase):
    def setUp(self):
        self.defaults = yaml.safe_load((ROLE / "defaults/main/00-runtime.yml").read_text())
        self.defaults.update(yaml.safe_load((ROLE / "defaults/main/10-ci-resolver.yml").read_text()))
        self.tasks = yaml.safe_load((ROLE / "tasks" / "main" / "ci_resolver.yml").read_text())
        self.install = _task(self.tasks, "Install CI resolver")
        self.install_tasks = self.install["block"]

    def test_inventory_enables_live_resolver_with_environment_scoped_repositories(self):
        # Fixture of the deploying repository's sandbox host_vars.
        inventory = {
            "agent_sandbox_ci_resolver_enabled": True,
            "agent_sandbox_ci_resolver_shadow": False,
        }
        self.assertIs(inventory["agent_sandbox_ci_resolver_enabled"], True)
        self.assertIs(inventory["agent_sandbox_ci_resolver_shadow"], False)
        self.assertNotIn("agent_sandbox_ci_resolver_repos", inventory)
        self.assertEqual(self.defaults["agent_sandbox_ci_resolver_max_attempts"], 3)
        self.assertNotIn("agent_sandbox_ci_resolver_max_attempts", inventory)
        self.assertEqual(self.defaults["agent_sandbox_ci_resolver_model_tiers"], "t2")

    def test_ci_resolver_repos_are_environment_driven_and_non_empty(self):
        default = self.defaults["agent_sandbox_ci_resolver_repos"]
        self.assertIn("AGENT_SANDBOX_CI_RESOLVER_REPOS", default)
        self.assertIn("from_json", default)
        self.assertIn("default('[]', true)", default)
        validation = _task(self.tasks, "Validate CI resolver prerequisites")
        conditions = validation["ansible.builtin.assert"]["that"]
        self.assertIn("agent_sandbox_ci_resolver_repos is not string", conditions)
        self.assertIn("agent_sandbox_ci_resolver_repos | length > 0", conditions)
        self.assertIn(
            "agent_sandbox_ci_resolver_repos"
            " | reject('match', '^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$')"
            " | list | length == 0",
            conditions,
        )
        self.assertIn(
            "AGENT_SANDBOX_CI_RESOLVER_REPOS",
            validation["ansible.builtin.assert"]["fail_msg"],
        )
        environment = (ROLE / "templates" / "ci-resolver.env.j2").read_text()
        self.assertIn("{{ agent_sandbox_ci_resolver_repos | join(',') }}", environment)

    def test_ci_resolver_workbook_repository_is_environment_driven(self):
        self.assertIn(
            "AGENT_SANDBOX_CI_RESOLVER_WORKBOOK_REPOSITORY",
            self.defaults["agent_sandbox_ci_resolver_workbook_repository"],
        )
        self.assertIn(
            "example-org/example-workbook",
            self.defaults["agent_sandbox_ci_resolver_workbook_repository"],
        )
        validation = _task(self.tasks, "Validate CI resolver prerequisites")
        conditions = validation["ansible.builtin.assert"]["that"]
        self.assertIn(
            "agent_sandbox_ci_resolver_workbook_repository"
            " != 'example-org/example-workbook'",
            conditions,
        )
        clone = _task(self.install_tasks, "Clone the CI resolver workbook as the dispatcher user")
        self.assertEqual(
            clone["ansible.builtin.git"]["repo"],
            "https://github.com/{{ agent_sandbox_ci_resolver_workbook_repository }}.git",
        )
        learn_service = (ROLE / "templates" / "ci-resolver-learn.service.j2").read_text()
        self.assertIn(
            "https://github.com/{{ agent_sandbox_ci_resolver_workbook_repository }}.git"
            " /run/ci-resolver-learn/workbook",
            learn_service,
        )
        self.assertIn(
            "--publish {{ agent_sandbox_ci_resolver_workbook_repository }}",
            learn_service,
        )

    def test_workbook_refresh_moves_a_shallow_checkout_to_the_newest_commit(self):
        commands = _workbook_refresh_arguments()
        self.assertEqual(len(commands), 2)

        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "workbook"
            clone = Path(temp_dir) / "checkout"
            source.mkdir()
            _git(source, "init", "--quiet", "-b", "main")
            (source / "a.md").write_text("one")
            _commit(source, "the first workbook entry")
            subprocess.run(
                ["git", "clone", "--quiet", "--depth", "1", f"file://{source}", str(clone)],
                capture_output=True,
                text=True,
                check=True,
            )
            (clone / "learned.md").write_text("learned while detached")
            (source / "a.md").write_text("two")
            (source / "learned.md").write_text("from main")
            _commit(source, "the newest workbook entry")

            for arguments in commands:
                with self.subTest(command=" ".join(arguments)):
                    result = _git(clone, *arguments)
                    self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((clone / "a.md").read_text(), "two")
            self.assertEqual((clone / "learned.md").read_text(), "from main")

    def test_ci_resolver_is_off_by_default_and_pinned(self):
        self.assertIs(self.defaults["agent_sandbox_ci_resolver_enabled"], False)
        self.assertIs(self.defaults["agent_sandbox_ci_resolver_shadow"], True)
        self.assertEqual(self.defaults["agent_sandbox_ci_resolver_app_id"], "4282473")
        self.assertEqual(self.defaults["agent_sandbox_ci_resolver_github_mount"], "github-admin")
        self.assertEqual(self.defaults["agent_sandbox_ci_resolver_permission_set"], "ci-resolver-dryvist")
        self.assertEqual(self.defaults["agent_sandbox_ci_resolver_approle_dir"], "/etc/ci-resolver/approle")
        self.assertEqual(self.defaults["agent_sandbox_ci_resolver_secret_path"], "secret/data/apps/ci-resolver")
        self.assertIn(
            "OPENBAO_APPROLE_CI_RESOLVER_ROLE_ID",
            self.defaults["agent_sandbox_ci_resolver_role_id"],
        )
        self.assertIn(
            "OPENBAO_APPROLE_CI_RESOLVER_SECRET_ID",
            self.defaults["agent_sandbox_ci_resolver_secret_id"],
        )
        self.assertEqual(
            self.defaults["agent_sandbox_ci_resolver_source_commit"],
            "{{ agent_sandbox_dispatch_source_commit }}",
        )
        self.assertRegex(self.defaults["agent_sandbox_dispatch_source_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(self.defaults["agent_sandbox_ci_resolver_source_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(self.install["when"], "agent_sandbox_ci_resolver_enabled | bool")

        cli = _task(self.install_tasks, "Install the shared bao-approle CLI")
        self.assertEqual(
            cli["ansible.builtin.include_role"]["name"],
            "dryvist.homelab.bao_approle_cli",
        )

        fetch = _task(self.install_tasks, "Fetch the pinned CI resolver source on the controller")
        self.assertEqual(
            fetch["ansible.builtin.get_url"]["checksum"],
            "sha256:{{ agent_sandbox_ci_resolver_source_sha256 }}",
        )
        source = _task(self.install_tasks, "Install the pinned CI resolver source")
        self.assertEqual(
            source["ansible.builtin.copy"]["dest"],
            "{{ agent_sandbox_ci_resolver_script }}",
        )
        self.assertEqual(
            (
                source["ansible.builtin.copy"]["owner"],
                source["ansible.builtin.copy"]["group"],
                source["ansible.builtin.copy"]["mode"],
            ),
            ("root", "root", "0755"),
        )

    def test_ci_resolver_delivers_its_own_approle_for_the_service_user(self):
        validation = _task(self.tasks, "Validate CI resolver prerequisites")
        conditions = validation["ansible.builtin.assert"]["that"]
        self.assertIn("agent_sandbox_ci_resolver_role_id is string", conditions)
        self.assertIn("agent_sandbox_ci_resolver_role_id | trim | length > 0", conditions)
        self.assertIn("agent_sandbox_ci_resolver_secret_id is string", conditions)
        self.assertIn("agent_sandbox_ci_resolver_secret_id | trim | length > 0", conditions)

        service_template = (ROLE / "templates" / "ci-resolver.service.j2").read_text()
        self.assertIn("User={{ agent_sandbox_dispatch_user }}", service_template)
        self.assertIn("Group={{ agent_sandbox_dispatch_user }}", service_template)

        directory = _task(
            self.install_tasks, "Create the CI resolver AppRole credential directory"
        )
        directory_settings = directory["ansible.builtin.file"]
        self.assertEqual(directory_settings["path"], "{{ agent_sandbox_ci_resolver_approle_dir }}")
        self.assertEqual(
            (directory_settings["owner"], directory_settings["group"], directory_settings["mode"]),
            ("root", "{{ agent_sandbox_dispatch_user }}", "0750"),
        )

        deliveries = {
            "Install the CI resolver AppRole role ID": (
                "{{ agent_sandbox_ci_resolver_approle_dir }}/role_id",
                "{{ agent_sandbox_ci_resolver_role_id }}",
            ),
            "Install the CI resolver AppRole secret ID": (
                "{{ agent_sandbox_ci_resolver_approle_dir }}/secret_id",
                "{{ agent_sandbox_ci_resolver_secret_id }}",
            ),
        }
        for task_name, (destination, content) in deliveries.items():
            with self.subTest(task=task_name):
                task = _task(self.install_tasks, task_name)
                settings = task["ansible.builtin.copy"]
                self.assertEqual((settings["dest"], settings["content"]), (destination, content))
                self.assertEqual(
                    (settings["owner"], settings["group"], settings["mode"]),
                    ("root", "{{ agent_sandbox_dispatch_user }}", "0440"),
                )
                self.assertIs(task["no_log"], True)

        cleanup = _task(self.tasks, "Remove CI resolver files and workbook checkout when disabled")
        self.assertIn("{{ agent_sandbox_ci_resolver_approle_dir }}", cleanup["loop"])

    def test_ci_resolver_helper_uses_permission_set_without_secret_lookup(self):
        helper = (ROLE / "templates" / "ci-resolver-secret.sh.j2").read_text()
        self.assertIn("bao-approle login", helper)
        self.assertIn("--role-id-file", helper)
        self.assertIn("--secret-id-file", helper)
        self.assertIn("bao-approle gh-token", helper)
        self.assertIn("bao-approle revoke-self", helper)
        self.assertNotIn("auth/approle/login", helper)
        self.assertIn("{{ agent_sandbox_ci_resolver_github_mount }}", helper)
        self.assertIn("{{ agent_sandbox_ci_resolver_permission_set }}", helper)
        self.assertNotIn("GITHUB_AGENTS_INSTALLATION_ID", helper)
        self.assertIn('"${BAO_ADDR%/}/v1/{{ agent_sandbox_ci_resolver_secret_path }}"', helper)

    def test_agent_sandbox_role_has_no_direct_approle_login(self):
        offenders = [
            path.relative_to(ROOT).as_posix()
            for path in ROLE.rglob("*")
            if path.is_file() and b"auth/approle/login" in path.read_bytes()
        ]
        self.assertEqual(offenders, [])

    def test_helper_and_environment_file_are_root_owned_with_required_modes(self):
        expected = {
            "Install the CI resolver secret helper": ("{{ agent_sandbox_ci_resolver_secret_helper }}", "0755"),
            "Install the CI resolver environment file": ("{{ agent_sandbox_ci_resolver_env_file }}", "0644"),
        }
        for task_name, (destination, mode) in expected.items():
            with self.subTest(task=task_name):
                task = _task(self.install_tasks, task_name)
                settings = task["ansible.builtin.template"]
                self.assertEqual(settings["dest"], destination)
                self.assertEqual(
                    (settings["owner"], settings["group"], settings["mode"]),
                    ("root", "root", mode),
                )

    def test_resolver_units_are_root_owned_and_disabled_units_are_removed(self):
        units = _task(self.install_tasks, "Install the CI resolver service and timers")
        settings = units["ansible.builtin.template"]
        self.assertEqual((settings["owner"], settings["group"], settings["mode"]), ("root", "root", "0644"))
        self.assertEqual(
            {item["dest"] for item in units["loop"]},
            {
                "ci-resolver.service",
                "ci-resolver-workbook.service",
                "ci-resolver-workbook.timer",
                "ci-resolver-learn.service",
                "ci-resolver-learn.timer",
            },
        )
        cleanup = _task(self.tasks, "Remove CI resolver files and workbook checkout when disabled")
        self.assertEqual(cleanup["when"], "not (agent_sandbox_ci_resolver_enabled | bool)")
        self.assertIn("/etc/systemd/system/ci-resolver.service", cleanup["loop"])
        self.assertIn("{{ agent_sandbox_ci_resolver_secret_helper }}", cleanup["loop"])


if __name__ == "__main__":
    unittest.main()
