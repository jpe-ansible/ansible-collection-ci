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
# The same kinds as they look in code. Here an underscore separates words, as a space does.
IN_CODE = {
    "delete": r"\bstate\W+absent\b|\brm\s+-\w*[rf]|\bdelete\s+from\b|\bforce destroy\b|\bprevent destroy\b|\b(?:max|keep)\W+(?:age|days)\b"
    r"|^-\s*(?:module|removed|resource)\s*[\"{]",
    "firewall": r"\b(?:allow|deny)\W+(?:cidr|from|ports?)\b|\b(?:egress|ingress)\W+rules?\b",
    "access": r"\bcapabilities\b|\bprivileged\b|\bsudo\b|\bbecome user\b|\btoken polic(?:y|ies)\b|(?:^|/)polic(?:y|ies)/|\.hcl\b",
    "major": r"\brelease-as\b",
}
# Files that check, limit or steer the loop's own work.
GUARD_PATH = re.compile(
    r"(?:^|/)(?:\.github/|files/work_loop/|tests/sanity/ignore|renovate[^/]*\.json|CODEOWNERS$|(?:AGENTS|CLAUDE)\.md$|conftest\.py$|pyproject\.toml$"
    r"|pytest\.ini$|setup\.cfg$|tox\.ini$|\.(?:pre-commit|ansible-lint|yamllint|ruff|flake8|pylintrc|tflint|markdownlint|gitleaks|token-limits|shellcheckrc))"
)
TEST_PATH = re.compile(r"(?:^|/)(?:tests?|molecule)/|(?:^|/)test_[^/]*$")
STATE_PATH = re.compile(r"\.tf(?:\.json)?$|(?:^|/)(?:inventory|host_vars|group_vars)/")
VERSION = re.compile(r"(?<![\d.])(\d+)(?:\.\d+)+|\bv(\d+)\b|(?<=\w:)(\d+)\b|(?:(?:[<>]=?|~>?|\^)\s*|==)(\d+)\b|(?<=version: )[\"']?(\d+)\b")
SIMPLE_SIZES = {"size:1", "size:2", "size:3"}
NOT_SIMPLE = {"needs:split", "needs:info", "operator:step", "check:stale", "check:duplicate", "from:untrusted", "coding:no", "epic"}


def excluded_kind(text: str) -> str:
    """Return the first kind of change whose words stand in the text, or nothing."""
    return next((kind for kind, words in EXCLUDED.items() if re.search(words, plain(text), re.IGNORECASE)), "")


def changed_files(diff: str) -> list[tuple[list[str], list[str], bool]]:
    """Return each file of a diff: its paths, its changed lines, and whether it is deleted."""
    files, paths, lines, deleted, in_hunk = [], [], [], False, False
    for line in [*diff.split("\n"), "diff --git "]:  # a line of content never starts with `diff`
        if line.startswith("diff --git "):
            files.append((paths, lines, deleted))
            named = re.match(r"diff --git \"?a/(.+?)\"? \"?b/(.+?)\"?$", line)
            paths, lines, deleted, in_hunk = list(named.groups()) if named else [], [], False, False
        elif line.startswith("@@"):
            in_hunk = True
        elif not in_hunk and (found := re.match(r"(?:--- \"?a/|\+\+\+ \"?b/|rename (?:from|to) )(.+?)\"?$", line)):
            paths.append(found[1])
        elif not in_hunk and line.startswith(("deleted file", "+++ /dev/null")):
            deleted = True
        elif line[:1] in ("+", "-") and (in_hunk or not line.startswith("--- /dev/null")):
            lines.append(line)
    return files


def moves_major(lines: list[str]) -> bool:
    """Return whether two lines that differ only in their version differ in the major one, up or down."""
    seen = {"+": {}, "-": {}}
    for line in lines:
        text = re.sub(r"\b[0-9a-f]{40,}\b", "", line[1:])
        majors = [next(filter(None, found)) for found in VERSION.findall(text)]
        seen[line[0]].setdefault(VERSION.sub("", text), set()).update(majors)
    return any(majors != seen["-"].get(rest, majors) for rest, majors in seen["+"].items())


def excluded_change(diff: str) -> str:
    """Return the first kind of change in a diff that the loop may not merge, or nothing."""
    for paths, lines, deleted in changed_files(diff):
        if any(map(GUARD_PATH.search, paths)) or any(re.search(r"\bno(?:qa|sec)\b", line) for line in lines if line[0] == "+"):
            return "guard"
        test = any(map(TEST_PATH.search, paths))
        if test and any(re.match(r"-.*(?:assert|def test_|expect)|\+.*(?:\bskip|xfail)", line) for line in lines):
            return "guard"
        if deleted and any(map(STATE_PATH.search, paths)):
            return "delete"
        if test or paths and all(re.search(r"\.md$|(?:^|/)changelogs/|(?:^|/)CHANGELOG", path) for path in paths):
            continue  # tests and prose change nothing that runs
        if moves_major(lines):
            return "major"
        code = [line for line in lines if not re.match(r"[+-]\s*(?:#|//)", line)]
        text = "\n".join([*paths, *code]).replace("_", " ")
        for kind, words in EXCLUDED.items():
            if re.search(f"{words}|{IN_CODE[kind]}", text, re.IGNORECASE | re.MULTILINE):
                return kind
    return ""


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
