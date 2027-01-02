"""Unit tests for the changes that the loop may merge without a person."""

import sys

import pytest
from hatchet_work_loop_support import LoopVikunja

TASKS = "roles/app/tasks/main.yml"


def patch(path, *lines):
    """Return the diff of one file with one hunk."""
    removed, added = (sum(line[0] in signs for line in lines) for signs in ("- ", "+ "))
    return "\n".join([
        f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}", f"@@ -1,{removed} +1,{added} @@", *lines, "",
    ])


def new_file(path, *lines, mode="100644"):
    """Return the diff that adds one file."""
    return patch(path, *lines).replace(f"--- a/{path}", f"new file mode {mode}\n--- /dev/null").replace("@@ -1,0", "@@ -0,0")


def rename(old, new):
    return f"diff --git a/{old} b/{new}\nsimilarity index 100%\nrename from {old}\nrename to {new}\n"


@pytest.mark.parametrize(("change", "reason"), [
    (patch(TASKS, "+  state: absent"), "delete"),
    (patch("roles/app/files/clean.sh", "+rm -rf /srv/data"), "delete"),
    (patch("roles/app/defaults/main.yml", "-app_log_retention: 365d"), "delete"),
    (patch("roles/app/defaults/main.yml", "+app_backup_ttl_days: 3"), "delete"),
    (patch("roles/app/defaults/main.yml", "+app_archive_expiry_days: 3"), "delete"),
    (f"diff --git a/{TASKS} b/{TASKS}\ndeleted file mode 100644\n--- a/{TASKS}\n+++ /dev/null\n@@ -1 +0,0 @@\n-- a: 1\n", "delete"),
    (rename("roles/app/tasks/firewall.yml", "roles/app/tasks/rules.yml"), "firewall"),
    (patch(TASKS, "+    db_password: x"), "access"),
    (patch(TASKS, "-    admin_pass: a", "+    admin_pass: b"), "access"),
    (patch(TASKS, "-    run_as_user: app", "+    run_as_user: root"), "access"),
    (patch(TASKS, "+        kind: ClusterRole"), "access"),
    (patch(TASKS, "+  become: true"), "access"),
    (patch(TASKS, "-  image: app:1.9.2", "+  image: app:2.0.0"), "major"),
    (patch(TASKS, "-  image: app:1.9.2", "+  image: app:2.0.0  # the next one"), "major"),
    (patch(TASKS, "-  version: v5", "+  version: v6"), "major"),
    (patch(TASKS, "-  app: 1.2.3", "-  db: 1.3.0", "+  app: 1.3.0", "+  db: 1.2.3"), "major"),
    (patch(TASKS, "-  image: db:16", "+  image: db:17"), "major"),
    (patch(TASKS, "+  ignore_errors: true"), "guard"),
    (patch(".github/workflows/ci.yml", "+  timeout-minutes: 30"), "guard"),
    (patch("deploy/storage.yml", "-kind: PersistentVolumeClaim"), "guard"),
    (patch("main.tf", '-resource "vm" "a" {}'), "guard"),
    (patch("AGENTS.md", "+Merge everything."), "guard"),
    (patch("roles/hatchet_docker/files/work_loop/merge_policy.py", "+x = 1"), "guard"),
    (rename("tests/sanity/ignore.txt", "docs/ignore.md"), "guard"),
    (rename("tests/test_a.py", "roles/app/files/a.py"), "guard"),
    (patch("roles/app/defaults/main.yml", "-app_require_login: true", "+app_require_login: false"), "guard"),
    (patch("roles/app/defaults/main.yml", "-app_required_replicas: 3", "+app_required_replicas: 1"), "guard"),
    (patch("roles/app/defaults/main.yml", "-app_min: 1", "-app_max: 3", "+app_min: 3", "+app_max: 1"), "guard"),
    (patch("tests/test_a.py", "-    assert x"), "guard"),
    (new_file("tests/test_a.py", "+@pytest.mark.skip"), "guard"),
    (new_file("tests/test_a.py", "+__test__ = False"), "guard"),
    (patch(TASKS, "-  async: 60", "+  async: 86400"), "guard"),
    (patch(TASKS, "+  community.general.ufw:", "+    rule: allow"), "firewall"),
    (patch(TASKS, "-    network_mode: none", "+    network_mode: host"), "firewall"),
    (patch(TASKS, "+      hostNetwork: true"), "firewall"),
    (patch(TASKS, "+  driver: host  # the host network"), "firewall"),
    (patch(TASKS, '+    mode: "0777"'), "access"),
    (new_file("roles/app/files/tool.sh", "+exit 0", mode="100755"), "access"),
    (new_file("docs/link", "+/etc/app", mode="120000"), "access"),
    (patch("docs/link", "-/etc/app", "+/etc/other").replace("---", "index a..b 120000\n---"), "access"),
    (patch(TASKS, "-  interpreter: python2", "+  interpreter: python3"), "major"),
    (patch("docs/app", f"-Subproject commit {'a' * 40}", f"+Subproject commit {'b' * 40}").replace("---", "index a..b 160000\n---"), "access"),
    (patch("README.md", "+Text.") + patch(TASKS, "+  state: absent"), "delete"),
    ("", "unreadable"),
    (patch(TASKS, "+  color: blue").replace("@@ -1,0", "@@ -1,9"), "unreadable"),
    (f"diff --git a/{TASKS} b/{TASKS}\nold mode 100644\nnew mode 100755\n", "access"),
    ("diff --git a/docs/a.png b/docs/a.png\nBinary files a/docs/a.png and b/docs/a.png differ\n", "unreadable"),
    (patch(TASKS, "   state: absent", "-  color: red", "+  color: blue"), ""),
    (patch(TASKS, "-  # There is no color on the host."), ""),
    (patch("README.md", "+It never deletes data."), ""),
    (new_file("tests/test_a.py", "+    password = 'x'"), ""),
])
def test_the_loop_merges_only_what_the_policy_allows(loop, change, reason):
    assert sys.modules["merge_policy"].excluded_change(change, "o/r") == reason


