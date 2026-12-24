"""The argument check of a role runs in every tagged run, also before facts are gathered."""

from pathlib import Path

import jinja2
import pytest
import yaml

DEFAULTS = Path(__file__).resolve().parents[1] / "roles/verdaccio_cache/defaults/main.yml"


def _render(facts):
    expression = yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))["verdaccio_cache_node_arch"]
    template = jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(expression)
    return template.render(ansible_facts=facts)


@pytest.mark.parametrize(
    ("facts", "arch"),
    [({}, "x64"), ({"architecture": "x86_64"}, "x64"), ({"architecture": "aarch64"}, "arm64")],
)
def test_node_arch_follows_the_fact_and_renders_without_facts(facts, arch):
    assert _render(facts) == arch


def test_an_unsupported_architecture_still_fails():
    with pytest.raises(jinja2.UndefinedError):
        _render({"architecture": "riscv64"})
