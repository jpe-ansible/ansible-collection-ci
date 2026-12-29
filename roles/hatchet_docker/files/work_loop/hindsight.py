"""Hindsight memory writes for the Hatchet work-loop workflows."""

import json
import os

from hatchet_sdk import Context

from router_io import emit, http_json


def memory_post(path: str, body: dict) -> dict:
    """POST one JSON body to the Hindsight memory API and return its parsed reply."""
    url = os.environ["WORK_LOOP_HINDSIGHT_URL"].rstrip("/") + "/v1/default/banks/" + path
    return http_json(url, os.environ["WORK_LOOP_HINDSIGHT_KEY"], body, timeout=30)


def memory_banks(workflow: str) -> list[str]:
    return [f"work-loop-{workflow}", os.environ.get("WORK_LOOP_HINDSIGHT_SHARED_BANK", "homelab-shared")]


def retain(workflow: str, ctx: Context, summary: dict) -> None:
    """Write the run summary to each memory bank after the run."""
    if not os.environ.get("WORK_LOOP_HINDSIGHT_URL"):
        return
    body = {"items": [{"content": json.dumps(summary)}]}
    for bank in memory_banks(workflow):
        try:
            memory_post(f"{bank}/memories", body)
        except Exception as error:  # a memory failure never blocks or changes a decision
            emit(
                ctx,
                {
                    "event": "memory_warning",
                    "workflow": workflow,
                    "run": f"{workflow}-{ctx.workflow_run_id}",
                    "bank": bank,
                    "operation": "retain",
                    "error": type(error).__name__,
                },
            )
