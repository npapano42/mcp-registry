"""Weather MCP server — serves get_weather(city) over Streamable HTTP on :8000/mcp."""
import logging
from typing import Annotated

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.cors import CORSMiddleware

logger = logging.getLogger(__name__)

mcp = MCPServer(
    name="weather-mcp",
    title="Weather MCP Server",
    description="Provides current weather data via open-meteo (no API key required).",
)

WMO_DESCRIPTIONS = {
    0: "Clear sky",
    1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    95: "Thunderstorm",
}


@mcp.tool()
async def get_weather(
    city: Annotated[str, "The city name to get weather for (e.g. 'Paris', 'Tokyo')."],
) -> str:
    """Get the current weather conditions for a city using the open-meteo API."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Step 1: geocode the city name → lat/lon
        geo_resp = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "en", "format": "json"},
        )
        geo_resp.raise_for_status()
        geo_data = geo_resp.json()

        if not geo_data.get("results"):
            return f"Could not find location: {city}"

        loc = geo_data["results"][0]
        lat, lon = loc["latitude"], loc["longitude"]
        display_name = f"{loc['name']}, {loc.get('country', '')}"

        # Step 2: fetch current weather
        wx_resp = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,wind_speed_10m,weather_code",
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
            },
        )
        wx_resp.raise_for_status()
        wx = wx_resp.json()["current"]

        temp = wx["temperature_2m"]
        wind = wx["wind_speed_10m"]
        code = wx["weather_code"]
        description = WMO_DESCRIPTIONS.get(code, f"Unknown conditions (code {code})")

        return (
            f"Current weather in {display_name}: {description}. "
            f"Temperature: {temp}°C. Wind speed: {wind} km/h."
        )


if __name__ == "__main__":
    import json
    import uvicorn

    _HEALTH_BODY = json.dumps(
        {"status": "ok", "server": "weather-mcp", "tools": ["get_weather"]}
    ).encode()

    class HealthMiddleware:
        """Intercept GET /health; pass everything else (incl. lifespan) to mcp_asgi.

        Starlette's Mount does NOT forward lifespan events to sub-apps, which
        prevents streamable_http_manager from initializing its task group.
        A plain ASGI wrapper avoids that problem.
        """
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            if scope["type"] == "http" and scope.get("path") in ("/health", "/health/"):
                await send({
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(_HEALTH_BODY)).encode()),
                    ],
                })
                await send({"type": "http.response.body", "body": _HEALTH_BODY, "more_body": False})
            else:
                await self.app(scope, receive, send)

    # Disable DNS rebinding protection — agentgateway strips the port from the
    # Host header when proxying (sends "localhost" instead of "localhost:8000"),
    # which the default allowed_hosts pattern "localhost:*" doesn't match.
    mcp_asgi = mcp.streamable_http_app(
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)
    )
    app = CORSMiddleware(
        HealthMiddleware(mcp_asgi),
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    print("Starting Weather MCP server on http://0.0.0.0:8000/mcp")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
