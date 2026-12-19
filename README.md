# ansible-collection-ci

Ansible collection for CI runners, agent sandboxes and build caches. Galaxy name: `jacobpevans.ci`.

## Roles

| Role | Purpose |
| --- | --- |
| `jacobpevans.ci.github_runner` | Ephemeral org-level GitHub Actions runners on a Docker host |
| `jacobpevans.ci.github_runner_arc` | >- |
| `jacobpevans.ci.agent_sandbox` | Egress boundary and host container-egress filter for autonomous agent containers |
| `jacobpevans.ci.openhands` | >- |
| `jacobpevans.ci.hatchet_docker` | >- |
| `jacobpevans.ci.opentofu_cli` | opentofu cli |
| `jacobpevans.ci.mcp_gateway` | >- |
| `jacobpevans.ci.apt_cacher_ng` | apt cacher ng |
| `jacobpevans.ci.devpi_server` | devpi server |
| `jacobpevans.ci.verdaccio_cache` | verdaccio cache |
| `jacobpevans.ci.raw_cache` | raw cache |
| `jacobpevans.ci.zot_registry` | Deploy Zot OCI registry as a pull-through cache and private registry |
| `jacobpevans.ci.git_mirror` | git mirror |

## Install

```yaml
collections:
  - name: https://github.com/jpe-ansible/ansible-collection-ci.git
    type: git
    version: v0
```

## Use

```yaml
- hosts: all
  roles:
    - role: jacobpevans.ci.github_runner
```

## Licence

Apache-2.0. See [LICENSE](LICENSE).
