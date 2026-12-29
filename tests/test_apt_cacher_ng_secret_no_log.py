"""Secret-bearing templates run with Ansible's output suppression enabled."""

from pathlib import Path
import re

from jinja2 import Environment, FileSystemLoader
import yaml

ROLE = Path(__file__).resolve().parent.parent / "roles" / "apt_cacher_ng"
SECRET = "secret-diff-sentinel"
TEMPLATES = {"acng.conf.j2", "security.conf.j2"}


def test_admin_credentials_are_hidden_from_template_diffs():
    tasks = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
    template_tasks = [
        task
        for task in tasks
        if task.get("ansible.builtin.template", {}).get("src") in TEMPLATES
    ]
    defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())
    values = {
        **defaults,
        "apt_cacher_ng_admin_enabled": True,
        "apt_cacher_ng_admin_password": SECRET,
    }
    environment = Environment(loader=FileSystemLoader(ROLE / "templates"))
    environment.filters["mandatory"] = lambda value, _message: value
    environment.filters["regex_escape"] = re.escape

    assert {task["ansible.builtin.template"]["src"] for task in template_tasks} == TEMPLATES
    for task in template_tasks:
        template = environment.get_template(task["ansible.builtin.template"]["src"])
        assert SECRET in template.render(values)
        assert task.get("no_log") is True
