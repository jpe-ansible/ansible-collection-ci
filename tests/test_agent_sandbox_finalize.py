"""Finalize stage tests for agent-sandbox job execution.

Split from test_agent_sandbox_job_execution.py to keep each file under the
per-file token budget.
"""

import json

import pytest

from agent_sandbox_job_execution_support import bash, sources


@pytest.mark.parametrize("write", ["false", "true"])
@pytest.mark.parametrize("has_bundle", [True, False])
def test_finalize_exports_bundle_and_logs(sources, tmp_path, write, has_bundle):
    rdir = tmp_path / "job/runs/2"
    rdir.mkdir(parents=True)
    (rdir / "exit").write_text("0")
    (rdir / "cid").write_text("fixture-container")
    (rdir / "started").write_text("0")
    (tmp_path / "job/job.json").write_text('{"repo":"example/repository"}')
    (tmp_path / "branch.bundle").write_bytes(b"fixture bundle\x00\n")
    script = sources["dispatcher"].rsplit('cmd="${1:-}"', 1)[0] + r'''
job_get() { case "$2" in .mode) echo fix ;; .repo) echo example/repository ;; *) echo shell ;; esac; }
docker() {
  case "$1" in
    cp)
      [ "$2" = "fixture-container:/home/agent/work/.agent-result/2/branch.bundle" ] || return 1
      [ "$TEST_HAS_BUNDLE" = true ] || return 1
      tar -cf - branch.bundle
      ;;
    logs) echo 'fixture log' ;;
    run) echo 'diff --git a/file b/file' ;;
    rm) : ;;
    *) return 1 ;;
  esac
}
publish_fix() { touch published; echo succeeded > "$STATE_DIR/job/runs/2/fix_state"; }
write_result_tail() { cp "$1/log" "$1/result.txt"; }
notify() { result_lines "$1" "$2" > notified; }
finalize job 2 fixture-value
job_json job
'''
    result = bash(
        script, tmp_path, AGENT_JOB_GITHUB_WRITE=write,
        AGENT_DISPATCH_STATE_DIR=str(tmp_path), TEST_HAS_BUNDLE=str(has_bundle).lower(),
    )
    assert result.returncode == 0, result.stderr
    assert (rdir / "state").read_text().strip() == ("succeeded" if has_bundle else "failed")
    assert (rdir / "log").read_text() == "fixture log\n"
    output = "diff --git a/file b/file\n" if has_bundle and write == "false" else "fixture log\n"
    assert (rdir / "result.txt").read_text() == output
    metadata = json.loads(result.stdout)
    assert metadata["log"] == str(rdir / "log")
    if has_bundle:
        assert (rdir / "branch.bundle").read_bytes() == b"fixture bundle\x00\n"
        assert str(rdir / "branch.bundle") in (tmp_path / "notified").read_text()
        assert metadata["bundle"] == str(rdir / "branch.bundle")
    else:
        assert not (rdir / "branch.bundle").exists()
        assert "bundle: none" in (tmp_path / "notified").read_text()
        assert metadata["bundle"] == ""
    assert (tmp_path / "published").exists() is (has_bundle and write == "true")


def test_finalize_keeps_a_job_with_a_published_pr_succeeded(sources, tmp_path):
    rdir = tmp_path / "job/runs/2"
    rdir.mkdir(parents=True)
    (rdir / "exit").write_text("0")
    (rdir / "cid").write_text("fixture-container")
    (rdir / "started").write_text("0")
    (tmp_path / "job/job.json").write_text('{"repo":"example/repository"}')
    script = sources["dispatcher"].rsplit('cmd="${1:-}"', 1)[0] + r'''
job_get() { case "$2" in .mode) echo start ;; .repo) echo example/repository ;; *) echo shell ;; esac; }
docker() {
  case "$1" in
    cp)
      [ "$2" = "fixture-container:/home/agent/work/.agent-pr-url" ] || return 1
      printf '%s\n' "$TEST_PR_URL" > pr-url
      tar -cf - pr-url
      ;;
    logs) echo 'fixture log' ;;
    rm) : ;;
    *) return 1 ;;
  esac
}
write_result_tail() { cp "$1/log" "$1/result.txt"; }
notify() { :; }
finalize job 2 fixture-value
'''
    result = bash(
        script, tmp_path, AGENT_JOB_GITHUB_WRITE="true",
        AGENT_DISPATCH_STATE_DIR=str(tmp_path), TEST_PR_URL="https://github.com/example/repository/pull/7",
    )
    assert result.returncode == 0, result.stderr
    assert (rdir / "state").read_text().strip() == "succeeded"
    assert not (rdir / "reason").exists()
    assert (tmp_path / "job/pr_url").read_text().strip() == "https://github.com/example/repository/pull/7"
