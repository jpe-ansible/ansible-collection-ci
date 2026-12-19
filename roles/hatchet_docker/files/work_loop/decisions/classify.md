# Classify one Vikunja task

Classify one Vikunja task. `homelab`: the operator's own home infrastructure. `open-source`: a public project.
`client-or-work`: anything that names or hints at a client, an employer or paid work. `other`: none of these.
When unsure, answer `client-or-work`.

Answer with one JSON object with keys `status` (`ok` or `refused`), `decision` (`classify`), `result`, and
`reason` (one line). `result` has this shape:

`{"class": "homelab|open-source|client-or-work|other"}`
