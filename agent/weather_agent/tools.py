"""Native (non-MCP) tools available to the agent."""

from __future__ import annotations

from datetime import date
from typing import Annotated


def days_until(
    target_date: Annotated[str, "The target date in YYYY-MM-DD format."],
) -> str:
    """Return the number of calendar days from today until the given date."""
    today = date.today()
    target = date.fromisoformat(target_date)
    delta = (target - today).days
    return f"There are {delta} days until {target_date}."
