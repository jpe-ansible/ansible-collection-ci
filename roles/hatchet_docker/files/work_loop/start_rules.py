"""Which tasks the loop may start without a person, and which changes always wait for the operator."""

import re
from html import unescape

from task_item import label_titles

# A change of one of these kinds waits for the operator, whatever its size. The planner names a kind too; either is enough.
EXCLUDED = {
    "delete": r"\b(?:delet|destroy|drop|eras|prun|purg|remov|truncat|wip)\w*\W+(?:[\w-]+\W+){0,4}?"
    r"(?:backup|bucket|data|database|dataset|histor|index|record|snapshot|table|volume)(?:s|es|y|ies)?\b",
    "firewall": r"\b(?:firewall\w*|iptables|nftables|port[- ]forward\w*|security[- ]groups?)\b",
    "access": r"\b(?:passwords?|passwd|passphrases?|credentials?|permissions?|sudoers|approles?|acls?|(?:api|ssh|private)[- ]keys?)\b",
    "major": r"\bmajor[- ](?:release|update|upgrade|version)s?\b|\bbreaking change",
}
SIMPLE_SIZES = {"size:1", "size:2", "size:3"}
NOT_SIMPLE = {"needs:split", "needs:info", "operator:step", "check:stale", "check:duplicate", "from:untrusted", "coding:no", "epic"}


def excluded_kind(text: str) -> str:
    """Return the first kind of change in the text that only the operator may start, or nothing."""
    return next((kind for kind, words in EXCLUDED.items() if re.search(words, text, re.IGNORECASE)), "")


def is_simple(task: dict) -> bool:
    """Return whether a task may start without a person: small, one repository, and both its checks in its text."""
    labels, text = set(label_titles(task)), unescape(re.sub(r"<[^>]+>", " ", task.get("description") or ""))
    sizes = {title for title in labels if title.startswith("size:")}
    return (
        len(sizes) == 1 and sizes <= SIMPLE_SIZES and not labels & NOT_SIMPLE
        and len(set(re.findall(r"repo:\s*([\w.-]+/[\w.-]+)", text))) == 1
        and all(re.search(rf"\b{check}[- ]check\b\W*\w", text, re.IGNORECASE) for check in ("done", "live"))
    )
