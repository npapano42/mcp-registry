"""Registry client — resolves a weather MCP server URL from the self-hosted registry."""

from __future__ import annotations

import httpx


async def resolve_weather_server(registry_url: str = "http://localhost:8080") -> str:
    """Fetch the registry server list and return the URL of the weather MCP server.

    Finds the first server whose name contains "weather"; falls back to the first
    entry if none match by name.

    Args:
        registry_url: Base URL of the registry (no trailing slash).

    Returns:
        The MCP server URL (e.g. ``http://localhost:3000/mcp``).
    """
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{registry_url}/v0/servers")
        response.raise_for_status()
        servers = response.json()

    # servers may be a list or a dict with a "servers" key
    if isinstance(servers, dict):
        servers = servers.get("servers", [])

    if not servers:
        raise RuntimeError(f"Registry at {registry_url} returned no servers.")

    # Each entry is { "server": { "name": ..., "remotes": [...] }, "_meta": ... }
    # Unwrap to the inner server object.
    def _inner(entry: dict) -> dict:
        return entry.get("server", entry)  # graceful fallback if already flat

    # Prefer a server whose name contains "weather"
    server = next(
        (
            _inner(s)
            for s in servers
            if "weather" in _inner(s).get("name", "").lower()
        ),
        _inner(servers[0]),
    )

    remotes = server.get("remotes", [])
    if not remotes:
        raise RuntimeError(
            f"Server '{server.get('name')}' has no remotes configured in the registry."
        )

    url: str = remotes[0]["url"]
    print(f"[registry] resolved → {url}")
    return url
