"""Slack approval clicks update the task state they name."""

import sys
from types import SimpleNamespace

import pytest

from hatchet_work_loop_support import LoopVikunja, approval, loop, utc, work_loop  # noqa: F401


def bare_task(task_id, labels=(), comments=(), **fields):
    return {"id": task_id, "title": f"task {task_id}", "labels": labels, "comments": comments, **fields}


@pytest.fixture
def slack_ok(monkeypatch, work_loop):
    module = sys.modules["slack_ok"]
    updates = []

    class Web:
        def __init__(self, token):
            self.token = token

        def chat_update(self, **message):
            updates.append(message)

    monkeypatch.setattr(module, "WebClient", Web)
    monkeypatch.setattr(module, "slack_key", lambda _kind: "token")
    return module, updates


@pytest.fixture
def tracker(monkeypatch, work_loop):
    def connect(*tasks):
        vikunja = LoopVikunja(*tasks)
        monkeypatch.setattr(sys.modules["task_item"], "api", vikunja)
        sys.modules["task_item"].label_id.cache_clear()
        return vikunja

    return connect


def make_click(slack, vikunja, answer, ids, blocks):
    return {
        "answer": answer,
        "picks": [f"{task_id}:{slack.text_sum(vikunja.tasks[task_id])}" for task_id in ids],
        "user": "U-operator",
        "channel": "C-approvals",
        "ts": "123.45",
        "text": "approval card",
        "blocks": blocks,
    }


def test_yes_approves_one_task_and_dispatch_starts_only_it(loop, slack_ok, tracker):
    slack, updates = slack_ok
    vikunja = tracker(bare_task(2, ["openhands:ready"]), bare_task(3, ["openhands:ready"]))
    blocks = [slack.buttons(vikunja.tasks[2]), slack.buttons(vikunja.tasks[3])]

    slack.save(make_click(slack, vikunja, "yes", [2], blocks))

    assert "approved" in vikunja.titles(2)
    assert "approved" not in vikunja.titles(3)
    assert updates[0]["blocks"][0]["type"] == "context"
    assert updates[0]["blocks"][0]["elements"][0]["text"] == "Approved"
    assert updates[0]["blocks"][1] == blocks[1]
    assert loop("dispatch", vikunja)["dispatched"] == [2]


def test_repeating_a_click_leaves_one_comment(slack_ok, tracker):
    slack, _updates = slack_ok
    vikunja = tracker(bare_task(2))
    blocks = [slack.buttons(vikunja.tasks[2])]
    click = make_click(slack, vikunja, "yes", [2], blocks)

    slack.save(click)
    slack.save(click)

    assert [text for text in vikunja.texts(2) if text.startswith("work-loop ok:")] == [
        f"work-loop ok: yes by U-operator text={slack.text_sum(vikunja.tasks[2])}"
    ]


def test_other_user_is_acknowledged_and_failed_start_is_not(slack_ok, monkeypatch):
    slack, _updates = slack_ok
    monkeypatch.setenv("WORK_LOOP_OPERATOR_SLACK_USER", "U-operator")
    acknowledgements = []
    client = SimpleNamespace(send_socket_mode_response=acknowledgements.append)

    def request(user):
        return SimpleNamespace(
            type="interactive",
            envelope_id="env-1",
            payload={
                "type": "block_actions",
                "user": {"id": user},
                "actions": [{"action_id": "ok:yes", "value": "2:checksum"}],
                "channel": {"id": "C-approvals"},
                "message": {"ts": "123.45", "text": "task", "blocks": []},
            },
        )

    starts = []
    slack.on_click(client, request("U-other"), starts.append)
    assert starts == []
    assert acknowledgements[0].envelope_id == "env-1"

    def fail(_click):
        raise RuntimeError("start failed")

    with pytest.raises(RuntimeError, match="start failed"):
        slack.on_click(client, request("U-operator"), fail)
    assert len(acknowledgements) == 1


