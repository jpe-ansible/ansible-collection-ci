# Git mirror role

Deploys two read-only smart HTTP repositories on a Debian LXC:

- /public serves public repositories for the approved GitHub owners without credentials.
- /all serves public repositories and private repositories for configured owners.
  Its separate listener requires HTTP basic authentication.

Git mirrors are bare repositories refreshed every five minutes by a systemd timer.
The sync unit requests short-lived, read-only GitHub App installation tokens
from OpenBao for each configured owner. Tokens are passed to Git as process-only
HTTP headers; clone URLs and repository configuration remain credential-free.

## Requirements

- Debian-based host with systemd.
- A read-only OpenBao AppRole for the sync agent, with access to the configured GitHub installation-token permission sets.
- A password for the protected HTTP basic-auth account.
- Reverse-proxy routes that publish the two listeners separately, with /all limited to trusted client networks.

## Repository owners

The GitHub installation must expose only the approved repository owners. The
role also filters API results against its owner list and keeps private
repositories only for the configured accounts.

## Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| git_mirror_bao_addr | Empty | Required URL of the OpenBao server. |
| git_mirror_bao_version | Empty | Required OpenBao release for the client package. |
| git_mirror_bao_role_id, git_mirror_bao_secret_id | Empty | Required AppRole pair of the sync agent. |
| git_mirror_installations | [] | Required list of `owner`, `token_path` and `private_for_all`. |
| git_mirror_probe_repository | Empty | Public repository, as owner/name, to fetch from both trees after the sync. |
| git_mirror_all_username | mirror | Basic-auth username for /all. |
| git_mirror_all_password | Empty | Required password for /all. |
| git_mirror_proxy_sources | [] | Required reverse-proxy listener addresses allowed through UFW. |
| git_mirror_public_port | 8080 | Backend port for /public. |
| git_mirror_all_port | 8081 | Backend port for authenticated /all. |
| git_mirror_sync_interval | 5m | Systemd refresh cadence. |

## Read-only and monitoring behavior

The role sets system Git configuration http.receivepack=false. Apache serves
the public and authenticated roots from separate virtual hosts. The sync
wrapper exports git_mirror_sync_success and
git_mirror_sync_last_success_timestamp_seconds through the node_exporter
textfile collector.

The initial converge performs a sync. With `git_mirror_probe_repository` set, it also
fetches that repository from both trees. The recurring timer records failures in the metrics file
and preserves the last successful timestamp.

## Example

```yaml
- hosts: git_mirror
  become: true
  roles:
    - role: jacobpevans.ci.git_mirror
      vars:
        git_mirror_bao_addr: https://openbao.example.test
        git_mirror_bao_version: 2.7.3
        git_mirror_bao_role_id: "{{ vaulted_role_id }}"
        git_mirror_bao_secret_id: "{{ vaulted_secret_id }}"
        git_mirror_all_password: "{{ vaulted_password }}"
        git_mirror_proxy_sources: [192.0.2.10]
        git_mirror_installations:
          - owner: example-org
            token_path: github/token/example-org
            private_for_all: false
```
