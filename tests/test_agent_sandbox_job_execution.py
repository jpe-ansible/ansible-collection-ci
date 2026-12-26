"""Exercise the configured dispatcher sources with isolated Git and service stubs.

Split from the original single file to keep each file under the per-file
token budget. The shared sources fixture and bash helper live in
agent_sandbox_job_execution_support.
"""

import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml

from agent_sandbox_job_execution_support import CHANGES, DEFAULTS, ROLE, bash, sources


@pytest.mark.parametrize("tool,mode,write,permission,role", [
    ("opencode-local", "start", "false", "read", "sandbox-opencode-read"),
    ("opencode-local", "fix", "false", "read", "sandbox-opencode-read"),
    ("opencode-local", "start", "true", "write", "sandbox-opencode-write"),
    ("opencode-local", "fix", "true", "read", "sandbox-opencode-read"),
    ("zcode", "start", "false", "read", "sandbox-zcode-read"),
    ("zcode", "fix", "true", "read", "sandbox-zcode-read"),
    ("zcode", "start", "true", "write", "sandbox-zcode-write"),
])
def test_job_credentials(sources, tmp_path, tool, mode, write, permission, role):
    script = sources["dispatcher"].rsplit('cmd="${1:-}"', 1)[0] + r'''
job_get() {
  case "$2" in
    .tool) echo "$TEST_TOOL" ;;
    .repo) echo example/repository ;;
    *mode*) echo "$TEST_MODE" ;;
    *tty*) echo 0 ;;
  esac
}
service_login() { login='{"auth":{"client_token":"fixture-value","lease_duration":3600}}'; }
bao_req() {
  case "$2" in
    "$BUCKET") echo '{}' ;;
    github-agents/token)
      echo "$4" > request.json
      echo '{"data":{"token":"fixture-value"}}'
      ;;
    auth/approle/role/*/role-id) echo "$2" > role.txt; return 1 ;;
    *) return 1 ;;
  esac
}
repo_write_guard() { touch write-guard; }
scope_ok() { return 0; }
repo_guard() { :; }
gh_revoke() { :; }
abort() { :; }
setsid() { :; }
mkdir -p "$STATE_DIR/job/runs/1"
run_job job 1 task
'''
    result = bash(
        script, tmp_path, TEST_TOOL=tool, TEST_MODE=mode, AGENT_JOB_GITHUB_WRITE=write,
        AGENT_DISPATCH_STATE_DIR=str(tmp_path),
        AGENT_TASK_PROFILES=(
            '{"opencode-local":{"env":[],"trackerAccess":false},'
            '"zcode":{"env":[],"trackerAccess":false}}'
        ),
        BAO_ADDR="https://secrets.example.test", GIT_MIRROR_URL="https://git.example.test",
    )
    assert result.returncode == 1
    assert json.loads((tmp_path / "request.json").read_text())["permissions"]["contents"] == permission
    assert (tmp_path / "role.txt").read_text().strip() == f"auth/approle/role/{role}/role-id"
    assert (tmp_path / "write-guard").exists() is (mode == "start" and write == "true")


