"""Router requests and event lines for the Hatchet work-loop workflows."""

import json
import os
import urllib.request

from hatchet_sdk import Context


def caller(request_id: str) -> str:
    return f"[caller: hatchet-work-loop; request: {request_id}]\n"


def emit(ctx: Context, event: dict) -> None:
    """Log one work-loop event to Hatchet and as one JSON line on stdout."""
    line = json.dumps({"source": "hatchet-work-loop", **event}, default=str)
    ctx.log(line[:2000])
    print(line, flush=True)


def ask(model: str, content: str) -> str:
    """Send one user message to a router agent and return its reply text."""
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": content}]}).encode()
    request = urllib.request.Request(
        os.environ["LLM_ROUTER_BASE_URL"].rstrip("/") + "/chat/completions",
        data=body,
        headers={
            "Authorization": "Bearer " + os.environ["WORK_LOOP_ROUTER_KEY"],
            "Content-Type": "application/json",
        },
    )
    timeout = int(os.environ.get("WORK_LOOP_AGENT_TIMEOUT_S", "900"))
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return json.load(reply)["choices"][0]["message"]["content"]


def answer_json(reply: str) -> dict:
    """Return the one JSON object an agent answered with, fenced or not."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the agent's answer holds no JSON object")
    return json.loads(reply[start : end + 1])
