# Find stale OpenHands tasks

Name the tasks that are stale: labelled `openhands` with no `openhands:done` or `openhands:failed` comment more than
two hours after dispatch, or labelled `openhands-ready` for more than seven days.

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`stale`), `result`, and `reason`
(one line). `result` has this shape:

`{"stale": [ids]}`
