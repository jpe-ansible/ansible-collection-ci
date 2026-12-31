# Git mirror role

Deploys a read-only smart HTTP mirror of public GitHub repositories on a Debian LXC. `/public` serves them without a login.
A systemd timer refreshes the bare repositories every five minutes.

## Only public repositories

- The sync holds no GitHub credential. GitHub hands out public repositories only without one.
- The sync asks GitHub for the public repositories of each owner and keeps the answer for six hours. A repository that is
  not in the answer leaves the mirror at once: one that turned private, was renamed or is gone.
- A fetch that fails makes the sync fail, and the next sync asks for every list again.
- Without a complete answer the sync goes on with the kept list. When that is older than one day, it copies nothing new
  for that owner and fails.
- A copy that GitHub has not confirmed as public for one day is removed.

GitHub allows 60 such questions an hour for one address, shared by every machine behind it. An owner has at most 99
public repositories.

## Requirements

- Debian host with systemd. Git comes from the backports suite of its release, and each run installs the newest version.
- A reverse-proxy route that publishes the listener inside the network.

## Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| git_mirror_owners | [] | Required list of GitHub accounts. The default takes the owners from the older `git_mirror_installations`. |
| git_mirror_public_repositories | [] | Single public repositories, as owner/name. Each sync reads them first. |
| git_mirror_probe_repository | Empty | Public repository, as owner/name, to fetch from the mirror after the sync. |
| git_mirror_proxy_sources | [] | Required reverse-proxy listener addresses allowed through UFW. |
| git_mirror_public_port | 8080 | Backend port for /public. |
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
| git_mirror_bao_addr, git_mirror_bao_version | Empty | Required URL of the OpenBao server and release of its client. |
| git_mirror_gate_bao_role_id, git_mirror_gate_bao_secret_id | Empty | Required AppRole pair of the user that scans. |
| git_mirror_gate_rules_path | Empty | Required KV v2 data path; its field `rules` holds the private rule set. |

## Read-only and monitoring behavior

The role sets system Git configuration http.receivepack=false. The sync
wrapper exports git_mirror_sync_success and
git_mirror_sync_last_success_timestamp_seconds through the node_exporter
textfile collector.

The initial converge starts a sync and does not wait for its end. With `git_mirror_probe_repository`
set, it waits up to five minutes until that repository can be fetched. The recurring timer records failures in the metrics file
and preserves the last successful timestamp.

## Usage

```yaml
- hosts: git_mirror
  become: true
  roles:
    - role: jacobpevans.ci.git_mirror
      vars:
        git_mirror_proxy_sources: [192.0.2.10]
        git_mirror_owners: [example-org]
```
