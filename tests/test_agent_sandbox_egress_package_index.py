"""Check agent-sandbox egress and optional cached Python package index."""

from pathlib import Path
import shlex
import unittest

from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template
import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "agent_sandbox"
# Fixture of the deploying repository's inventory/group_vars/all/package_caches.yml.
DEFAULTS = {
    "package_cache_registry": (
        "{{ (groups['registry_group'] | sort | first) ~ '.' ~ tofu_data.domain ~ ':'\n"
        "   ~ hostvars.get('localhost', {}).get('tofu_data', {}).get('constants', {})\n"
        "     .get('service_ports', {}).get('registry', 5000)\n"
        "     if groups['registry_group'] | default([]) | length > 0 else '' }}"
    ),
    "package_cache_pypi_url": (
        "{{ (tofu_data | default({})).get('cache_proxy_urls', {}).get('pypi_cache', [])\n"
        "   | first | default('', true) }}"
    ),
    "package_cache_pypi_index_url": (
        "{{ (package_cache_pypi_url | regex_replace('/+$', '') ~ '/root/pypi/+simple/')\n"
        "     if package_cache_pypi_url else '' }}"
    ),
}
for defaults_file in sorted((ROLE / "defaults" / "main").glob("*.yml")):
    DEFAULTS.update(
        yaml.safe_load(defaults_file.read_text(encoding="utf-8")) or {}
    )


def render_text(value: str, variables: dict) -> str:
    templar = Templar(loader=DataLoader())
    templar.available_variables = variables
    return templar.template(trust_as_template(value))


def render(path: Path, variables: dict) -> str:
    return render_text(path.read_text(encoding="utf-8"), variables)


def rendered_allowlist(pypi_cache_url: str = "") -> set[str]:
    text = render(
        ROLE / "templates" / "allowed-domains.txt.j2",
        {
            "ansible_managed": "fixture",
            "agent_sandbox_dispatch_bao_addr": "https://openbao.example.invalid",
            "agent_sandbox_egress_domains": DEFAULTS["agent_sandbox_egress_domains"],
            "agent_sandbox_extra_egress_domains": [],
            "agent_sandbox_pypi_cache_url": pypi_cache_url,
            "agent_sandbox_router_host": "router.example.invalid",
        },
    )
    return {
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


def rendered_dispatch_profile(tofu_data: dict, **overrides) -> str:
    variables = dict(DEFAULTS)
    variables.update(
        {
            "_agent_sandbox_image_entrypoint": {
                "stdout": "/nix/store/fixture/bin/agent-entrypoint"
            },
            "agent_sandbox_dispatch_repo_allowlist": ["example-org"],
            "agent_sandbox_git_mirror_url": "https://mirror.example.invalid/public",
            "agent_sandbox_opencode_context_tokens": 4096,
            "ingress_domain": "example.invalid",
            "tofu_data": tofu_data,
        }
    )
    variables.update(overrides)
    for name in (
        "package_cache_pypi_url",
        "package_cache_pypi_index_url",
        "agent_sandbox_pypi_cache_url",
        "agent_sandbox_package_index_url",
    ):
        variables[name] = render_text(variables[name], variables)
    return render(ROLE / "templates" / "agent-dispatch-profile.sh.j2", variables)


class AgentSandboxEgressAndPackageIndex(unittest.TestCase):
    def test_github_archive_and_release_hosts_are_allowlisted(self):
        domains = rendered_allowlist()

        archive_host = ".".join(("codeload", "github", "com"))
        release_host = ".".join(("release-assets", "githubusercontent", "com"))
        self.assertIn(archive_host, domains)
        self.assertIn(release_host, domains)

    def test_public_pypi_hosts_remain_outside_the_allowlist(self):
        domains = rendered_allowlist()

        public_pypi_host = ".".join(("pypi", "org"))
        public_files_host = ".".join(("files", "pythonhosted", "org"))
        self.assertNotIn(public_pypi_host, domains)
        self.assertNotIn(public_files_host, domains)

    def test_the_package_cache_host_is_allowlisted(self):
        domains = rendered_allowlist("http://pypi-cache.example.invalid:3141/")

        self.assertIn("pypi-cache.example.invalid", domains)

    def test_no_cache_host_is_added_without_a_cache_url(self):
        self.assertEqual(rendered_allowlist(), rendered_allowlist(""))
        self.assertNotIn("pypi-cache.example.invalid", rendered_allowlist())

    def test_dispatch_profile_exports_the_first_cached_simple_index(self):
        cache_url = "https://pypi-cache.example.invalid:3141///"
        expected_index = "https://pypi-cache.example.invalid:3141/root/pypi/+simple/"
        profile = rendered_dispatch_profile(
            {"cache_proxy_urls": {"pypi_cache": [cache_url, "https://secondary.example.invalid"]}}
        )

        self.assertIn(
            f"export AGENT_PACKAGE_INDEX_URL={shlex.quote(expected_index)}", profile
        )

    def test_dispatch_profile_omits_package_index_without_a_cache_url(self):
        profile = rendered_dispatch_profile({})

        self.assertNotIn("AGENT_PACKAGE_INDEX_URL=", profile)

    def test_dispatch_profile_exports_the_private_repository_allowlist(self):
        profile = rendered_dispatch_profile(
            {},
            agent_sandbox_dispatch_private_repo_allowlist=["example-org/one", "example-org/two"],
        )

        self.assertIn(
            "export AGENT_PRIVATE_REPO_ALLOWLIST=example-org/one,example-org/two", profile
        )

    def test_dispatch_profile_omits_an_empty_private_repository_allowlist(self):
        profile = rendered_dispatch_profile({}, agent_sandbox_dispatch_private_repo_allowlist=[])

        self.assertNotIn("AGENT_PRIVATE_REPO_ALLOWLIST=", profile)


if __name__ == "__main__":
    unittest.main()
