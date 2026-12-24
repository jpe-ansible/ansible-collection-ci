"""Shared loaders for the app-agent identity and publisher tests."""

from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROOT = Path(__file__).resolve().parents[1]

_INCLUDE_DEPTH = 3


def _yaml(relative_path: str, _depth: int = 0):
    tasks = yaml.safe_load((ROOT / relative_path).read_text(encoding="utf-8"))
    if _depth < 10 and isinstance(tasks, list):
        tasks = _resolve_imports(tasks, relative_path, _depth)
    return tasks


def _resolve_imports(tasks, relative_path: str, depth: int):
    i = 0
    while i < len(tasks):
        task = tasks[i]
        if "ansible.builtin.import_tasks" in task:
            imported = task.pop("ansible.builtin.import_tasks")
            parent = (ROOT / relative_path).parent
            tasks[i] = _yaml(str(parent / imported), depth + 1)
            i += 1
            continue
        for branch in ("block", "rescue", "always"):
            if branch in task:
                task[branch] = _resolve_imports(task[branch], relative_path, depth)
        i += 1
    return tasks


def _vikunja_defaults():
    merged = {}
    for path in sorted((ROOT / "roles/vikunja/defaults/main").glob("*.yml")):
        merged.update(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    return merged


def _render(value, variables: dict):
    templar = Templar(loader=DataLoader())
    templar.available_variables = variables
    return templar.template(trust_as_template(value))


def _task_tree(tasks: list[dict], relative_path: str | None = None, depth: int = 0):
    for task in tasks or []:
        if isinstance(task, list):
            yield from _task_tree(task, relative_path, depth)
            continue
        yield task
        for branch in ("block", "rescue", "always"):
            yield from _task_tree(task.get(branch, []), relative_path, depth)
        included = task.get("ansible.builtin.include_tasks")
        if isinstance(included, str) and relative_path and depth < _INCLUDE_DEPTH:
            path = (ROOT / relative_path).parent / included
            yield from _task_tree(_yaml(str(path)), str(path), depth + 1)


def _uri_tasks(path):
    return [task for task in _task_tree(_yaml(str(path))) if "ansible.builtin.uri" in task]


def _when_text(task):
    when = task.get("when", "")
    if isinstance(when, list):
        return " ".join(str(clause) for clause in when)
    return str(when)


def _login(agent, caller):
    return {
        "app": "vikunja",
        "agent": agent,
        "caller": caller,
        "tier": f"vikunja-{agent}",
        "credential": "password",
        "login_path": f"vikunja-{agent}-login",
        "secret_field": f"vikunja_agent_{agent}_password",
        "token_field": f"VIKUNJA_AGENT_{agent.upper()}_TOKEN",
    }


def _task(tasks: list[dict], name: str, relative_path: str | None = None) -> dict:
    return next(
        task
        for task in _task_tree(tasks, relative_path)
        if task.get("name") == name
    )
