"""HTTP requests, catalog entries and event lines for the Hatchet work-loop workflows."""

import json
import os
import tomllib
import urllib.request
from pathlib import Path
from typing import Any

from hatchet_sdk import Context


def emit(ctx: Context, event: dict) -> None:
    """Log one work-loop event to Hatchet and as one JSON line on stdout."""
    line = json.dumps({"source": "hatchet-work-loop", **event}, default=str)
    ctx.log(line[:2000])
    print(line, flush=True)


def http_json(url: str, key: str, body: dict | None = None, method: str | None = None, timeout: int = 60) -> Any:
    """Send one JSON request with a bearer key and return the parsed reply."""
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return json.load(reply)


def bao_read(path: str, body: dict | None = None) -> dict:
    """Log in with AppRole and return the data at one OpenBao path."""
    base = os.environ["OPENBAO_ADDR"].rstrip("/") + "/v1/"
    identity = {"role_id": os.environ["WORK_LOOP_OPENBAO_ROLE_ID"], "secret_id": os.environ["WORK_LOOP_OPENBAO_SECRET_ID"]}
    login = http_json(base + "auth/approle/login", "", identity)["auth"]["client_token"]
    return http_json(base + path, login, body)["data"]


def chat(body: dict) -> str:
    """Send one chat completion to the LLM router and return the reply text."""
    reply = http_json(
        os.environ["LLM_ROUTER_BASE_URL"].rstrip("/") + "/chat/completions",
        os.environ["WORK_LOOP_ROUTER_KEY"],
        body,
        timeout=int(os.environ.get("WORK_LOOP_AGENT_TIMEOUT_S", "180")),
    )
    return reply["choices"][0]["message"]["content"]


def load_entries(folder: Path, settings: dict[str, str]) -> dict[str, dict]:
    """Read every catalog file in a folder, by file name, with the deployment settings filled into its prompt."""
    entries = {}
    for path in sorted(folder.glob("*.toml")):
        entry = {"name": path.stem, **tomllib.loads(path.read_text(encoding="utf-8"))}
        for key, value in settings.items():
            entry["prompt"] = entry["prompt"].replace("{" + key + "}", value)
        entries[path.stem] = entry
    return entries


def decide(entry: dict, data: dict) -> dict:
    """Ask the model one question and return its schema-bound answer. The fixed prompt comes first, the data last."""
    reply = chat(
        {
            "model": os.environ["WORK_LOOP_MODEL"],
            # The server keeps writing after a caller gives up, so an answer that runs in circles has to end there.
            "max_tokens": 8000,
            # An entry whose answers must repeat sets its own temperature; the others keep the model's default.
            **({"temperature": entry["temperature"]} if "temperature" in entry else {}),
            "messages": [
                {"role": "system", "content": entry["prompt"]},
                {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": entry["name"], "strict": True, "schema": entry["schema"]},
            },
        }
    )
    return json.loads(reply)
