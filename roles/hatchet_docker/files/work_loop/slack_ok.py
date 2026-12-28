"""Slack approval buttons, Socket Mode listener, and approval writes for the work loop."""

import json
import os
import time

from slack_sdk.socket_mode import SocketModeClient
from slack_sdk.socket_mode.response import SocketModeResponse
from slack_sdk.web import WebClient

from router_io import bao_read
from task_item import approved, change, label_titles, read_tasks, text_sum


def buttons(task: dict) -> dict:
    """Return the task's Slack approval buttons."""
    checksum = text_sum(task)
    value = f"{task['id']}:{checksum}"
    return {
        "type": "actions",
        "block_id": f"task:{value}",
        "elements": [
            {
                "type": "button",
                "text": {"type": "plain_text", "text": label},
                "action_id": f"ok:{answer}",
                "value": value,
            }
            for label, answer in (("Yes", "yes"), ("Yes, first", "first"), ("Never", "never"))
        ],
    }


def slack_key(kind: str) -> str:
    """Read the current Slack token from OpenBao."""
    return bao_read(f"oauthapp/creds/slack-work-loop-{kind}")["access_token"]


class Listener(SocketModeClient):
    def issue_new_wss_url(self) -> str:
        self.app_token = slack_key("app")
        return super().issue_new_wss_url()


def on_click(client: SocketModeClient, request, start) -> None:
    payload = request.payload
    if request.type == "interactive" and payload.get("type") == "block_actions":
        actions = payload.get("actions") or []
        action = actions[0] if actions else {}
        user = (payload.get("user") or {}).get("id")
        action_id = action.get("action_id", "")
        if user == os.environ.get("WORK_LOOP_OPERATOR_SLACK_USER") and action_id.startswith("ok:"):
            message = payload.get("message") or {}
            start(
                {
                    "answer": action_id.removeprefix("ok:"),
                    "picks": action.get("value", "").split(),
                    "user": user,
                    "channel": (payload.get("channel") or {}).get("id"),
                    "ts": message.get("ts"),
                    "text": message.get("text"),
                    "blocks": message.get("blocks"),
                }
            )
    client.send_socket_mode_response(SocketModeResponse(envelope_id=request.envelope_id))


def settle(blocks: list[dict]) -> list[dict]:
    settled = []
    open_task = False
    for block in blocks:
        block_id = block.get("block_id", "")
        if block_id.startswith("task:"):
            dummy, task_id, checksum = block_id.split(":", 2)
            task = read_tasks([int(task_id)])[0]
            status = (
                "The text changed. It comes again in the next post."
                if text_sum(task) != checksum
                else "Never"
                if "coding:no" in label_titles(task)
                else "Approved"
                if approved(task)
                else None
            )
            if status:
                settled.append(
                    {"type": "context", "block_id": block_id, "elements": [{"type": "mrkdwn", "text": status}]}
                )
            elif not task["done"]:
                open_task = True
                settled.append(block)
        else:
            settled.append(block)
    return [block for block in settled if block.get("block_id") != "all" or open_task]


def save(click: dict) -> None:
    for pick in click["picks"]:
        task_id, checksum = pick.split(":", 1)
        task = read_tasks([int(task_id)])[0]
        if task["done"] or text_sum(task) != checksum:
            continue
        labels = label_titles(task)
        if click["answer"] == "never":
            # A retry after a half-done write still finds an approval to take away.
            if "coding:no" not in labels or {"approved", "dev-job:proposed"} & set(labels):
                change(
                    int(task_id),
                    add=["coding:no"],
                    remove=["approved", "dev-job:proposed"],
                    comment=f"work-loop no: {click['user']}",
                )
        elif "coding:no" not in labels and not approved(task):
            change(
                int(task_id),
                add=["approved"],
                values={"priority": 5} if click["answer"] == "first" else None,
                comment=f"work-loop ok: {click['answer']} by {click['user']} text={checksum}",
            )
    WebClient(token=slack_key("bot")).chat_update(
        channel=click["channel"], ts=click["ts"], text=click["text"], blocks=settle(click["blocks"])
    )


def listen(start) -> None:
    listener = None
    while True:
        try:
            if listener is None:
                listener = Listener(app_token=slack_key("app"))
                listener.socket_mode_request_listeners.append(lambda client, request: on_click(client, request, start))
            listener.wss_uri = None
            listener.connect()
            return
        except Exception as error:
            print(
                json.dumps(
                    {"source": "hatchet-work-loop", "event": "slack-connect-error", "error": type(error).__name__}
                ),
                flush=True,
            )
            time.sleep(60)
