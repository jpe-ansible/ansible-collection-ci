"""Unit tests for sandbox patch application and GitHub publication."""

from __future__ import annotations

import base64
import importlib.util
import shlex
import sys
import urllib.error
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from hatchet_work_loop_support import WORK_LOOP

sys.path.insert(0, str(WORK_LOOP))
spec = importlib.util.spec_from_file_location("hatchet_sandbox", WORK_LOOP / "sandbox.py")
sandbox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sandbox)

EDIT = """diff --git a/edit.txt b/edit.txt
index 1111111..2222222 100644
--- a/edit.txt
+++ b/edit.txt
@@ -1 +1 @@
-before
+after
diff --git a/new.txt b/new.txt
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/new.txt
@@ -0,0 +1 @@
+new file
\\ No newline at end of file
diff --git a/gone.txt b/gone.txt
deleted file mode 100644
index 4444444..0000000
--- a/gone.txt
+++ /dev/null
@@ -1 +0,0 @@
-remove
diff --git a/old.txt b/renamed.txt
similarity index 100%
rename from old.txt
rename to renamed.txt
"""


def test_patched_edits_adds_deletes_and_renames_from_default_branch_bytes():
    originals = {"edit.txt": b"before\n", "gone.txt": b"remove\n", "old.txt": b"same\n"}

    assert sandbox.patched(EDIT, originals.get) == {
        "edit.txt": b"after\n",
        "new.txt": b"new file",
        "gone.txt": None,
        "old.txt": None,
        "renamed.txt": b"same\n",
    }


@pytest.mark.parametrize(
    ("diff", "originals", "reason"),
    [
        ("plain text", {}, "unreadable patch"),
        ("diff --git a/x b/x\n", {}, "original file is missing"),
        (
            "diff --git a/bin b/bin\nGIT binary patch\nliteral 2\nabc\n",
            {"bin": b"x"},
            "binary files and copies are not supported",
        ),
        (
            "diff --git a/old b/new\ncopy from old\ncopy to new\n",
            {"old": b"x"},
            "binary files and copies are not supported",
        ),
        (
            "diff --git a/x b/x\nold mode 100644\nnew mode 100600\n",
            {"x": b"x"},
            "unsupported file mode",
        ),
        (
            "diff --git a/x b/x\nold mode 100644\nnew mode 100755\n",
            {"x": b"x"},
            "file mode changes are not supported",
        ),
        (
            "diff --git a/x b/x\nnew file mode 100755\n--- /dev/null\n+++ b/x\n@@ -0,0 +1 @@\n+x\n",
            {},
            "new files must use mode 100644",
        ),
        (
            "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-before\n+after\n",
            {"x": b"different\n"},
            "patch hunks do not fit",
        ),
    ],
)
def test_patched_refuses_unsupported_or_mismatched_changes(diff, originals, reason):
    with pytest.raises(ValueError, match=reason):
        sandbox.patched(diff, originals.get)


def test_start_drops_controls_and_bounds_the_utf8_prompt(monkeypatch):
    seen = []

    def ask(command):
        seen.append(command)
        return {"job": "j-0123456789abcdef"}

    monkeypatch.setattr(sandbox, "ask", ask)
    prompt = "--first\x00second\tline\n" + "é" * 10000

    job = sandbox.start("o/r", prompt)

    assert job == "j-0123456789abcdef"
    command = shlex.split(seen[0])
    assert command[:5] == ["start", "--profile", "trusted-local", "qwen-code-local", "o/r"]
    assert not command[5].startswith("-") and "\x00" not in command[5]
    assert "\t" in command[5] and "\n" in command[5] and len(command[5].encode()) <= 16000


