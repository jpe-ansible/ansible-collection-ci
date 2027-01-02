"""Check the work-loop declarations against the pinned Hatchet SDK."""

from __future__ import annotations

import base64
import importlib
import json
import os
import socket
import sys
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORK_LOOP = ROOT / "roles/hatchet_docker/files/work_loop"
ROLE_DEFAULTS = ROOT / "roles/hatchet_docker/defaults/main.yml"
MODULE_ROOTS = ("hatchet_sdk", "work_loop", *(path.stem for path in WORK_LOOP.glob("*.py")))


def _is_sdk_or_work_loop_module(name: str) -> bool:
    return any(name == root or name.startswith(f"{root}.") for root in MODULE_ROOTS)


def _unsigned_test_jwt(claims: dict[str, str]) -> str:
    def encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

    header = encode(b'{"alg":"none","typ":"JWT"}')
    payload = encode(json.dumps(claims).encode("utf-8"))
    return f"{header}.{payload}.sig"


def test_work_loop_workflows_use_the_pinned_real_sdk(monkeypatch):
    defaults = yaml.safe_load(ROLE_DEFAULTS.read_text(encoding="utf-8"))
    assert version("hatchet-sdk") == defaults["hatchet_docker_work_loop_sdk_version"]
    assert version("slack-sdk") == defaults["hatchet_docker_work_loop_slack_sdk_version"]
    assert version("unidiff") == defaults["hatchet_docker_work_loop_unidiff_version"]
    assert version("asyncssh") == defaults["hatchet_docker_work_loop_asyncssh_version"]
    assert version("dulwich") == defaults["hatchet_docker_work_loop_dulwich_version"]

    for name in tuple(os.environ):
        if name.startswith("HATCHET_CLIENT_"):
            monkeypatch.delenv(name, raising=False)

    claims = {
        "sub": "00000000-0000-0000-0000-000000000000",
        "server_url": "http://127.0.0.1:1",
        "grpc_broadcast_address": "127.0.0.1:1",
    }
    monkeypatch.setenv("HATCHET_CLIENT_TOKEN", _unsigned_test_jwt(claims))
    monkeypatch.setenv("HATCHET_CLIENT_TLS_STRATEGY", "none")

    def reject_connection(*_args, **_kwargs):
        raise AssertionError("the real-SDK import test must remain offline")

    monkeypatch.setattr(socket, "create_connection", reject_connection)
    monkeypatch.setattr(socket.socket, "connect", reject_connection)

    original_modules = {
        name: module
        for name, module in sys.modules.items()
        if _is_sdk_or_work_loop_module(name)
    }
    for name in tuple(sys.modules):
        if _is_sdk_or_work_loop_module(name):
            del sys.modules[name]

    try:
        monkeypatch.syspath_prepend(str(WORK_LOOP))
        monkeypatch.syspath_prepend(str(WORK_LOOP.parent))
        sdk = importlib.import_module("hatchet_sdk")
        assert sdk.__file__ is not None
        worker = importlib.import_module("work_loop.worker")

        coder, coder_start, coder_check = worker.CODER_JOBS
        delivery, delivery_read, delivery_write = worker.DELIVERY_JOBS
        workflows = (
            (worker.fanouts[0], "fanout-coding", [], []),
            (worker.fanouts[1], "fanout-triage", ["26 * * * *"], []),
            (worker.dispatch, "work-loop-dispatch", ["3-59/10 * * * *"], []),
            (worker.dev_job_run, "work-loop-dev-job", ["9-59/10 * * * *"], []),
            (worker.dev_job_item, "work-loop-dev-job-item", [], []),
            (coder_start, "work-loop-coder-start", [], []),
            (coder_check, "work-loop-coder-check", [], []),
            (coder, "work-loop-coder", [], []),
            (worker.audit, "work-loop-audit", ["11 */2 * * *"], []),
            (worker.approve, "work-loop-approve", [], []),
            (worker.score, "work-loop-score", ["41 * * * *"], []),
            (delivery, "work-loop-delivery", [], []),
        )
        for workflow, name, crons, events in workflows:
            config = workflow._config
            assert config.name == name
            assert config.on_crons == crons
            assert config.on_events == events
            payload = {"task": {"id": 1}}
            assert workflow.input_validator is not None
            assert workflow.input_validator.validate_python(payload) == payload
            assert workflow.input_validator.validate_python({}) == {}
            concurrency = workflow.tasks[0]._concurrency
            if name.startswith("work-loop-coder"):  # the dispatch limits how many coders run
                assert not concurrency
                continue
            assert len(concurrency) == (2 if workflow is worker.dev_job_item else 1)
            assert isinstance(concurrency[0], sdk.ConcurrencyStrategy)
            assert concurrency[0].max_runs == 1
            queues = name.startswith("fanout-") or name in ("work-loop-approve", "work-loop-score")
            assert concurrency[0].strategy == ("GROUP_ROUND_ROBIN" if queues else "CANCEL_NEWEST")

        assert worker.approve._task._retries == 3
        assert coder_start._task._retries == 0
        assert coder_start._task._execution_timeout == timedelta(minutes=5)
        assert coder_check._task._retries == 2
        assert coder_check._task._execution_timeout == timedelta(minutes=4)
        assert coder._task._retries == 2
        assert coder._task._execution_timeout == timedelta(hours=2)
        assert (delivery._task._retries, delivery_read._task._retries, delivery_write._task._retries) == (2, 3, 0)
        assert delivery._task._concurrency[0].expression == "string(input.task)"
        assert worker.dev_job_item._task._concurrency[0].expression == "string(input.id)"
        steps = (worker.dispatch, worker.audit, worker.dev_job_run, worker.dev_job_item, worker.fanout_item)
        assert {step._task._execution_timeout for step in steps} == {timedelta(minutes=15)}

        for limit in (worker.fanout_item._task._concurrency[0], worker.dev_job_item._task._concurrency[1]):
            assert (limit.max_runs, limit.strategy) == (4, "GROUP_ROUND_ROBIN")
        assert worker.fanout_item.create_bulk_run_item(input={"entry": "triage", "id": 1}) is not None

        ref = SimpleNamespace(workflow_run_id="run-1")
        monkeypatch.setattr(worker.approve._client._admin_client, "run_workflow", lambda **_kwargs: ref)
        results = []
        errors = []

        def trigger_from_thread():
            try:
                results.append(worker.approve.run({"answer": "yes"}, wait_for_result=False))
            except Exception as error:
                errors.append(error)

        thread = Thread(target=trigger_from_thread)
        thread.start()
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert errors == []
        assert [result.workflow_run_id for result in results] == ["run-1"]
    finally:
        for name in tuple(sys.modules):
            if _is_sdk_or_work_loop_module(name):
                del sys.modules[name]
        sys.modules.update(original_modules)
