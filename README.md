# ansible-collection-ci

Ansible collection for CI runners, agent sandboxes and build caches. Galaxy name: `jacobpevans.ci`.

## Roles

| Role | Purpose |
| --- | --- |
| `jacobpevans.ci.github_runner` | Ephemeral org-level GitHub Actions runners on a Docker host |
| `jacobpevans.ci.github_runner_arc` | Actions Runner Controller (gha-runner-scale-set) on a single-node k3s cluster... |
| `jacobpevans.ci.agent_sandbox` | Egress boundary and host container-egress filter for autonomous agent containers |
| `jacobpevans.ci.openhands` | OpenHands AI agent platform: the Agent Canvas install plus the agent server and... |
| `jacobpevans.ci.openshell` | OpenShell gateway that runs agent containers behind a network policy per container |
| `jacobpevans.ci.hatchet_docker` | Self-hosted Hatchet batch workflow control plane using the Hatchet dashboard and... |
| `jacobpevans.ci.opentofu_cli` | opentofu cli |
| `jacobpevans.ci.mcp_gateway` | MCP gateway (IBM mcp-context-forge) — single HTTP/SSE endpoint every MCP client... |
| `jacobpevans.ci.apt_cacher_ng` | apt cacher ng |
| `jacobpevans.ci.devpi_server` | devpi server |
| `jacobpevans.ci.verdaccio_cache` | verdaccio cache |
| `jacobpevans.ci.raw_cache` | raw cache |
| `jacobpevans.ci.zot_registry` | Deploy Zot OCI registry as a read-only pull-through cache |
| `jacobpevans.ci.git_mirror` | git mirror |
| `jacobpevans.ci.agent_guest` | Guest that runs one autonomous agent job at a time from a task queue |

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

## Licence

Apache-2.0. See [LICENSE](LICENSE).
