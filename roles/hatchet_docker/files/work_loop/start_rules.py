"""Which tasks are simple enough for the loop to start without a person."""

import re

from task_item import label_titles, plain

REPO_LINE = re.compile(r"repo:\s*([\w.-]+/[\w.-]+)")
SIMPLE_SIZES = {"size:1", "size:2", "size:3"}
NOT_SIMPLE = {"needs:split", "needs:info", "operator:step", "check:stale", "check:duplicate", "from:untrusted", "coding:no", "epic"}


def has_check(lines: list[str], name: str) -> bool:
    """Return whether the named check stands in words: on its own line, or on the next one when that is no heading."""
    for line, below in zip(lines, [*lines[1:], ""]):
        if found := re.match(rf"\W*{name}[- ]check\b\W*(.*)", line, re.IGNORECASE):
            text = found[1] or ("" if re.match(r"\W*[\w -]+:(?:\s|$)", below) else below)
            if len(re.findall(r"\w+", text)) >= 3 and "not proven live" not in text.lower():
                return True
    return False


def is_simple(task: dict, repo: str) -> bool:
    """Return whether a task may start without a person: small, only this repository, and both its checks in its text."""
    labels, text = set(label_titles(task)), plain(task.get("description"))
    sizes = {title for title in labels if title.startswith("size:")}
    lines = [line for line in text.splitlines() if line.strip()]
    return (
        len(sizes) == 1 and sizes <= SIMPLE_SIZES and not labels & NOT_SIMPLE
        and set(REPO_LINE.findall(text)) == {repo}
        and has_check(lines, "done") and has_check(lines, "live")
    )
