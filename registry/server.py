#!/usr/bin/env python3
"""Minimal MCP registry server for local development.

Serves GET /v0/servers in the same JSON format as the official
modelcontextprotocol/registry so the agent code is unchanged.
No auth, no database — reads a seed JSON file on each request.

Usage:
    python registry/server.py
    SEED_FILE=registry/seed/weather-server.json PORT=8080 python registry/server.py
"""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

SEED_FILE = Path(os.getenv("SEED_FILE", "registry/seed/weather-server.json"))
PORT = int(os.getenv("PORT", "8080"))


class RegistryHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/v0/servers"):
            servers_raw = json.loads(SEED_FILE.read_text())
            # Wrap each entry the same way the official registry does:
            # { "server": <ServerJSON>, "_meta": {} }
            servers = [{"server": s, "_meta": {}} for s in servers_raw]

            # Optional: filter by ?search= query param (mirrors official API)
            params = parse_qs(parsed.query)
            search = params.get("search", [None])[0]
            if search:
                servers = [
                    s for s in servers
                    if search.lower() in s["server"].get("name", "").lower()
                    or search.lower() in s["server"].get("description", "").lower()
                ]

            body = json.dumps({
                "servers": servers,
                "metadata": {"count": len(servers)},
            }).encode()

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def log_message(self, fmt, *args):
        print(f"[registry] {self.address_string()} {fmt % args}")


if __name__ == "__main__":
    httpd = HTTPServer(("0.0.0.0", PORT), RegistryHandler)
    print(f"[registry] MCP registry listening on http://0.0.0.0:{PORT}")
    print(f"[registry] serving seed from {SEED_FILE.resolve()}")
    httpd.serve_forever()
