"""OpenHands skeleton contract: a role that loads its router key from
a root-only runtime credential file."""

from pathlib import Path
import unittest

import yaml

from app_agent_helpers import _task


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "openhands"
# Verbatim inventory/group_vars/openhands_host.yml from the deploying
# repository, kept as a fixture so the bao lookup check below still covers it.
_GROUP_VARS_TEXT = """\
---
# ZCode Web stays off for this group; the dispatcher and ci-resolver keep their
# false role defaults.
agent_sandbox_zcode_web_enabled: false

# Domains this group adds to the proxy allowlist.
agent_sandbox_extra_egress_domains:
  - "llm.{{ ingress_domain }}"
  - "{{ hostvars.get('localhost', {}).get('tofu_data', {}).get('cache_proxy_urls', {}).get('npm_cache', [])
       | first | default('', true) | urlsplit('hostname') }}"
  - "{{ hostvars.get('localhost', {}).get('tofu_data', {}).get('cache_proxy_urls', {}).get('pypi_cache', [])
       | first | default('', true) | urlsplit('hostname') }}"

# Launcher key agent. The AppRole secret-zero and the store address come from
# the same sources the GitHub runner uses. The role reads only these
# openhands_* names, never the platform variables directly.
openhands_approle_role_id: >-
  {{ (hostvars['localhost'].openbao_platform_env_doc | default({}))
     ['OPENBAO_APPROLE_OPENHANDS_ROLE_ID'] | default('', true) }}
openhands_approle_secret_id: >-
  {{ (hostvars['localhost'].openbao_platform_env_doc | default({}))
     ['OPENBAO_APPROLE_OPENHANDS_SECRET_ID'] | default('', true) }}
openhands_store_subdomain: "{{ lookup('env', 'PROXMOX_SUBDOMAIN') }}"
openhands_store_addr: "https://openbao.{{ openhands_store_subdomain }}"
# The same release pin the GitHub runner and the git mirror use.
openhands_store_version: "{{ openbao_client_version }}"
# The release asset comes through the site's raw cache, which mirrors GitHub
# releases, so this host never fetches from a public source.
openhands_store_deb_url: >-
  {{ openhands_raw_cache_url.rstrip('/') }}/github_releases/openbao/openbao/releases/download/v{{
  openhands_store_version }}/openbao_{{ openhands_store_version }}_linux_amd64.deb

# Canvas automations: the CI-fix event automations (created disabled) and the
# scheduled automations in openhands_scheduled_automations. Owners are the
# public organizations the automations may act on; both profiles route to the
# medium capability, the one the OpenHands router key allows.
openhands_ci_fix_enabled: true
openhands_ci_fix_profiles_create: true
# The CI-fix event automations stay out; CI fixes run as GitHub Actions callers.
openhands_ci_fix_event_automations_enabled: false
openhands_ci_fix_config: >-
  {"owners": ["JacobPEvans", "JacobPEvans-ai", "dryvist", "jpe-ansible", "jpe-nix", "jpe-cribl", "jpe-splunk",
  "jpe-ai-agents"], "profile_public": "ci-public", "profile_private": "ci-private",
  "route_public": "medium", "route_private": "medium"}

# A lookup that gets no answer ends after about a second instead of Docker's
# default retries, so a conversation container starts inside the agent
# server's 60 s launch window.
docker_engine_dns_opts:
  - timeout:1
  - attempts:1

# Conversation containers sit on the default bridge, whose only way out is the
# sandbox proxy published on docker0, so the router call goes through it.
# shortcut: 3128 repeats agent_sandbox_proxy_port's role default; move it to a shared var if either changes.
openhands_conversation_proxy_url: >-
  http://{{ ansible_facts['docker0']['ipv4']['address'] }}:{{ agent_sandbox_proxy_port | default(3128) }}

# Vikunja task to pull request: tasks labelled openhands in the agent project
# open one ready pull request in an allowlisted repository.
openhands_vikunja_task_enabled: true
# Comma-separated owner/repository list, kept in the platform env document.
openhands_vikunja_task_repo_allowlist: "{{ lookup('ansible.builtin.env', 'OPENHANDS_VIKUNJA_TASK_REPO_ALLOWLIST') }}"
"""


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
        group_vars = _GROUP_VARS_TEXT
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
