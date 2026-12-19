# Profile: cribl-pack-build

The job builds or extends a Cribl Stream pack in its own repository, created from the template repository
`jpe-cribl/cc-stream-pack-template`.

- Follow the template's layout and its agent instructions.
- Keep the pack generic: no customer, client or employer names, no hostnames, no credentials.
- Collect only from the vendor's documented public API, and link the vendor's documentation page in the pack README.
- Add sample events and the expected output for every pipeline the job adds.
- Proof: the template's lint and test commands pass, and the pack builds to a `.crbl` file.