@pytest.mark.parametrize("mode,branch", [
    ("start", "agent/shell/fixture"),
    ("fix", "job/new"),
    ("fix", "job/existing"),
    ("fix", "ci-fix/develop/fixture"),
])
@pytest.mark.parametrize("status,history", [
    (0, "dirty"), (1, "dirty"), (0, "unchanged"), (0, "merge"),
    (0, "elsewhere"), (1, "elsewhere"),
])
def test_bundle_round_trip(sources, tmp_path, mode, branch, status, history):
    source = sources["entrypoint"]
    workspace = source[source.index('# --- Workspace'):].split('\nmake_fix_outputs()', 1)[0]
    export = source[source.index('if [ -n "${branch}" ]; then\n  if [ "${AGENT_MODE}" = start ]'):]
    export = export.split('\nif [ "${AGENT_MODE}" = fix ]; then\n  make_fix_outputs', 1)[0]
    setup = '''
git init -q -b develop remote
cd remote
git config user.name agent
git config user.email agent@example.test
echo initial > content
git add content
git commit -qm 'test(agent): initial'
if [ "$AGENT_BRANCH" = job/existing ]; then
  git checkout -qb "$AGENT_BRANCH"
  git commit --allow-empty -qm 'test(agent): existing PR'
fi
AGENT_EXPECTED_SHA=$(git rev-parse HEAD)
git clone -q --no-hardlinks . ../receiver
cd ..
workdir="$PWD"
AGENT_MODE=$TEST_MODE
AGENT_TOOL=shell
AGENT_RUN_ID=fixture
gh() { git clone --depth 50 https://github.com/example/repository repo; }
''' + workspace + '''
test "$(git symbolic-ref --short HEAD)" = "$TEST_BRANCH"
test "$(git rev-parse HEAD)" = "$AGENT_EXPECTED_SHA"
'''
    if history == "dirty":
        setup += "echo changed > content\necho added > new-file\n"
    elif history == "elsewhere":
        # Work committed on another branch: HEAD moves off base while the job
        # branch ref stays at base, leaving an empty base..branch range.
        setup += '''
git checkout -qb pushed-side
echo pushed > content
git commit -qam 'test(agent): side work'
'''
    elif history == "merge":
        setup += '''
echo job > content
git commit -qam 'test(agent): job change'
git checkout -qb side "$base"
echo side > content
git commit -qam 'test(agent): side change'
git checkout -q "$branch"
if git merge --no-ff side -m 'test(agent): merge'; then exit 1; fi
test -f .git/MERGE_HEAD
echo resolved > content
git add content
git commit -qm 'test(agent): resolve merge'
'''
    script = setup + '''
status=$TEST_STATUS
gitleaks() { return 0; }
''' + export + "\ntouch unexpected-publish\n"
    result = bash(
        script, tmp_path, TEST_MODE=mode, TEST_STATUS=str(status), AGENT_JOB_GITHUB_WRITE="false",
        AGENT_REPO="example/repository", AGENT_BRANCH=branch, TEST_BRANCH=branch,
        AGENT_GIT_NAME="agent", AGENT_GIT_EMAIL="agent@example.test",
        GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.file://{tmp_path}/remote.insteadOf",
        GIT_CONFIG_VALUE_0="https://github.com/example/repository",
    )
    assert result.returncode == status, result.stderr
    assert not (tmp_path / "repo/unexpected-publish").exists()
    bundle = tmp_path / ".agent-result/1/branch.bundle"
    if history == "elsewhere":
        assert not bundle.exists()
        assert f"agent-entrypoint: no new commits on {branch}; no bundle" in result.stdout
        assert "Refusing to create empty bundle" not in result.stderr
        return
    assert bundle.stat().st_size > 0
    imported = bash('''
cd receiver
git bundle verify ../.agent-result/1/branch.bundle
git fetch ../.agent-result/1/branch.bundle "refs/heads/$TEST_BRANCH:refs/heads/imported"
git checkout -q imported
test "$(git rev-parse HEAD)" = "$(git -C ../repo rev-parse "$TEST_BRANCH")"
git rev-list --parents -1 HEAD
''', tmp_path, TEST_BRANCH=branch)
    assert imported.returncode == 0, imported.stderr
    expected = {"dirty": "changed\n", "unchanged": "initial\n", "merge": "resolved\n"}
    assert (tmp_path / "receiver/content").read_text() == expected[history]
    if history == "dirty":
        assert (tmp_path / "receiver/new-file").read_text() == "added\n"
    elif history == "merge":
        assert len(imported.stdout.splitlines()[-1].split()) == 3


@pytest.mark.parametrize("kind", ["dispatcher", "entrypoint"])
def test_role_configures_source_idempotently(sources, tmp_path, kind):
    destination = tmp_path / "configured-source"
    playbook = tmp_path / "verify.yml"
    original = tmp_path / "original-source"
    original.write_text(sources[kind + "_original"])
    stdout = "{{ lookup('file', '" + str(original) + "') }}"
    entries = yaml.safe_load((ROLE / "tasks/main/job_execution.yml").read_text())[-1]["loop"]
    role_sources = dict(zip(["dispatcher", "entrypoint"], [entry["text"] for entry in entries]))
    inventory = tmp_path / "inventory.yml"
    inventory.write_text(yaml.safe_dump({"all": {"hosts": {"localhost": {
        "ansible_connection": "local", "ansible_python_interpreter": sys.executable,
    }}}}))
    playbook.write_text(yaml.safe_dump([{
        "name": "Verify job source configuration",
        "hosts": "localhost", "connection": "local", "gather_facts": False,
        "vars": {
            "ansible_become": False,
            "_agent_sandbox_dispatch_sources": {"results": [{"item": "agent-dispatch.sh", "stdout": stdout}]},
            "_agent_sandbox_job_entrypoint_source": {"stdout": stdout},
            "job_source": {
                "path": str(destination),
                "text": role_sources[kind],
                "changes": CHANGES[kind],
            },
        },
        "tasks": [{
            "name": "Configure job source",
            "ansible.builtin.include_tasks": str(ROLE / "tasks/main/job_source.yml"),
        }],
    }], sort_keys=False))
    # Fixture files belong to the test runner; deployment retains root ownership.
    tasks = yaml.safe_load((ROLE / "tasks/main/job_source.yml").read_text())
    tasks[-1]["ansible.builtin.copy"]["owner"] = os.getuid()
    tasks[-1]["ansible.builtin.copy"]["group"] = os.getgid()
    fixture_tasks = tmp_path / "job-source.yml"
    fixture_tasks.write_text(yaml.safe_dump(tasks, sort_keys=False))
    playbook.write_text(playbook.read_text().replace(
        str(ROLE / "tasks/main/job_source.yml"), str(fixture_tasks)
    ))
    for changed in (1, 0):
        result = subprocess.run(
            [shutil.which("ansible-playbook"), str(playbook), "-i", str(inventory)],
            check=False, text=True, capture_output=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert f"changed={changed}" in result.stdout
        assert destination.read_text() == sources[kind]
