"""Review runner slots register only their own labels; pooled and heavy slots keep self-hosted."""

from pathlib import Path

import yaml

from app_agent_helpers import _render


ROLE = Path(__file__).resolve().parents[1] / "roles" / "github_runner"
ENV = (ROLE / "templates" / "runner.env.j2").read_text(encoding="utf-8")
AGENT = (ROLE / "templates" / "openbao-agent.hcl.j2").read_text(encoding="utf-8")
DEFAULTS = {
    name: value
    for path in sorted((ROLE / "defaults" / "main").glob("*.yml"))
    for name, value in yaml.safe_load(path.read_text(encoding="utf-8")).items()
}
MAIN_TASKS = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text(encoding="utf-8"))


def _env(slot, review_slots, **extra):
    rendered = _render(ENV, {**DEFAULTS, "ansible_managed": "test fixture", "github_runner_org": "example",
                             "github_runner_bao_addr": "https://bao.example.invalid",
                             "github_runner_slot": slot, "github_runner_review_slots": review_slots, **extra})
    return [line for line in rendered.splitlines() if line and not line.startswith("#")]


def test_main_pool_defaults_to_the_organization_registration_environment():
    lines = _env(1, 0)
    assert "RUNNER_SCOPE=org" in lines
    assert "ORG_NAME=example" in lines


def test_main_pool_uses_enterprise_registration_environment_when_configured():
    lines = _env(1, 0, github_runner_enterprise_name="example-enterprise")
    assert "RUNNER_SCOPE=ent" in lines
    assert "ENTERPRISE_NAME=example-enterprise" in lines
    assert not any(line.startswith("ORG_NAME=") for line in lines)


def test_only_main_pool_jobs_get_the_service_domain():
    assert "PROXMOX_SUBDOMAIN=apps.example.invalid" in _env(1, 0, github_runner_subdomain="apps.example.invalid")
    for extra in ({}, {"github_runner_subdomain": "apps.example.invalid", "github_runner_heavy_slot": 1},
                  {"github_runner_subdomain": "apps.example.invalid", "github_runner_pool": {"kind": "ci"}}):
        assert not any(line.startswith("PROXMOX_SUBDOMAIN") for line in _env(1, 0, **extra))


def test_per_organization_pool_keeps_organization_registration_when_enterprise_is_configured():
    lines = _env(1, 0, github_runner_enterprise_name="example-enterprise",
                 github_runner_pool={"kind": "general", "org": "example"})
    assert "RUNNER_SCOPE=org" in lines
    assert "ORG_NAME=example" in lines
    assert not any(line.startswith("ENTERPRISE_NAME=") for line in lines)


def test_enterprise_registration_requires_an_enterprise_token_path():
    conditions = MAIN_TASKS[0]["ansible.builtin.assert"]["that"]
    token_path_condition = next(condition for condition in conditions
                                if "github_runner_enterprise_token_path" in condition)
    missing_path = _render("{{ " + token_path_condition + " }}",
                           {**DEFAULTS, "github_runner_enterprise_name": "example-enterprise"})
    configured_path = _render("{{ " + token_path_condition + " }}",
                              {**DEFAULTS, "github_runner_enterprise_name": "example-enterprise",
                               "github_runner_enterprise_token_path": "example/enterprise-token"})
    assert missing_path is False
    assert configured_path is True


def test_the_empty_openbao_defaults_stop_the_run():
    conditions = MAIN_TASKS[0]["ansible.builtin.assert"]["that"]

    def passes(name, value):
        condition = next(c for c in conditions if name in c)
        return _render("{{ " + condition + " }}", {**DEFAULTS, name: value})

    for name in ("github_runner_openbao_role_id", "github_runner_openbao_secret_id",
                 "github_runner_bao_addr", "github_runner_openbao_version", "github_runner_token_path"):
        assert passes(name, DEFAULTS[name]) is False, name
    for address in ("https://openbao.example.test", "https://openbao.example.test:8200/"):
        assert passes("github_runner_bao_addr", address) is True
    assert passes("github_runner_bao_addr", "https://openbao.") is False


def test_openbao_agent_separates_static_and_arc_enterprise_tokens():
    variables = {**DEFAULTS, "ansible_managed": "test fixture",
                 "github_runner_bao_addr": "https://bao.example.invalid",
                 "github_runner_approle_dir": "/etc/github-runner/approle",
                 "github_runner_token_path": "example/org-token",
                 "github_runner_token_env_file": "/etc/github-runner/access-token.env",
                 "github_runner_kv_mount": "secret",
                 "github_runner_e2e_env_file": "/etc/github-runner/e2e.env"}
    arc_variables = {**variables,
                     "github_runner_enterprise_name": "",
                     "github_runner_enterprise_token_path": "example/enterprise-token",
                     "github_runner_enterprise_token_field": "EXAMPLE_FIELD",
                     "github_runner_arc_enabled": True,
                     "github_runner_arc_enterprise_name": "example-enterprise"}
    arc_rendered = _render(AGENT, arc_variables)
    token_templates = [block for block in arc_rendered.split("template {")[1:]
                       if "ACCESS_TOKEN=" in block]
    static_template = next(block for block in token_templates
                           if 'destination          = "/etc/github-runner/access-token.env"' in block)
    arc_template = next(block for block in token_templates
                        if 'destination          = "/etc/github-runner/arc-access-token.env"' in block)
    assert len(token_templates) == 2
    assert 'secret \\"example/org-token\\"' in static_template
    assert "{{ .Data.token }}" in static_template
    assert 'secret \\"example/enterprise-token\\"' in arc_template
    assert "{{ .Data.data.EXAMPLE_FIELD }}" in arc_template

    disabled_rendered = _render(
        AGENT, {**arc_variables, "github_runner_arc_enabled": False})
    disabled_token_templates = [block for block in disabled_rendered.split("template {")[1:]
                                if "ACCESS_TOKEN=" in block]
    assert len(disabled_token_templates) == 1
    assert 'secret \\"example/org-token\\"' in disabled_token_templates[0]
    assert "/etc/github-runner/arc-access-token.env" not in disabled_rendered
    assert 'secret \\"example/enterprise-token\\"' not in disabled_rendered


def test_review_slots_register_review_without_default_labels_or_self_hosted():
    assert {"NO_DEFAULT_LABELS=true", "LABELS=Linux,X64,review"} <= set(_env(1, 2))
    assert {"NO_DEFAULT_LABELS=true", "LABELS=Linux,X64,review,gpu"} <= set(
        _env(2, 2, github_runner_labels_extra="gpu"))


def test_pooled_and_heavy_slots_keep_their_labels_and_default_labels():
    pooled = _env(3, 2)
    assert "LABELS=self-hosted,Linux,X64,proxmox" in pooled
    heavy = _env(1, 0, github_runner_labels_pool="heavy")
    assert "LABELS=self-hosted,Linux,X64,heavy" in heavy
    assert not any(line.startswith("NO_DEFAULT_LABELS") for line in pooled + heavy)
