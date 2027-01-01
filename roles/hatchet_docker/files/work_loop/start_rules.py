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
# The same kinds as they look in a changed line or a file path. Here an underscore separates words, as a space does.
IN_CODE = {
    "delete": r"\bstate\W+absent\b|\brm\s+-\w*[rf]|\bdelete\s+from\b|\bforce destroy\b|\bprevent destroy\b|\b(?:max|keep)\W+(?:age|days)\b",
    "firewall": r"\b(?:allow|deny)\W+(?:cidr|from|ports?)\b|\b(?:egress|ingress)\W+rules?\b",
    "access": r"\bcapabilities\b|\bprivileged\b|\bsudo\b|\bbecome\b|\b(?:token )?polic(?:y|ies)\b|\.hcl\b",
    "major": r"\brelease-as\b",
}
VERSION = re.compile(r"\bv?(\d+)\.\d+(?:\.\d+)?\b")
SIMPLE_SIZES = {"size:1", "size:2", "size:3"}
NOT_SIMPLE = {"needs:split", "needs:info", "operator:step", "check:stale", "check:duplicate", "from:untrusted", "coding:no", "epic"}


def excluded_kind(text: str) -> str:
    """Return the first kind of change whose words stand in the text, or nothing."""
    return next((kind for kind, words in EXCLUDED.items() if re.search(words, plain(text), re.IGNORECASE)), "")


def excluded_change(diff: str) -> str:
    """Return the first kind of change that the paths or the changed lines of a diff show, or nothing."""
    changed = [line for line in diff.splitlines() if line[:1] in ("+", "-")]
    paths = [line for line in diff.splitlines() if line.startswith("diff --git ")]  # also of a renamed or a binary file
    text = "\n".join([*paths, *changed]).replace("_", " ")
    for kind, words in EXCLUDED.items():
        if re.search(f"{words}|{IN_CODE[kind]}", text, re.IGNORECASE):
            return kind
    majors = {sign: {} for sign in "+-"}
    for line in changed:  # a line that differs only in its version is a bump
        for version in VERSION.finditer(line):
            majors[line[0]][VERSION.sub("", line[1:])] = int(version[1])
    return "major" if any(new > majors["-"].get(rest, new) for rest, new in majors["+"].items()) else ""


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
