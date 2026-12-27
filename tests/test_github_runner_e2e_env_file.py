# Copyright (c) 2026 JacobPEvans
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""The e2e environment file is emptied only when no path is declared for it."""

import jinja2
import pytest
import yaml

from check_mode_support import REPO


@pytest.mark.parametrize(("path", "forced"), [("", "True"), ("apps/example", "False")])
def test_a_rendered_file_is_kept_while_a_path_is_declared(path, forced):
    tasks = yaml.safe_load((REPO / "roles/github_runner/tasks/main.yml").read_text(encoding="utf-8"))
    task = next(t for t in tasks if t["name"].startswith("Ensure the e2e environment file exists"))
    force = task["ansible.builtin.copy"]["force"]
    assert jinja2.Template(force).render(github_runner_e2e_secret_path=path) == forced
