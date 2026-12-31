"""Guard the read-only Git mirror's input, access and refresh contracts."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

from jinja2 import Environment
import pytest
import yaml


ROLE = Path(__file__).resolve().parents[1] / "roles/git_mirror"
TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
VALID = {
    "git_mirror_owners": ["example-org"],
    "git_mirror_proxy_sources": ["192.0.2.1"],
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
        {"git_mirror_owners": []},
        {"git_mirror_owners": ['a"; x']},
        {"git_mirror_proxy_sources": []},
        {"git_mirror_public_repositories": ["a/b; x"]},
        {"git_mirror_public_repositories": ["https://github.com/a/b"]},
    ],
)
def test_incomplete_or_unsafe_inputs_stop_the_role(changes):
    assert not _accepts(**changes)


def test_first_run_needs_no_finished_sync():
    link = _task("Create a node_exporter textfile link for Git mirror metrics")["ansible.builtin.file"]
    assert link["force"] and _task("Start the initial Git mirror sync")["ansible.builtin.systemd"]["no_block"]


def _sync(tmp_path, names, repositories=("outside/gone",)):
    """Run the rendered script. `names` maps each repository GitHub lists to its private flag, None gives no answer."""
    script = (
        Environment()
        .from_string((ROLE / "templates/git-mirror-sync.sh.j2").read_text())
        .render(git_mirror_owners=["owner"], git_mirror_public_repositories=repositories)
    )
    (tmp_path / "answer").write_text(json.dumps([{"name": k, "private": v} for k, v in (names or {}).items()]))
    tools = {
        "git": 'case "$*" in */gone*) exit 1 ;; clone*) for last; do :; done; mkdir -p "$last" ;; esac',
        "curl": f'cat "{tmp_path}/answer"' if names is not None else "exit 22",
    }
    for name, body in tools.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / name).chmod(0o755)
    paths = {"METRICS_FILE": "metrics", "LAST_SUCCESS_FILE": "last", "ROOT": "root"}
    run = subprocess.run(
        ["bash", "-c", script],
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}"}
        | {f"GIT_MIRROR_{key}": str(tmp_path / value) for key, value in paths.items()},
        capture_output=True,
        text=True,
        check=False,
    )
    public = tmp_path / "root/public"
    return run, sorted(str(path.relative_to(public)) for path in public.glob("*/*"))


def _copy(tmp_path, name, hours):
    marker = tmp_path / "root/public" / f"{name}.git/confirmed-public"
    marker.parent.mkdir(parents=True)
    marker.touch()
    os.utime(marker, (time.time() - hours * 3600,) * 2)


def _keep_list(tmp_path, names, hours):
    kept = tmp_path / "root/.owner.names"
    kept.parent.mkdir(exist_ok=True)
    kept.write_text("".join(f"{name}\n" for name in names))
    os.utime(kept, (time.time() - hours * 3600,) * 2)


def test_only_what_github_calls_public_is_copied_and_the_rest_leaves_at_once(tmp_path):
    _copy(tmp_path, "outside/gone", hours=1)
    run, copies = _sync(tmp_path, {"docs": False, ".turns-private": False, "secret": True})
    assert run.returncode == 0, run.stderr
    assert copies == ["outside/gone.git", "owner/.turns-private.git", "owner/docs.git"]
    assert "Not updated from GitHub: outside/gone" in run.stderr

    _keep_list(tmp_path, ["docs", ".turns-private"], hours=7)
    run, copies = _sync(tmp_path, {"docs": False, ".turns-private": True, "secret": True})
    assert run.returncode == 0, run.stderr
    assert copies == ["outside/gone.git", "owner/docs.git"]


@pytest.mark.parametrize("names", [None, {}, {f"r{number}": False for number in range(100)}])
def test_without_a_complete_answer_nothing_new_comes_and_copies_stay_one_day(tmp_path, names):
    _copy(tmp_path, "owner/recent", hours=23)
    _copy(tmp_path, "owner/.unconfirmed", hours=25)
    run, copies = _sync(tmp_path, names)
    assert run.returncode == 1
    assert copies == ["owner/recent.git"]


@pytest.mark.parametrize(("hours", "asked", "code"), [(5, False, 0), (23, True, 0), (25, True, 1)])
def test_a_refused_question_does_no_harm_while_the_kept_list_is_younger_than_a_day(tmp_path, hours, asked, code):
    _copy(tmp_path, "owner/docs", hours=1)
    _keep_list(tmp_path, ["docs"], hours)
    run, copies = _sync(tmp_path, None)
    assert (run.returncode, "gave no list" in run.stderr) == (code, asked)
    assert copies == ["owner/docs.git"]


def test_a_failed_fetch_makes_the_next_sync_ask_again(tmp_path):
    _copy(tmp_path, "owner/gone", hours=1)
    _keep_list(tmp_path, ["docs", "gone"], hours=1)
    run, copies = _sync(tmp_path, {"docs": False})
    assert (run.returncode, copies) == (1, ["owner/docs.git", "owner/gone.git"])
    run, copies = _sync(tmp_path, {"docs": False})
    assert (run.returncode, copies) == (0, ["owner/docs.git"])


def test_apache_serves_a_clone_of_a_copy_that_another_user_owns(tmp_path):
    """Clone over HTTP through Git's own backend, which checks the owner twice."""
    value = _task("Let Apache serve the copies that the sync's user owns")["community.general.git_config"]["value"]
    system = tmp_path / "gitconfig"
    system.write_text(f'[safe]\n\tdirectory = "{value.replace("{{ git_mirror_root }}", str(tmp_path))}"\n')
    source = tmp_path / "public/owner/docs.git"
    author = ["-c", "user.name=a", "-c", "user.email=a@example.test"]
    subprocess.run(["git", "init", "-q", "--bare", source], check=True)
    tree = subprocess.run(["git", "-C", source, "mktree"], input=b"", capture_output=True, check=True).stdout.strip()
    commit = subprocess.run(
        ["git", *author, "-C", source, "commit-tree", tree, "-m", "first"], capture_output=True, check=True
    ).stdout.strip()
    subprocess.run(["git", "-C", source, "update-ref", "HEAD", commit], check=True)

    class Backend(BaseHTTPRequestHandler):
        """Hands each request to git http-backend, as Apache does."""

        def _answer(self):
            path, query = f"{self.path}?".split("?")[:2]
            answer = subprocess.run(
                ["git", "http-backend"],
                input=self.rfile.read(int(self.headers.get("Content-Length") or 0)),
                env={
                    "PATH": os.environ["PATH"],
                    "GIT_CONFIG_SYSTEM": str(system),
                    "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1",
                    "GIT_HTTP_EXPORT_ALL": "1",
                    "GIT_PROJECT_ROOT": str(tmp_path / "public"),
                    "PATH_INFO": path,
                    "QUERY_STRING": query,
                    "REQUEST_METHOD": self.command,
                    "CONTENT_TYPE": self.headers.get("Content-Type") or "",
                    "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding") or "",
                },
                capture_output=True,
                check=False,
            ).stdout
            head, body = answer.split(b"\r\n\r\n", 1)
            headers = dict(line.split(": ", 1) for line in head.decode().splitlines())
            self.send_response(int(headers.pop("Status", "200").split()[0]))
            for name, content in headers.items():
                self.send_header(name, content)
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = _answer

    with ThreadingHTTPServer(("127.0.0.1", 0), Backend) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        clone = subprocess.run(
            ["git", "clone", "-q", "--bare", f"http://127.0.0.1:{server.server_port}/owner/docs.git", tmp_path / "clone"],
            capture_output=True,
            text=True,
            check=False,
        )
        server.shutdown()
    assert clone.returncode == 0, clone.stderr
    head = subprocess.run(["git", "-C", tmp_path / "clone", "rev-parse", "HEAD"], capture_output=True, check=True)
    assert head.stdout.strip() == commit


def test_the_mirror_holds_no_credential_and_refuses_pushes():
    """A key on this machine could read private repositories, so only the gate brings one."""
    files = [ROLE / "tasks/main.yml", *(ROLE / "templates").glob("git-mirror*")]
    assert not [file.name for file in files if re.search(r"token|secret|password|openbao", file.read_text(), re.I)]
    receivepack = _task("Disable Git receive-pack for all mirror repositories")["community.general.git_config"]
    assert (receivepack["name"], receivepack["value"]) == ("http.receivepack", "false")


def test_agent_token_mode_is_a_number():
    """OpenBao Agent does not start when the sink mode is a quoted string."""
    agent = (ROLE / "templates/openbao-agent.hcl.j2").read_text()
    assert re.findall(r"^ +mode += (.+)$", agent, re.M) == ["0600"]
