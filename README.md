# ansible-collection-ci

Ansible collection for CI runners, agent sandboxes and build caches. Galaxy name: `jacobpevans.ci`.

## Supported systems

| Role | Purpose | Systems |
| --- | --- | --- |
| [github_runner](roles/github_runner/README.md) | Ephemeral GitHub Actions runners | Debian 12, Debian 13 |
| [github_runner_arc](roles/github_runner_arc/README.md) | GitHub Actions Runner Controller on k3s | Debian 12, Debian 13 |
| [agent_sandbox](roles/agent_sandbox/README.md) | Network controls for agent containers | Debian 12, Debian 13 |
| [herdr_remote](roles/herdr_remote/README.md) | Configure the remote herdr relay | Debian 12, Debian 13 |
| [herdr_server](roles/herdr_server/README.md) | Configure the herdr server environment and check services | Debian 12, Debian 13 |
| [openhands](roles/openhands/README.md) | Deploy OpenHands | Debian 12, Debian 13 |
| [openshell](roles/openshell/README.md) | Run agent containers with network policies | Debian 12, Debian 13 |
| [hatchet_docker](roles/hatchet_docker/README.md) | Deploy Hatchet | Debian 12 |
| [opentofu_cli](roles/opentofu_cli/README.md) | Install the OpenTofu CLI | not declared |
| [mcp_gateway](roles/mcp_gateway/README.md) | MCP gateway service | Debian 12, Debian 13 |
| [apt_cacher_ng](roles/apt_cacher_ng/README.md) | APT package cache | not declared |
| [devpi_server](roles/devpi_server/README.md) | Python package index | not declared |
| [verdaccio_cache](roles/verdaccio_cache/README.md) | npm package cache | not declared |
| [raw_cache](roles/raw_cache/README.md) | File download cache | not declared |
| [zot_registry](roles/zot_registry/README.md) | Read-only OCI registry cache | Debian 12, Debian 13 |
| [git_mirror](roles/git_mirror/README.md) | Mirror Git repositories | not declared |
| [agent_guest](roles/agent_guest/README.md) | Run queued agent jobs | Debian 12, Debian 13 |

Systems are those that the role metadata declares or a Molecule scenario runs.

The agent_guest, openhands, and verdaccio_cache roles select amd64/x64 or arm64 assets; github_runner,
github_runner_arc, openshell, agent_sandbox, git_mirror, and zot_registry use amd64 assets.

`roles/_shared` is not a role. It holds the systemd hardening template that `devpi_server`,
`openhands` and `verdaccio_cache` read by relative path.

## Tested with

- `ansible-core` 2.21 and 2.22

## Install

```yaml
collections:
  - name: https://github.com/jpe-ansible/ansible-collection-ci.git
    type: git
    version: v0
  # Not on Galaxy, so galaxy.yml cannot list them. Install them beside this collection.
  - name: https://github.com/jpe-ansible/ansible-collection-platform.git
    type: git
    version: v0
  - name: https://github.com/jpe-ansible/homelab-contracts.git#/ansible/
    type: git
    version: v5

roles:
  # Used by github_runner_arc.
  - name: xanmanning.k3s
    version: "v3.6.4"
```

To build and install locally:

```bash
ansible-galaxy collection build
ansible-galaxy collection install ./jacobpevans-ci-*.tar.gz
```

## Use

```yaml
- hosts: all
  roles:
    - role: jacobpevans.ci.github_runner
```

## Support and contributing

Report issues on [GitHub Issues](https://github.com/jpe-ansible/ansible-collection-ci/issues).
This collection follows the [Ansible Code of Conduct](https://docs.ansible.com/ansible/latest/community/code_of_conduct.html).
Releases follow semantic versioning; see [CHANGELOG.md](CHANGELOG.md) for release notes.
See the [Ansible collection contributor guide](https://docs.ansible.com/projects/ansible/latest/community/collection_contributors/collection_requirements.html)
for publishing requirements.

## License

License: Apache-2.0. See [LICENSE](LICENSE).
