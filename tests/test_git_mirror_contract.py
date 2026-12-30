"""Guard the read-only Git mirror's input, access and refresh contracts."""

from pathlib import Path
import re
import subprocess

from jinja2 import Environment
import pytest
import yaml


ROLE = Path(__file__).resolve().parents[1] / "roles/git_mirror"
TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
VALID = {
    "git_mirror_bao_role_id": "role",
    "git_mirror_bao_secret_id": "sample",
    "git_mirror_bao_addr": "https://openbao.example.test",
    "git_mirror_bao_version": "1.2.3",
    "git_mirror_all_password": "sample",
    "git_mirror_proxy_sources": ["192.0.2.1"],
    "git_mirror_public_port": 8080,
    "git_mirror_all_port": 8081,
    "git_mirror_installations": [
        {"owner": "example-org", "token_path": "github/token/example", "private_for_all": True}
    ],
    "git_mirror_public_repositories": ["example-owner/example.repo"],
}


def _task(name):
    return next(task for task in TASKS if task["name"] == name)


def _accepts(**changes):
    environment = Environment()
    environment.tests["match"] = lambda value, pattern: re.match(pattern, value) is not None
    conditions = _task("Validate mirror configuration")["ansible.builtin.assert"]["that"]
    return all(environment.compile_expression(item)(**{**VALID, **changes}) for item in conditions)


def test_valid_inputs_pass():
    assert _accepts()


@pytest.mark.parametrize(
    "changes",
    [
        {"git_mirror_installations": []},
        {"git_mirror_bao_addr": ""},
        {"git_mirror_bao_version": ""},
        {"git_mirror_proxy_sources": []},
        {"git_mirror_all_port": 8080},
        {"git_mirror_installations": [{"owner": 'a"; x', "token_path": "p", "private_for_all": True}]},
        {"git_mirror_installations": [{"owner": "a", "token_path": "p $(x)", "private_for_all": True}]},
        {"git_mirror_installations": [{"owner": "a", "token_path": "p"}]},
        {"git_mirror_public_repositories": ["a/b; x"]},
        {"git_mirror_public_repositories": ["https://github.com/a/b"]},
    ],
)
def test_incomplete_or_unsafe_inputs_stop_the_role(changes):
    assert not _accepts(**changes)


def test_first_run_needs_no_finished_sync():
    link = _task("Create a node_exporter textfile link for Git mirror metrics")["ansible.builtin.file"]
    assert link["force"] and _task("Start the initial Git mirror sync")["ansible.builtin.systemd"]["no_block"]


def test_sync_keeps_tokens_out_of_git_remotes():
    script = (ROLE / "templates/git-mirror-sync.sh.j2").read_text()
    assert 'git clone --mirror "https://github.com/$full_name.git"' in script
    assert "https://$installation_token@github.com" not in script
    assert "GIT_CONFIG_VALUE_0" in script


def test_single_repositories_are_read_without_a_token_into_the_public_tree():
    environment = Environment()
    environment.filters["bool"] = bool
    script = environment.from_string((ROLE / "templates/git-mirror-sync.sh.j2").read_text()).render(**VALID)
    after_owners = script.rpartition("unset GH_TOKEN GIT_CONFIG_COUNT")[2]
    single = after_owners.partition("prune_tree public")[0]
    assert 'mirror_repo public "example-owner/example.repo"' in single
    assert '"example-owner/example.repo" >> "$workspace/public.expected"' in single
    assert "mirror_repo all" not in single


def _sync(tmp_path, repositories):
    """Run the rendered script with a git that fails for the repository gone/kept."""
    environment = Environment()
    environment.filters["bool"] = bool
    script = environment.from_string((ROLE / "templates/git-mirror-sync.sh.j2").read_text()).render(
        git_mirror_installations=[], git_mirror_public_repositories=repositories, git_mirror_bao_bin="bao"
    )
    git = tmp_path / "git"
    git.write_text('#!/bin/sh\ncase "$*" in *gone/kept*) exit 1 ;; clone*) for last; do :; done; mkdir -p "$last" ;; esac\n')
    git.chmod(0o755)
    (tmp_path / "token").touch()
    names = {"METRICS_FILE": "metrics", "LAST_SUCCESS_FILE": "last", "ROOT": "root"}
    run = subprocess.run(
        ["bash", "-c", script],
        env={"PATH": f"{tmp_path}:/usr/bin:/bin", "BAO_TOKEN_FILE": str(tmp_path / "token")}
        | {f"GIT_MIRROR_{key}": str(tmp_path / value) for key, value in names.items()},
        capture_output=True,
        text=True,
        check=False,
    )
    public = tmp_path / "root/public"
    return run, sorted(str(path.relative_to(public)) for path in public.glob("*/*"))


def test_two_syncs_keep_listed_copies_and_remove_only_the_unlisted_one(tmp_path):
    for name in ("gone/kept.git", "off/list.git"):
        (tmp_path / "root/public" / name).mkdir(parents=True)
    for sync in ("first", "second"):
        run, copies = _sync(tmp_path, ["gone/kept", "owner/listed"])
        assert run.returncode == 0, (sync, run.stderr)
        assert "Not updated from GitHub: gone/kept" in run.stderr
        assert copies == ["gone/kept.git", "owner/listed.git"]


def test_clean_up_refuses_to_remove_more_than_half_of_a_tree(tmp_path):
    for name in ("a/one.git", "a/two.git"):
        (tmp_path / "root/public" / name).mkdir(parents=True)
    run, copies = _sync(tmp_path, ["owner/listed"])
    assert run.returncode == 1 and "Clean-up refused" in run.stderr
    assert copies == ["a/one.git", "a/two.git", "owner/listed.git"]


def test_only_the_all_tree_asks_for_a_login():
    dummy, public_vhost, all_vhost = (ROLE / "templates/git-mirror.conf.j2").read_text().split("<VirtualHost")
    assert "git_mirror_public_port" in public_vhost
    assert "AuthType Basic" not in public_vhost
    assert "git_mirror_all_port" in all_vhost
    assert "AuthType Basic" in all_vhost
    assert '<LocationMatch "^{{ git_mirror_all_path }}(/|$)">' in all_vhost


def test_credential_files_are_not_world_readable_and_pushes_are_off():
    approle = next(
        item for item in _task("Create Git mirror directories")["loop"] if "approle" in item["path"]
    )
    assert (approle["group"], approle["mode"]) == ("{{ git_mirror_group }}", "0750")
    htpasswd = _task("Generate the protected tree htpasswd entry")["community.general.htpasswd"]
    assert (htpasswd["group"], htpasswd["mode"]) == ("www-data", "0640")
    receivepack = _task("Disable Git receive-pack for all mirror repositories")["community.general.git_config"]
    assert (receivepack["name"], receivepack["value"]) == ("http.receivepack", "false")


def test_agent_token_mode_is_a_number():
    """OpenBao Agent does not start when the sink mode is a quoted string."""
    agent = (ROLE / "templates/openbao-agent.hcl.j2").read_text()
    assert re.findall(r"^ +mode += (.+)$", agent, re.M) == ["0600"]
