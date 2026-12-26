# raw_cache

Runs a native Nginx cache for configured HTTPS download origins. Requests use
`/<name>/<upstream-path>`; HTTPS redirects are followed inside Nginx. Responses
with a version in their path are stored permanently under that request path;
other responses use a bounded Nginx cache keyed by the complete upstream URL.
Logs go to journald through the local syslog socket.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `raw_cache_port` | `8080` | Listening TCP port. |
| `raw_cache_cache_max_size` | `20g` | Nginx cache size ceiling. |
| `raw_cache_cache_dir` | `/var/cache/raw-cache` | Root for bounded metadata cache and persistent versioned files. |
| `raw_cache_upstreams` | GitHub raw, GitHub releases, Hermes assets, Node.js releases, Nix binary cache | Named HTTPS origins served by this cache. |
| `raw_cache_resolvers` | `ansible_dns.nameservers` | DNS servers used for redirect targets. |

A Nix client can use the `nixos_cache` upstream as a substituter by adding
`http://<cache host>:8080/nixos_cache` to `substituters`.

The role installs nginx from the stable `nginx.org` Debian repository for
bookworm or trixie and checks the repository signing key fingerprint. It keeps
the version that is installed; the regular package upgrade moves it.
