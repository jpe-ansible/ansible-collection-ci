"""Which tasks the loop may start without a person, and which changes always wait for the operator."""

import re

from task_item import label_titles, plain

REPO_LINE = re.compile(r"repo:\s*([\w.-]+/[\w.-]+)")
# Words of the changes that only the operator may start. A word can also stand in a harmless sentence, so a hit stops the
# start without a person and nothing more; the planner, which reads the sentence, sends a task to the operator.
EXCLUDED = {
    "delete": r"\b(?:delet|destroy|drop|eras|prun|purg|remov|truncat|wip[ei])\w*\W+(?:[\w-]+\W+){0,4}?"
    r"(?:backup|bucket|container|data|database|dataset|disk|guest|histor|index|log|lxc|partition|pool|record|snapshot|table|vm|volume|zvol)"
    r"(?:s|es|y|ies)?\b|\bretention\b",
    "firewall": r"\b(?:firewall\w*|iptables|nftables|port[- ]forward\w*|security[- ]groups?)\b",
    "access": r"\b(?:passwords?|passwd|passphrases?|credentials?|secrets?|permissions?|sudoers|approles?|acls?|rbac|grants?"
    r"|(?:api|ssh|private|access)[- ]keys?|(?:access|api|auth|bearer|refresh)[- ]tokens?)\b"
    r"|\b(?:access|bao|iam|openbao|vault)[- ]polic(?:y|ies)\b"
    r"|\b(?:extend|loosen|relax|widen)\w*\W+(?:[\w-]+\W+){0,4}?polic(?:y|ies)\b",
    "major": r"\bmajor[- ](?:release|update|upgrade|version)s?\b|\bbreaking change",
}
SIMPLE_SIZES = {"size:1", "size:2", "size:3"}
NOT_SIMPLE = {"needs:split", "needs:info", "operator:step", "check:stale", "check:duplicate", "from:untrusted", "coding:no", "epic"}


def excluded_kind(text: str) -> str:
    """Return the first kind of change whose words stand in the text, or nothing."""
    return next((kind for kind, words in EXCLUDED.items() if re.search(words, plain(text), re.IGNORECASE)), "")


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
