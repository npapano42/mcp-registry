"""Entry point for the weather agent demo.

Run with:
    python -m weather_agent.main
"""

from __future__ import annotations

import asyncio

from agent_framework import Agent, MCPStreamableHTTPTool

from .llm import build_client
from .registry_client import resolve_weather_server
from .tools import days_until

DEMO_PROMPT = (
    "I land in Paris on 2026-07-01. "
    "How many days until I arrive, and what is the current weather there right now?"
)


async def main() -> None:
    # Phase 1: resolve from registry. Phase 2: MCP_URL env var points directly at gateway.
    import os
    mcp_url = os.getenv("MCP_URL") or await resolve_weather_server()
    if os.getenv("MCP_URL"):
        print(f"[agent] using MCP_URL={mcp_url} (gateway mode — no registry lookup)")

    # 2. Build the LLM client
    client = build_client()

    # 3. Connect to the MCP server and run the agent
    mcp = MCPStreamableHTTPTool(name="weather-mcp", url=mcp_url)

    async with mcp:
        print(f"[mcp] connected to {mcp_url}")

        agent = Agent(
            client=client,
            instructions="You are a helpful travel assistant.",
            tools=[days_until, mcp],
        )

        print(f"\n[agent] prompt → {DEMO_PROMPT}\n")
        result = await agent.run(DEMO_PROMPT)

    print("\n[agent] final answer:")
    print(result.text if hasattr(result, "text") else str(result))


if __name__ == "__main__":
    asyncio.run(main())
