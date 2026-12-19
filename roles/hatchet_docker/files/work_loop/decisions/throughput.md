# Set the OpenHands throughput limit

Apply the throughput rule to the last reviewed pull requests: while at least 7 of the last 10 passed, the new limit
is the current limit plus one, never above `{max_runs}`; below 5 of 10 intake closes; otherwise the limit stays.
Intake reopens once at least 5 of the last 10 pass.

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`throughput`), `result`, and
`reason` (one line). `result` has this shape:

`{"limit": n, "intake_open": true|false}`
