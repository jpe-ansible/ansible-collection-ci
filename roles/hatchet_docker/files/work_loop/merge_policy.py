"""Which changes the loop may start and merge without a person."""

import re
import tomllib
from pathlib import Path, PurePosixPath

from unidiff import PatchSet, UnidiffParseError

POLICY = tomllib.loads((Path(__file__).parent / "merge_policy.toml").read_text(encoding="utf-8"))
VERSION = re.compile(r"\b[a-z]*\d+(?:\.\d+)+\b|\b[a-z]+\d+\b|(?<=\w:)\d+\b|==\s*\d+\b|\bversion\W+\d+\b", re.IGNORECASE)
SETTING = re.compile(r"\b(?:true|false|yes|no|on|off|enabled?|disabled?|\d+)\b", re.IGNORECASE)


def excluded_kind(text: str, kinds: tuple[str, ...] = tuple(POLICY["terms"])) -> str:
    """Return the first of the kinds that has a term in the text, or an empty string."""
    words = " " + " ".join(re.findall(r"[a-z0-9]+", text.lower())) + " "
    return next((kind for kind in kinds if any(f" {term}" in words for term in POLICY["terms"][kind])), "")


def in_group(path: str, group: str, repo: str) -> bool:
    """Return whether a pattern of the group matches the whole path in this repository."""
    patterns = POLICY["paths"][group] + (POLICY["code"].get(repo, []) if group == "code" else [])
    return any(PurePosixPath(path).full_match(pattern) for pattern in patterns)


def excluded_change(diff: str, repo: str) -> str:
    """Return why a person merges this diff, or an empty string when the loop may."""
    try:
        patch = PatchSet.from_string(diff)
    except UnidiffParseError:
        return "unreadable"
    lines = diff.splitlines()
    if not patch or len(patch) != sum(line.startswith("diff --git ") for line in lines):
        return "unreadable"
    if any(re.match(r"old mode |(?:new file mode |index \S+ )(?!100644$)", line) for line in lines):
        return "access"

    for file in patch:
        if file.is_binary_file or not (file or file.is_rename):
            return "unreadable"
        paths = {file.source_file.removeprefix("a/"), file.target_file.removeprefix("b/")} - {"/dev/null"}
        groups = [{group for group in POLICY["paths"] if in_group(path, group, repo)} for path in paths]
        if any(not found or "guard" in found for found in groups):
            return "guard"
        if file.is_removed_file:
            return "delete"
        changed = [line for hunk in file for line in hunk if not line.is_context]
        text = "\n".join([*paths, *(line.value for line in changed)])
        if any("tests" in found for found in groups):
            if file.is_rename or file.removed or excluded_kind(text, ("guard",)):
                return "guard"
            continue
        if all("prose" in found for found in groups):
            continue
        # A text cannot show what a replaced value does, so any version, number or switch that goes away waits.
        removed = [line.value for line in changed if line.is_removed]
        if any(VERSION.search(line) for line in removed):
            return "major"
        if any(SETTING.search(line) for line in removed if not line.lstrip().startswith("#")):
            return "guard"
        if kind := excluded_kind(text):
            return kind
    return ""
