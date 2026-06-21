"""LLM client factory — reads MODEL_PROVIDER from the environment."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the repo root (three levels up from this file:
#   weather_agent/llm.py → weather_agent/ → agent/ → repo root)
_ENV_PATH = Path(__file__).parent.parent.parent / ".env"
load_dotenv(_ENV_PATH, override=False)


def build_client():  # type: ignore[return]
    """Return an Agent Framework chat client based on MODEL_PROVIDER."""
    provider = os.getenv("MODEL_PROVIDER", "").lower()

    if provider == "anthropic":
        from agent_framework.anthropic import AnthropicClient

        model = os.getenv("ANTHROPIC_CHAT_MODEL_ID") or "claude-sonnet-4-6"
        print(f"[llm] using AnthropicClient model={model}")
        return AnthropicClient(model=model)

    # Default: OpenAI-compatible path (covers "local", "openai", or anything else)
    from agent_framework.openai import OpenAIChatClient

    model = os.getenv("OPENAI_RESPONSES_MODEL_ID") or "gpt-4o-mini"
    print(f"[llm] using OpenAIChatClient model={model}")
    return OpenAIChatClient(model=model)
