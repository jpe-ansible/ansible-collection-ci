"""Vikunja reads and writes of the work loop, and one fan-out item: ask the model about one task, fill its empty fields."""

import os
import re
from datetime import UTC, datetime
from functools import lru_cache
from html import unescape
from itertools import count
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urlencode

from router_io import decide, http_json

PAGE = 50
EMPTY = (None, "", 0, [], "0001-01-01T00:00:00Z")


def api(path: str, body: dict | None = None, method: str | None = None) -> Any:
    """Call the Vikunja REST API with the work loop's token."""
    base = os.environ["VIKUNJA_URL"].rstrip("/") + "/api/"
    return http_json(base + path, os.environ["WORK_LOOP_VIKUNJA_TOKEN"], body, method)


def find(text: str, limit: int = 500, nulls: bool = False) -> list[dict]:
    """Return up to `limit` tasks that match a Vikunja filter, newest first. `{title}` in it stands for that label's id.

    A task whose title or description matches WORK_LOOP_SKIP_TOPICS is left out: those belong to a person.
    """
    skip = re.compile(os.environ["WORK_LOOP_SKIP_TOPICS"], re.IGNORECASE)
    wanted = re.sub(r"\{([^}]+)\}", lambda match: str(label_id(match[1])), text)
    query = {"filter": wanted, "filter_include_nulls": str(nulls).lower(), "sort_by": "id", "order_by": "desc"}
    tasks: list[dict] = []
    for page in count(1):
        batch = api(f"v1/tasks?{urlencode({**query, 'page': page, 'per_page': PAGE})}") or []
        tasks += [task for task in batch if not skip.search(f"{task['title']} {task.get('description') or ''}")]
        if len(batch) < PAGE or len(tasks) >= limit:
            return tasks[:limit]


def list_ids(entry: dict, limit: int) -> list[int]:
    """Return the ids of up to `limit` tasks that match the entry's filter."""
    return [task["id"] for task in find(entry["filter"], limit, entry.get("include_nulls", False))]


def read_tasks(ids: list[int]) -> list[dict]:
    """Return every field of each task."""
    return [api(f"v1/tasks/{task_id}") for task_id in ids]


@lru_cache
def label_id(title: str) -> int:
    """Return a label's id. A label this account cannot see is an error, never a reason to create one."""
    ids = {label["title"]: label["id"] for label in api(f"v1/labels?s={quote(title)}") or []}
    if title not in ids:
        raise LookupError(f"label {title!r} does not exist or is not visible to this account")
    return ids[title]


@lru_cache
def project_title(project_id: int) -> str:
    return api(f"v1/projects/{project_id}")["title"]


def label_titles(task: dict) -> list[str]:
    return sorted(label["title"] for label in task.get("labels") or [])


