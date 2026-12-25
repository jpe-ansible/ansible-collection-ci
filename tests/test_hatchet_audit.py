"""The audit's list of blocked tasks."""

from hatchet_work_loop_support import LoopVikunja, loop, work_loop  # noqa: F401


def test_audit_names_each_blocked_task_with_its_reason_and_date(loop):
    line = "openhands:reconcile task={} attempt=a head=none status={}"
    comments = {
        21: [line.format(21, "blocked reason=time-ran-out"), "a remark"],
        22: ["dev-job: blocked, the planner refused: no goal"],
        23: [line.format(23, "closed-unmerged")],
        24: [line.format(24, "retry reason=check failed: ci")],  # a person set the label
        25: ["openhands:dispatch task=25 attempt=a", "dev-job: blocked, OpenHands sent no result for this run"],
    }
    vikunja = LoopVikunja(*(
        {"id": number, "project_id": 90, "labels": ["openhands", "dev-job:blocked"], "updated": "2026-12-24T00:00:00Z",
         "comments": [(text, "2026-12-23T05:00:00Z") for text in texts]}
        for number, texts in comments.items()
    ))

    loop("audit", vikunja)

    assert vikunja.texts(1)[0].partition("; blocked ")[2] == (
        "21 (time-ran-out, since 2026-12-23), 22 (the planner refused: no goal, since 2026-12-23), "
        "23 (closed-unmerged, since 2026-12-23), 24 (no reason given, since 2026-12-24), "
        "25 (OpenHands sent no result for this run, since 2026-12-23)."
    )
    assert [len(vikunja.texts(number)) for number in comments] == [2, 1, 1, 1, 2]  # no question on any of them
