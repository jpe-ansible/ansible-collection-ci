# herdr_remote

Configures the herdr-remote relay environment and checks its service after
deployment. The caller supplies its flake reference, system attribute,
hostname, allowed runtime targets and optional credentials.

## Installation

    - hosts: all
      roles:
        - role: jacobpevans.ci.herdr_remote
      vars:
        herdr_remote_flake_ref: "{{ caller_flake_reference }}"
        herdr_remote_host_attr: "{{ caller_system_attribute }}"
        herdr_remote_hostname: "{{ caller_relay_hostname }}"
        herdr_remote_remotes: "{{ caller_runtime_targets }}"

The caller must provide all four values shown above. The relay rejects browser
origins that are not listed by herdr_remote_trusted_origins. A non-loopback
bind requires herdr_remote_relay_token.

The role calls jacobpevans.platform.nixos_deploy. The platform collection
release that provides this role must be available before deploying this role.

## Variables

| Variable | Required | Purpose |
| --- | --- | --- |
| herdr_remote_flake_ref | Yes | Flake reference used for deployment. |
| herdr_remote_host_attr | Yes | System attribute selected from the flake. |
| herdr_remote_hostname | Yes | Hostname used to construct the default trusted origin. |
| herdr_remote_remotes | Yes | Comma-separated runtime targets. |
| herdr_remote_trusted_origins | No | Allowed browser origins; defaults from the hostname. |
| herdr_remote_relay_token | No | Optional bearer credential for non-loopback binds. |
| herdr_remote_tunnel_enabled | No | Enables the optional tunnel. |
| herdr_remote_extra_env | No | Additional relay environment values. |
| herdr_remote_deploy_enabled | No | Enables deployment and runtime checks. |

Other variables set the bind address, port, file paths and ownership. Their
descriptions are listed in meta/argument_specs.yml.
