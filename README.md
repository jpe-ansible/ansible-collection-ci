# ansible-collection-ci

Ansible collection for CI runners, agent sandboxes and build caches. Galaxy name: `jpe_ansible.ci`.

## Roles

| Role | Purpose |
| --- | --- |
| `jpe_ansible.ci.github_runner` | Ephemeral org-level GitHub Actions runners on a Docker host |
| `jpe_ansible.ci.github_runner_arc` | >- |
| `jpe_ansible.ci.agent_sandbox` | Egress boundary and host container-egress filter for autonomous agent containers |
| `jpe_ansible.ci.openhands` | >- |
| `jpe_ansible.ci.hatchet_docker` | >- |
| `jpe_ansible.ci.opentofu_cli` | opentofu cli |
| `jpe_ansible.ci.mcp_gateway` | >- |
| `jpe_ansible.ci.apt_cacher_ng` | apt cacher ng |
| `jpe_ansible.ci.devpi_server` | devpi server |
| `jpe_ansible.ci.verdaccio_cache` | verdaccio cache |
| `jpe_ansible.ci.raw_cache` | raw cache |
| `jpe_ansible.ci.zot_registry` | Deploy Zot OCI registry as a pull-through cache and private registry |
| `jpe_ansible.ci.git_mirror` | git mirror |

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
    - role: jpe_ansible.ci.github_runner
```

## Licence

Apache-2.0. See [LICENSE](LICENSE).
