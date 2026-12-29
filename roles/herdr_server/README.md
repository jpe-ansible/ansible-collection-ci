# herdr_server

Configures the herdr server's environment files and checks the server and
companion service after deployment. Secret values stay in mode-0600 files.

## Installation

    - hosts: all
      roles:
        - role: jacobpevans.ci.herdr_server
      vars:
        herdr_server_flake_ref: "{{ caller_flake_reference }}"
        herdr_server_host_attr: "{{ caller_system_attribute }}"
        herdr_server_model_base_url: "{{ caller_model_base_url }}"

The caller must provide the flake reference, system attribute and model base
URL. The caller supplies credentials and Slack settings through the role
variables when those services are enabled.

The role calls jacobpevans.platform.nixos_deploy. The platform collection
release that provides this role must be available before deploying this role.

## Variables

| Variable | Required | Purpose |
| --- | --- | --- |
| herdr_server_flake_ref | Yes | Flake reference used for deployment. |
| herdr_server_host_attr | Yes | System attribute selected from the flake. |
| herdr_server_model_base_url | Yes | Base URL used by the agent CLIs. |
| herdr_server_model_api_key | No | Optional credential for model requests. |
| herdr_server_anthropic_api_key | No | Optional direct provider credential. |
| herdr_server_openai_api_key | No | Optional direct provider credential. |
| herdr_server_hail_slack_bot_token | No | Bridge bot credential. The bridge is configured only when both credentials are given. |
| herdr_server_hail_slack_app_token | No | Bridge app credential. |
| herdr_server_hail_slack_channel | No | Optional bridge channel. |
| herdr_server_hail_slack_allowed_users | No | Optional comma-separated member allowlist. |
| herdr_server_extra_env | No | Additional server environment values. |
| herdr_server_hail_extra_env | No | Additional bridge environment values. |
| herdr_server_deploy_enabled | No | Enables deployment and runtime checks. |

Other variables set file paths, ownership and the companion service check.
Their descriptions are listed in meta/argument_specs.yml.
