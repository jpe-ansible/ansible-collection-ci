"""Hindsight memory reads and writes for the Hatchet work-loop workflows."""

import json
import os
import urllib.request

from hatchet_sdk import Context

from router_io import emit


def memory_post(path: str, body: dict) -> dict:
    """POST one JSON body to the Hindsight memory API and return its parsed reply."""
    request = urllib.request.Request(
        os.environ["WORK_LOOP_HINDSIGHT_URL"].rstrip("/") + "/v1/default/banks/" + path,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + os.environ["WORK_LOOP_HINDSIGHT_KEY"],
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.load(reply)


def memory_banks(workflow: str) -> list[str]:
    return [f"work-loop-{workflow}", os.environ.get("WORK_LOOP_HINDSIGHT_SHARED_BANK", "homelab-shared")]


def recall(workflow: str, ctx: Context) -> dict:
    """Read each memory bank before Pepper decides. Memory is advisory, so a failed call is logged and skipped."""
    memory = {}
    if not os.environ.get("WORK_LOOP_HINDSIGHT_URL"):
        return memory
    for bank in memory_banks(workflow):
        try:
            memory[bank] = memory_post(
                f"{bank}/memories/recall", {"query": f"work-loop {workflow} recent decisions and outcomes"}
            )
        except Exception as error:  # a memory failure never blocks or changes a decision
            emit(ctx, {"event": "memory_warning", "workflow": workflow, "run": f"{workflow}-{ctx.workflow_run_id}", "bank": bank, "operation": "recall", "error": type(error).__name__})
    return memory


def retain(workflow: str, ctx: Context, summary: dict) -> None:
    """Write the run summary to each memory bank after the run's last request."""
    if not os.environ.get("WORK_LOOP_HINDSIGHT_URL"):
        return
    body = {"items": [{"content": json.dumps(summary)}]}
    for bank in memory_banks(workflow):
        try:
            memory_post(f"{bank}/memories", body)
        except Exception as error:  # a memory failure never blocks or changes a decision
            emit(ctx, {"event": "memory_warning", "workflow": workflow, "run": f"{workflow}-{ctx.workflow_run_id}", "bank": bank, "operation": "retain", "error": type(error).__name__})