def test_changed_text_gets_no_comment_and_a_changed_row(slack_ok, tracker):
    slack, updates = slack_ok
    vikunja = tracker(bare_task(2))
    blocks = [slack.buttons(vikunja.tasks[2])]
    click = make_click(slack, vikunja, "yes", [2], blocks)
    vikunja.tasks[2]["description"] = "edited after the card was posted"

    slack.save(click)

    assert vikunja.texts(2) == []
    assert updates[0]["blocks"] == [
        {
            "type": "context",
            "block_id": blocks[0]["block_id"],
            "elements": [{"type": "mrkdwn", "text": "The text changed. It comes again in the next post."}],
        }
    ]


def test_vikunja_write_failure_does_not_update_slack(slack_ok, monkeypatch, tracker):
    slack, updates = slack_ok
    vikunja = tracker(bare_task(2))
    blocks = [slack.buttons(vikunja.tasks[2])]
    click = make_click(slack, vikunja, "yes", [2], blocks)
    task_item = sys.modules["task_item"]
    real_api = task_item.api

    def fail_label_write(path, body=None, method=None):
        if method == "PUT" and path.endswith("/labels"):
            raise OSError("write failed")
        return real_api(path, body, method)

    monkeypatch.setattr(task_item, "api", fail_label_write)
    with pytest.raises(OSError, match="write failed"):
        slack.save(click)

    assert updates == []


@pytest.mark.parametrize(
    "answer,labels,comments",
    [
        pytest.param("first", ["openhands:ready"], [], id="first-priority"),
        pytest.param("never", ["approved", "dev-job:proposed"], [approval("task 2")], id="never-removes-approval"),
        pytest.param("never", ["coding:no", "approved"], [approval("task 2")], id="never-finishes-a-half-done-write"),
    ],
)
def test_first_and_never_write_their_task_state(slack_ok, answer, labels, comments, tracker):
    slack, _updates = slack_ok
    vikunja = tracker(bare_task(2, labels, comments))
    blocks = [slack.buttons(vikunja.tasks[2])]

    slack.save(make_click(slack, vikunja, answer, [2], blocks))

    if answer == "first":
        assert vikunja.tasks[2]["priority"] == 5
    else:
        assert "coding:no" in vikunja.titles(2)
        assert "approved" not in vikunja.titles(2)
        assert "dev-job:proposed" not in vikunja.titles(2)
        assert "work-loop no: U-operator" in vikunja.texts(2)


def test_all_skips_never_tasks_and_removes_the_all_button(slack_ok, tracker):
    slack, updates = slack_ok
    vikunja = tracker(bare_task(2, ["coding:no"]), bare_task(3))
    blocks = [
        slack.buttons(vikunja.tasks[2]),
        slack.buttons(vikunja.tasks[3]),
        {"type": "actions", "block_id": "all", "elements": []},
    ]

    slack.save(make_click(slack, vikunja, "all", [2, 3], blocks))

    assert "approved" not in vikunja.titles(2)
    assert vikunja.texts(2) == []
    assert "approved" in vikunja.titles(3)
    assert all(block.get("block_id") != "all" for block in updates[0]["blocks"])


def test_listener_reads_the_app_token_for_each_connection(slack_ok, monkeypatch):
    slack, _updates = slack_ok
    tokens = iter(("app-1", "app-2"))
    seen = []
    monkeypatch.setattr(slack, "slack_key", lambda kind: next(tokens) if kind == "app" else None)
    monkeypatch.setattr(
        slack.SocketModeClient, "issue_new_wss_url", lambda client: seen.append(client.app_token) or client.app_token
    )
    listener = slack.Listener.__new__(slack.Listener)

    assert listener.issue_new_wss_url() == "app-1"
    assert listener.issue_new_wss_url() == "app-2"
    assert seen == ["app-1", "app-2"]
