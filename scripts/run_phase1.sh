#!/usr/bin/env bash
# Phase 1: Agent resolves MCP URL from registry, calls native + MCP tools.
# Agent → Registry (:8080) → resolve URL → MCP Server (:8000/mcp)

set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
info()  { echo -e "${GREEN}[phase1]${NC} $*"; }
error() { echo -e "${RED}[phase1]${NC} $*"; }

cleanup() {
  info "Shutting down..."
  kill "$REGISTRY_PID" "$MCP_PID" 2>/dev/null || true
}
trap cleanup EXIT

# ── 1. Start the lightweight MCP registry ────────────────────────────────────
info "Starting MCP registry on :8080..."
SEED_FILE="$REPO_ROOT/registry/seed/weather-server.json" \
  PORT=8080 \
  python3 "$REPO_ROOT/registry/server.py" &
REGISTRY_PID=$!

info "Waiting for registry..."
MAX=15; ATTEMPTS=0
until curl -sf http://localhost:8080/v0/servers >/dev/null 2>&1; do
  ATTEMPTS=$((ATTEMPTS + 1))
  if [ "$ATTEMPTS" -ge "$MAX" ]; then error "Registry did not start."; exit 1; fi
  sleep 1
done
info "Registry is up."

echo -e "\n${YELLOW}Registry /v0/servers:${NC}"
curl -s http://localhost:8080/v0/servers | python3 -m json.tool | head -30
echo ""

# ── 2. Start the MCP server ──────────────────────────────────────────────────
info "Syncing mcp_server dependencies..."
(cd mcp_server && uv sync -q)

info "Starting Weather MCP server on :8000..."
(cd mcp_server && uv run python -m weather_mcp.server) &
MCP_PID=$!

info "Waiting for MCP server..."
MAX=20; ATTEMPTS=0
until curl -sf http://localhost:8000/health >/dev/null 2>&1; do
  ATTEMPTS=$((ATTEMPTS + 1))
  if [ "$ATTEMPTS" -ge "$MAX" ]; then error "MCP server did not start."; exit 1; fi
  sleep 1
done
info "MCP server is up."

# ── 3. Run the agent ─────────────────────────────────────────────────────────
info "Syncing agent dependencies..."
(cd agent && uv sync -q)

info "Running the weather agent demo..."
echo ""
echo -e "${YELLOW}══════════════════════════════════════════════${NC}"
(cd agent && uv run python -m weather_agent.main)
echo -e "${YELLOW}══════════════════════════════════════════════${NC}"
echo ""
info "Demo complete. Services are still running:"
echo -e "  ${GREEN}Registry${NC}   → http://localhost:8080/v0/servers"
echo -e "  ${GREEN}MCP server${NC} → http://localhost:8000/health"
echo ""
info "Open architecture.html in a browser, then click 'Check Phase 1'."
info "Press Ctrl+C to stop all services."
wait
