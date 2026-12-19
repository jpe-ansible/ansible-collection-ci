# Validate a development job

A coding agent implemented a planned job as one pull request, and every check on it passed. Compare the pull
request's diff with the plan. Pass only when the diff makes every planned change, adds or updates the planned tests,
changes nothing the plan does not need, and contains no secret, hostname or internal address. Otherwise fail.

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`dev_validate`), `result`, and
`reason` (one line). `result` has this shape:

`{"verdict": "pass"|"fail", "reason": "<one line naming the first gap, or why it passes>"}`
