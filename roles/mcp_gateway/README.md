# mcp_gateway

Installs and runs the MCP gateway (IBM `mcp-context-forge`) in a Python virtual
environment with SQLite state and a systemd unit. It exposes a single HTTP/SSE
endpoint that federates configured upstream MCP servers.

## Requirements

- Debian host with `systemd` and outbound HTTPS access to PyPI
- `dryvist.homelab.openbao_secrets` role available to validate required secrets
- Environment variables `MCP_GATEWAY_ADMIN_PASSWORD`, `MCP_GATEWAY_JWT_SECRET`
  and `MCP_GATEWAY_ENCRYPTION_SECRET` supplied at converge time

## Variables

All public variables and their defaults are documented in
[`meta/argument_specs.yml`](meta/argument_specs.yml) and defined in
[`defaults/main.yml`](defaults/main.yml).

## Usage

```yaml
- name: Deploy MCP gateway
  hosts: mcp_gateway
  become: true
  roles:
    - role: jacobpevans.ci.mcp_gateway
      vars:
        mcp_gateway_port: 4444
```

## License

Apache-2.0
