#!/usr/bin/env python3
"""Query the local MCP registry and generate an agentgateway config.yaml.

The gateway is the "smart" piece in Phase 2: it reads the registry at startup
and builds its backend list from whatever MCP servers are registered there.
The agent itself only knows the gateway URL.

Usage:
    python scripts/gen_gateway_config.py \
        --registry http://localhost:8080 \
        --out gateway/config.yaml \
        --port 3000
"""
import argparse
import json
import sys
from urllib.request import urlopen
from urllib.error import URLError

YAML_TEMPLATE = """\
# Auto-generated from MCP registry at {registry_url}
# Do not edit manually — regenerate with scripts/gen_gateway_config.py

binds:
  - port: {port}
    listeners:
      - routes:
          - policies:
              cors:
                allowOrigins:
                  - "*"
                allowHeaders:
                  - mcp-protocol-version
                  - content-type
                  - cache-control
            backends:
              - mcp:
                  targets:
{targets}
"""

TARGET_TEMPLATE = """\
                    - name: {name}
                      mcp:
                        host: {url}
"""


def fetch_servers(registry_url: str) -> list[dict]:
    url = f"{registry_url.rstrip('/')}/v0/servers"
    try:
        with urlopen(url, timeout=5) as resp:
            data = json.loads(resp.read())
    except URLError as exc:
        print(f"[gen-config] ERROR: could not reach registry at {url}: {exc}", file=sys.stderr)
        sys.exit(1)

    servers = data if isinstance(data, list) else data.get("servers", [])
    return servers


def build_targets(servers: list[dict]) -> str:
    targets = []
    for entry in servers:
        server = entry.get("server", entry)
        name = server.get("name", "unknown").replace("/", "-").replace(".", "-")
        remotes = server.get("remotes", [])
        if not remotes:
            continue
        url = remotes[0]["url"]
        targets.append(TARGET_TEMPLATE.format(name=name, url=url))
        print(f"[gen-config]   + {name} → {url}")
    return "".join(targets)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate agentgateway config from MCP registry")
    parser.add_argument("--registry", default="http://localhost:8080")
    parser.add_argument("--out", default="gateway/config.yaml")
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()

    print(f"[gen-config] querying registry at {args.registry}...")
    servers = fetch_servers(args.registry)
    print(f"[gen-config] found {len(servers)} server(s)")

    targets = build_targets(servers)
    if not targets:
        print("[gen-config] WARNING: no servers with remotes found — gateway will have no backends", file=sys.stderr)
        targets = "        [] # no backends discovered\n"

    config = YAML_TEMPLATE.format(
        registry_url=args.registry,
        port=args.port,
        targets=targets,
    )

    with open(args.out, "w") as f:
        f.write(config)
    print(f"[gen-config] wrote {args.out}")


if __name__ == "__main__":
    main()
