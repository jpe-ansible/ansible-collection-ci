# Decide whether a step may start runs

Throughput rule: start with a limit of 2 concurrent OpenHands runs; never above `{max_runs}`. Intake is closed
while the audit record says so. Given the audit record, the running count and the step, decide whether this step
may act and how many new runs it may start (0 for intake).

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`start_or_halt`), `result`, and
`reason` (one line). `result` has this shape:

`{"start": true|false, "slots": n}`
