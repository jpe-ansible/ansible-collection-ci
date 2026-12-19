# Estimate task effort

Estimate effort 1 (minutes) to 5 (days). `openhands_ready` is true only when the task's own
`repo: <owner>/<name>` line names a repository on this list: `{repo_allowlist}`, effort is 3 or less, and the
outcome is a code or documentation change a coding agent can finish alone and check with the repository's tests.
Otherwise false.

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`estimate`), `result`, and `reason`
(one line). `result` has this shape:

`{"effort": 1-5, "openhands_ready": true|false}`
