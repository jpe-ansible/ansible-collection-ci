# openshell

Runs the [OpenShell](https://github.com/ai-openshell/openshell) gateway, which
starts agent containers behind a per-container network policy. The role installs
the pinned Debian package and a kernel from Debian backports, and runs the
packaged systemd user service as the `openshell` account. The gateway listens on
loopback only and uses Docker as its container engine.

## Installation

Set `openshell_enabled: true` for a host and call the role:

```yaml
- hosts: all
  roles:
    - role: jacobpevans.ci.openshell
```

The upstream deployment sets the flag for hosts in
[`agent_sandbox_host`](https://github.com/dryvist/ansible-proxmox-apps/tree/e279eec418c093bedf50c0acede805cf3fbbd3e3/inventory)
and runs the
[site play](https://github.com/dryvist/ansible-proxmox-apps/blob/e279eec418c093bedf50c0acede805cf3fbbd3e3/playbooks/site/03-notifications-and-core-apps.yml)
with the `openshell` tag.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `openshell_enabled` | `false` | Installs the gateway on this host. |
| `openshell_version` | `0.1.12` | Exact OpenShell release. |
| `openshell_deb_sha256` | release checksum | Checksum of the amd64 package. |
| `openshell_release_base_url` | raw cache, else GitHub | Origin of the release files. |
| `openshell_kernel_version` | `6.12.*` | Kernel from Debian backports. Sandboxes need Linux 6.2 or newer. |
| `openshell_user` | `openshell` | Account that runs the gateway. |
| `openshell_home` | `/var/lib/openshell` | Home, configuration and state of that account. |
| `openshell_log_dir` | `/var/log/openshell` | Structured log of the gateway's own events. |
| `openshell_gateway_url` | `https://127.0.0.1:17670` | Address of the gateway. |

## Usage

- A new kernel takes effect at the next boot. The role never reboots the host.
- A changed package or configuration restarts the gateway. A restart stops the
  running sandboxes.
- Work that must outlive a sandbox belongs in a named Docker volume with the
  `openshell.ai/sandbox-attachable` label. Folders of the VM cannot be mounted.
- The account is in the `docker` group, which gives it full control of the host.
