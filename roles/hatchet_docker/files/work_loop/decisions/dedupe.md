# Find a duplicate task

Decide whether the task asks for the same outcome as one of the candidate open tasks. If none does, answer `null`.

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`dedupe`), `result`, and `reason`
(one line). `result` has this shape:

`{"duplicate_of": <task id or null>}`
