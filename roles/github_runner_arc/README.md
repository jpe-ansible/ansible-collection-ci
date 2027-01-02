# github_runner_arc

Autoscaling, ephemeral GitHub Actions runners on one host. The role installs a single-node k3s cluster and
Actions Runner Controller (ARC), GitHub's Kubernetes operator for self-hosted runners.

## What the role does

1. Checks the GitHub target, the credentials and the scale set list.
2. Checks that the parent of the k3s data directory is not on the root filesystem.
3. Installs k3s, the Python Kubernetes client and Helm.
4. Creates the namespaces and the Secret with the GitHub credentials.
5. Installs the ARC controller and one Helm release per scale set.
6. Waits until every scale set has a running listener pod.
7. Exposes the listener metrics on a fixed node port.

Each runner pod runs its own Docker daemon in a **privileged** container. Use a host that you trust with the jobs it runs.

## Requirements

- A Debian host (bookworm or trixie) on x86-64. The role downloads the `linux-amd64` build of Helm.
- Root privileges, for example `become: true` on the play.
- A separate filesystem mounted at or above the parent of `github_runner_arc_data_dir` (default parent: `/var/lib/docker`).
  The role does not create this mount.
- The `kubernetes.core` collection and the k3s role, at the versions pinned in the collection's `requirements.yml`.
- Outbound HTTPS to GitHub, the Helm download site and the container registries.
- Credentials for one of the two modes below.

| Mode | Selected by | Credentials |
| --- | --- | --- |
| Organization | `github_runner_arc_enterprise_name` is empty | GitHub App id, installation id and private key |
| Enterprise | `github_runner_arc_enterprise_name` is set | An `ACCESS_TOKEN=` line in `github_runner_arc_token_env_file` on the host |

Use a GitHub App that serves ARC only and holds only the self-hosted runners permission.
Its key is stored in the cluster that runs the privileged job pods.

## Main variables

`meta/argument_specs.yml` describes every variable.

| Variable | Default | Purpose |
| --- | --- | --- |
| `github_runner_arc_enabled` | `false` | Runs the role on this host |
| `github_runner_arc_org` | `github_runner_org` | Organization to register with |
| `github_runner_arc_enterprise_name` | `""` | Enterprise to register with; selects enterprise mode |
| `github_runner_arc_group` | `github_runner_group` | Runner group of the default scale set |
| `github_runner_arc_labels` | `github_runner_labels` | Comma-separated `runs-on` labels of the default scale set |
| `github_runner_arc_app_id` | `""` | GitHub App id |
| `github_runner_arc_installation_id` | `""` | GitHub App installation id |
| `github_runner_arc_app_private_key` | `""` | GitHub App private key |
| `github_runner_arc_token_env_file` | beside `github_runner_token_env_file` | Token file for enterprise mode |
| `github_runner_arc_data_dir` | `/var/lib/docker/k3s` | k3s data directory |
| `github_runner_arc_min_runners` | `1` | Idle runners kept ready |
| `github_runner_arc_max_runners` | `3` | Largest number of runners |
| `github_runner_arc_runner_image` | `ghcr.io/actions/actions-runner:latest` | Runner container image |
| `github_runner_arc_runner_memory_request` | `3Gi` | Memory request of a runner container |
| `github_runner_arc_runner_memory_limit` | `4Gi` | Memory limit of a runner container |
| `github_runner_arc_scale_sets` | one scale set | Full list of scale sets |
| `github_runner_arc_listener_metrics_node_port` | `30880` | Node port of the listener metrics |
| `github_runner_arc_registry_mirror` | `""` | Host and port of a Docker Hub mirror |
| `github_runner_arc_pypi_index_url` | `""` | URL of a PyPI mirror for jobs |
| `github_runner_arc_tofu_plugin_cache_path` | `/var/cache/tofu-plugins` | Host directory that keeps OpenTofu providers between jobs |

The scheduler places pods by memory request. For all scale sets together, keep the sum of `max_runners` times the memory
request below the memory of the host.

## Usage

An example play with two scale sets. Put the collection's namespace and name before the role name when the play is outside the collection.

```yaml
- hosts: arc_hosts
  become: true
  roles:
    - role: github_runner_arc
      vars:
        github_runner_arc_enabled: true
        github_runner_arc_org: example-org
        github_runner_arc_app_id: "{{ vault_arc_app_id }}"
        github_runner_arc_installation_id: "{{ vault_arc_installation_id }}"
        github_runner_arc_app_private_key: "{{ vault_arc_app_private_key }}"
        github_runner_arc_registry_mirror: registry.example.test:5000
        github_runner_arc_scale_sets:
          - name: arc-general
            release_name: arc-general
            group: Default
            labels: self-hosted,Linux,X64
            min_runners: 1
            max_runners: 3
          - name: arc-heavy
            release_name: arc-heavy
            group: Default
            labels: heavy
            min_runners: 0
            max_runners: 1
            memory_request: 8Gi
            memory_limit: 12Gi
            work_volume:
              sizeLimit: 40Gi
```

## Switch it off

Set `github_runner_arc_enabled: false`, which is the default. The role then skips every task.

This does not remove an existing installation: k3s and the runners keep running. To remove the runners, uninstall
the Helm releases on the host. Uninstall every scale set before the controller:

```shell
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
helm uninstall --namespace arc-runners arc-runner-set
helm uninstall --namespace arc-systems arc-controller
```

The commands use the default names. The same applies to a scale set that you delete from
`github_runner_arc_scale_sets`: its Helm release stays until you uninstall it.
