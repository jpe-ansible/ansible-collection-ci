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
| git_mirror_public_repositories | [] | Single public repositories of other owners, as owner/name, read without a token into /public only. |
| git_mirror_probe_repository | Empty | Public repository, as owner/name, to fetch from both trees after the sync. |
| git_mirror_all_username | mirror | Basic-auth username for /all. |
| git_mirror_all_password | Empty | Required password for /all. |
| git_mirror_proxy_sources | [] | Required reverse-proxy listener addresses allowed through UFW. |
| git_mirror_public_port | 8080 | Backend port for /public. |
| git_mirror_all_port | 8081 | Backend port for authenticated /all. |
| git_mirror_sync_interval | 5m | Systemd refresh cadence. |

## Gate for pushes

`git_mirror_gate_repositories` adds a second tree that accepts pushes over SSH and is the only way to a pull request:

1. Every fetch and push first updates the repository's default branch from GitHub. Without GitHub there is no answer.
2. A push hands over one new branch `openhands/vikunja-<task>-<attempt>` with one commit on the default branch. The
   commit's message is the title and the text of the pull request.
3. The hook refuses binary files, NUL bytes, lines over 10,000 characters, links, mode changes, `.github/` and scanner
   settings. It passes the title, the message, the paths and the added lines to gitleaks with a public and a private rule
   set, each file with and without its name. A refusal names the place and the rule's description.
4. `git-gate-publish <owner/name> <task> <commit>` takes only a commit that was accepted for this task and scans it again.
   It hands the files to GitHub, compares them, lets GitHub make and sign the commit and opens the pull request.
5. A later attempt continues the task's branch `agent/vikunja-<task>` and takes a newer default branch in as a merge. The
   publisher stops when the branch's last commit is not its own. It keeps its commits in `published` beside the rules.

The user that takes the push holds neither the rules nor a token. The role adds this user and root to sshd's `AllowUsers`.

Each rule set must contain a rule `git-gate-control` that finds this name: the scan refuses everything when a rule set does
not find it. The private one needs at least one more rule.

| Variable | Default | Purpose |
| --- | --- | --- |
| git_mirror_gate_repositories | [] | Public repositories, as owner/name. Empty leaves the gate out. |
| git_mirror_gate_authorized_keys, git_mirror_gate_sources | [] | Required keys that may push and their addresses. |
| git_mirror_gate_bao_role_id, git_mirror_gate_bao_secret_id | Empty | Required AppRole pair of the user that scans. |
| git_mirror_gate_rules_path | Empty | Required KV v2 data path; its field `rules` holds the private rule set. |

## Read-only and monitoring behavior

The role sets system Git configuration http.receivepack=false. Apache serves
the public and authenticated roots from separate virtual hosts. The sync
wrapper exports git_mirror_sync_success and
git_mirror_sync_last_success_timestamp_seconds through the node_exporter
textfile collector.

The initial converge starts a sync and does not wait for its end. With `git_mirror_probe_repository`
set, it waits up to five minutes per tree until that repository can be fetched. The recurring timer records failures in the metrics file
and preserves the last successful timestamp.

## Usage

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