class FakeGithub:
    def __init__(self, fail_before_pull=False):
        self.default_files = {"a.txt": b"base\n", "stable.txt": b"stable\n"}
        self.files = {"main": dict(self.default_files)}
        self.branches = {"main": "base-head"}
        self.modes = {}
        self.pulls = []
        self.commits = []
        self.fail_before_pull = fail_before_pull

    def __call__(self, path, _token, body=None, method=None):
        url = urlsplit(path)
        route = "/" + url.path
        if route == "/repos/o/r":
            return {"default_branch": "main"}
        if route.startswith("/repos/o/r/branches/"):
            branch = unquote(route.rsplit("/", 1)[1])
            if branch not in self.branches:
                raise urllib.error.HTTPError(path, 404, "missing", {}, None)
            return {"commit": {"sha": self.branches[branch]}}
        if route == "/repos/o/r/git/refs" and body is not None:
            branch = body["ref"].removeprefix("refs/heads/")
            self.files[branch] = dict(self.default_files)
            self.branches[branch] = body["sha"]
            return {}
        if route.startswith("/repos/o/r/contents/"):
            file = unquote(route.removeprefix("/repos/o/r/contents/"))
            ref = parse_qs(url.query)["ref"][0]
            content = self.default_files.get(file) if ref == "base-head" else self.files[ref].get(file)
            if content is None:
                raise urllib.error.HTTPError(path, 404, "missing", {}, None)
            return {"encoding": "base64", "content": base64.b64encode(content).decode()}
        if route == "/repos/o/r/git/trees/base-head":
            return {"truncated": False, "tree": [{"path": file, "mode": self.modes.get(file, "100644")} for file in self.default_files]}
        if route.startswith("/repos/o/r/compare/"):
            branch = unquote(route.rsplit("/", 1)[1]).partition("...")[2]
            changed = [
                {"filename": file}
                for file in sorted(set(self.default_files) | set(self.files[branch]))
                if self.default_files.get(file) != self.files[branch].get(file)
            ]
            return {"files": changed}
        if route == "/graphql":
            values = body["variables"]["input"]
            branch = values["branch"]["branchName"]
            self.commits.append(values)
            for item in values["fileChanges"]["additions"]:
                self.files[branch][item["path"]] = base64.b64decode(item["contents"])
            for item in values["fileChanges"]["deletions"]:
                self.files[branch].pop(item["path"], None)
            head = f"head-{len(self.commits)}"
            self.branches[branch] = head
            return {"data": {"createCommitOnBranch": {"commit": {"oid": head}}}}
        if route == "/repos/o/r/pulls" and body is None:
            return list(self.pulls)
        if route == "/repos/o/r/pulls" and body is not None:
            if self.fail_before_pull:
                self.fail_before_pull = False
                raise urllib.error.HTTPError(path, 500, "temporary", {}, None)
            pull = {"html_url": "https://github.com/o/r/pull/7", **body}
            self.pulls.append(pull)
            return pull
        raise AssertionError((path, method, body))


def _publish(monkeypatch, fake, diff):
    monkeypatch.setattr(sandbox, "bao_read", lambda _path: {"token": "synthetic-token"})
    monkeypatch.setattr(sandbox, "github_json", fake)
    return sandbox.publish("o/r", 7, "feat: change behavior", "Changes one behavior.", diff)


def test_publish_commits_then_reuses_one_pull_request_and_restores_untouched_branch_changes(monkeypatch):
    fake = FakeGithub()
    first = "diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-base\n+changed\n"
    second = "diff --git a/b.txt b/b.txt\nnew file mode 100644\n--- /dev/null\n+++ b/b.txt\n@@ -0,0 +1 @@\n+new\n"

    assert _publish(monkeypatch, fake, first) == ("https://github.com/o/r/pull/7", "head-1")
    assert _publish(monkeypatch, fake, second) == ("https://github.com/o/r/pull/7", "head-2")

    assert len(fake.pulls) == 1 and len(fake.commits) == 2
    assert fake.files["fix/task-7"] == {"a.txt": b"base\n", "stable.txt": b"stable\n", "b.txt": b"new\n"}
    assert fake.commits[1]["expectedHeadOid"] == "head-1"
    assert fake.commits[1]["message"] == {"headline": "feat: change behavior", "body": "Assisted-by: qwen-code-local"}


def test_publish_retry_after_commit_before_pull_creation_opens_one_pull_request(monkeypatch):
    fake = FakeGithub(fail_before_pull=True)
    diff = "diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-base\n+changed\n"

    with pytest.raises(urllib.error.HTTPError):
        _publish(monkeypatch, fake, diff)
    assert _publish(monkeypatch, fake, diff) == ("https://github.com/o/r/pull/7", "head-1")

    assert len(fake.commits) == 1 and len(fake.pulls) == 1
    assert fake.pulls[0]["body"].endswith("Author: qwen-code-local")


RENAME = "diff --git a/stable.txt b/a.txt\nsimilarity index 100%\nrename from stable.txt\nrename to a.txt\n"
CHANGE = "diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-base\n+changed\n"


@pytest.mark.parametrize("diff", [CHANGE, RENAME])
@pytest.mark.parametrize("mode", ["120000", "160000"])
def test_publish_refuses_a_path_that_is_no_regular_file_on_the_default_branch(monkeypatch, diff, mode):
    fake = FakeGithub()
    fake.modes["a.txt"] = mode

    with pytest.raises(ValueError, match="only regular files are supported"):
        _publish(monkeypatch, fake, diff)
    assert fake.commits == [] and fake.pulls == []
