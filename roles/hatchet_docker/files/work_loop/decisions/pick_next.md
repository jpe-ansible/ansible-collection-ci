# Pick the next tasks for OpenHands

Pick up to `slots` tasks to hand to OpenHands now: highest Vikunja priority first, then lowest effort, then oldest.
Skip any task you are unsure is personal homelab or open-source work.

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`pick_next`), `result`, and `reason`
(one line). `result` has this shape:

`{"task_ids": [ids in order]}`