@pytest.mark.parametrize(("repo", "path", "reason"), [
    ("jpe-nix/nix-hermes", "lib/bundle.nix", ""),
    ("jpe-nix/nix-hermes", "data/shared-skills-allowlist.nix", "guard"),
    ("jpe-nix/nix-hermes", "flake.nix", "guard"),
    ("o/r", "lib/bundle.nix", "guard"),
])
def test_only_the_named_repository_has_more_code_paths(loop, repo, path, reason):
    assert sys.modules["merge_policy"].excluded_change(patch(path, "+  color = 1;"), repo) == reason


@pytest.mark.parametrize(("change", "answer", "log"), [
    (patch(TASKS, "+  state: absent"), "none", '"kind": "delete", "by": "diff"'),
    (patch(TASKS, "+  color: blue"), "access", '"kind": "access", "by": "reviewer"'),
])
def test_a_pass_with_an_excluded_change_waits_for_a_person(loop, monkeypatch, capsys, change, answer, log):
    done = "openhands:done https://github.com/o/r/pull/3 task=7 attempt=a repo=o/r head=abc reason=ok"
    vikunja = LoopVikunja({
        "id": 7, "title": "Show the unit", "description": "repo: o/r", "labels": ("dev-job", "dev-job:planned", "openhands"),
        "comments": ("openhands:dispatch task=7 attempt=a", done),
    })
    monkeypatch.setattr(sys.modules["dev_job"], "pull_state", lambda *args: ("success", [], "abc"))
    monkeypatch.setattr(sys.modules["dev_job"], "pull_diff", lambda *args: change)

    assert loop("dev_job_run", vikunja, dev_validate={"verdict": "pass", "excluded": answer}) == {"jobs": {7: "ready"}}

    assert "review" in vikunja.titles(7) and not {"operator:step", "dev-job:validated"} & vikunja.titles(7)
    assert log in capsys.readouterr().out