def plain(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def notes(task_id: int) -> list[dict]:
    """Return a task's latest comments, newest first, each as its plain text and time."""
    found = api(f"v1/tasks/{task_id}/comments?order_by=desc&per_page={PAGE}") or []
    return [{"text": plain(note["comment"]), "created": note["created"]} for note in found]


def patch(task_id: int, values: dict) -> None:
    """Merge the values into the stored task; every other update blanks the fields it is not sent."""
    try:
        api(f"v2/tasks/{task_id}", values, "PATCH")
    except HTTPError as error:
        if error.code != 304:  # 304: the task already holds these values.
            raise


def change(task_id: int, add=(), remove=(), values: dict | None = None, comment: str = "") -> None:
    """Write fields, then labels, then the comment: a failed write leaves the old labels, and a comment finds the finished task."""
    if values:
        patch(task_id, values)
    present = label_titles(api(f"v1/tasks/{task_id}"))
    for title in set(add) - set(present):
        api(f"v1/tasks/{task_id}/labels", {"label_id": label_id(title)}, "PUT")
    for title in set(remove) & set(present):
        api(f"v1/tasks/{task_id}/labels/{label_id(title)}", method="DELETE")
    if comment:
        api(f"v1/tasks/{task_id}/comments", {"comment": comment}, "PUT")


def view(entry: dict, task: dict) -> dict:
    """Return the task fields the model sees, with names for the project and labels, and today's date last."""
    named = {**task, "project": project_title(task["project_id"]), "labels": label_titles(task)}
    return {**{name: named.get(name) for name in entry["show"]}, "today": f"{datetime.now(UTC):%Y-%m-%d}"}


def answered_labels(entry: dict, answer: dict) -> set[str]:
    """Collect the label titles from the answer keys the entry names; a key holds one title or a list."""
    titles: set[str] = set()
    for key in entry.get("add_labels", []):
        titles.update([answer[key]] if isinstance(answer[key], str) else answer[key])
    return titles


def ask(entry: dict, data: dict) -> dict:
    """Ask the entry's question, and its second one if it has any: only a value that both give is kept."""
    answer = decide(entry, data)
    check = entry.get("check")
    if not check:
        return answer
    facts = decide({"name": f"{entry['name']}-check", **check}, data)
    value = next((value for fact, value in check["values"].items() if facts[fact]["answer"]), check["otherwise"])
    kept = {} if value == answer[check["field"]] else {
        check["field"]: None, **dict.fromkeys(entry["add_labels"], check["label"]), "first": answer
    }
    return {**answer, **kept, "facts": facts}


def run_item(entry: dict, task_id: int, dry_run: bool = False) -> dict:
    """Fill the entry's empty fields and add its labels on one task; return the answer and the values written."""
    task = api(f"v1/tasks/{task_id}")
    if entry["fill"] and not dry_run and not any(task.get(name) in EMPTY for name in entry["fill"]):
        return {"id": task_id, "wrote": {}}
    answer = ask(entry, view(entry, task))
    if dry_run:
        return {"id": task_id, "wrote": {}, "answer": answer}
    # The model call takes seconds, so the task is read again: a value someone set meanwhile stays.
    current = api(f"v1/tasks/{task_id}")
    values = {
        name: answer[name] for name in entry["fill"] if current.get(name) in EMPTY and answer.get(name) not in EMPTY
    }
    wrote: dict[str, Any] = dict(values)
    present, answered = set(label_titles(current)), answered_labels(entry, answer)
    new_labels = {title: label_id(title) for title in sorted(answered - present)}
    # Labels go first: the filled field takes the task out of the entry's filter, so it is the last write.
    for number in new_labels.values():
        api(f"v1/tasks/{task_id}/labels", {"label_id": number}, "PUT")
    if answered:
        # A retry reports the labels its first attempt added, so the run can account for them.
        wrote["labels"] = sorted(present | answered)
    if values:
        patch(task_id, values)
    return {"id": task_id, "wrote": wrote, "answer": answer}


def comparable(task: dict) -> dict:
    """Return the task without its update time and without the copies of other tasks and labels inside it."""
    related = {kind: sorted(other["id"] for other in tasks) for kind, tasks in (task.get("related_tasks") or {}).items()}
    return {**task, "updated": None, "labels": label_titles(task), "related_tasks": related}


def compare(before: list[dict], after: list[dict], wrote: dict[int, dict]) -> tuple[dict, dict]:
    """Return every changed field with both values, and the differences from what the items report they wrote."""
    changed, unexpected = {}, {}
    for old, new in zip(map(comparable, before), map(comparable, after), strict=True):
        expected = {**old, **wrote.get(old["id"], {})}
        names = sorted(old.keys() | new.keys())
        diff = {name: [old.get(name), new.get(name)] for name in names if old.get(name) != new.get(name)}
        wrong = {name: [expected.get(name), new.get(name)] for name in names if expected.get(name) != new.get(name)}
        if diff:
            changed[str(old["id"])] = diff
        if wrong:
            unexpected[str(old["id"])] = wrong
    return changed, unexpected
