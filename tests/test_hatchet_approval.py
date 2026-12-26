"""Unit tests for the operator's approval, without which dispatch starts no task."""

import pytest

from hatchet_work_loop_support import LoopVikunja, approval, loop, ready, utc, work_loop  # noqa: F401

RESULT = "openhands:reconcile task=2 attempt=a head=abc status="


@pytest.mark.parametrize(("change", "dispatched"), [
    pytest.param({}, [2], id="approval stands"),
    pytest.param({"comments": [approval(), RESULT + "retry reason=status=merged"]}, [2], id="retry keeps it"),
    pytest.param({"comments": []}, [], id="only the label"),
    pytest.param({"comments": [approval(author="someone-else")]}, [], id="written by another account"),
    pytest.param({"description": "changed"}, [], id="changed description"),
    pytest.param({"labels": ["dev-job", "openhands:ready"]}, [], id="label taken away"),
    pytest.param({"comments": [approval(), "dev-job: blocked, x"]}, [], id="blocked job"),
    pytest.param({"comments": [approval(), RESULT + "merged reason=none"]}, [], id="merged job"),
])
def test_dispatch_starts_a_task_only_while_its_approval_holds(loop, change, dispatched):
    assert loop("dispatch", LoopVikunja({**ready(2), **change}))["dispatched"] == dispatched
