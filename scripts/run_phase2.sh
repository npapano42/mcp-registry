#!/usr/bin/env bash
# Phase 2: Agent → agentgateway → (gateway queries registry + proxies) → MCP Server
#
# Architecture:
#   1. Registry (:8080) lists the weather MCP server
#   2. Gateway startup queries the registry and generates its config
#   3. agentgateway (:3000) proxies MCP traffic to :8000 (discovered from registry)
#   4. Agent connects ONLY to the gateway — no registry lookup in agent code

set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
info()  { echo -e "${GREEN}[phase2]${NC} $*"; }
error() { echo -e "${RED}[phase2]${NC} $*"; }

cleanup() {
  info "Shutting down..."
  kill "$REGISTRY_PID" "$MCP_PID" "$GW_PID" 2>/dev/null || true
}
trap cleanup EXIT

# ── 1. Check agentgateway ────────────────────────────────────────────────────
# Add ~/.local/bin to PATH so a user-local install is always found.
export PATH="$HOME/.local/bin:$PATH"

if ! command -v agentgateway &>/dev/null; then
  info "agentgateway not found — downloading binary to ~/.local/bin ..."
  ARCH=""
  case "$(uname -m)" in
    arm64|aarch64) ARCH="darwin-arm64" ;;
    x86_64)        ARCH="darwin-amd64" ;;
    *)             error "Unsupported arch: $(uname -m)"; exit 1 ;;
  esac
  mkdir -p "$HOME/.local/bin"
  curl -sL "https://github.com/agentgateway/agentgateway/releases/download/v1.3.0/agentgateway-${ARCH}" \
    -o "$HOME/.local/bin/agentgateway"
  chmod +x "$HOME/.local/bin/agentgateway"
  info "agentgateway installed at ~/.local/bin/agentgateway"
fi
info "agentgateway: $(agentgateway --version 2>&1 | python3 -c 'import sys,json; print(json.load(sys.stdin).get(\"version\",\"?\"))' 2>/dev/null || echo ok)"

# ── 2. Start the MCP registry ────────────────────────────────────────────────
info "Starting MCP registry on :8080..."
SEED_FILE="$REPO_ROOT/registry/seed/weather-server.json" \
  PORT=8080 \
  python3 "$REPO_ROOT/registry/server.py" &
REGISTRY_PID=$!

info "Waiting for registry..."
MAX=15; ATTEMPTS=0
until curl -sf http://localhost:8080/v0/servers >/dev/null 2>&1; do
  ATTEMPTS=$((ATTEMPTS + 1))
  [ "$ATTEMPTS" -ge "$MAX" ] && error "Registry did not start." && exit 1
  sleep 1
done
info "Registry is up."

# ── 3. Start the MCP server ──────────────────────────────────────────────────
info "Syncing mcp_server..."
(cd mcp_server && uv sync -q)

info "Starting Weather MCP server on :8000..."
(cd mcp_server && uv run python -m weather_mcp.server) &
MCP_PID=$!

info "Waiting for MCP server..."
MAX=20; ATTEMPTS=0
until curl -sf http://localhost:8000/health >/dev/null 2>&1; do
  ATTEMPTS=$((ATTEMPTS + 1))
  [ "$ATTEMPTS" -ge "$MAX" ] && error "MCP server not ready." && exit 1
  sleep 1
done
info "MCP server is up."

# ── 4. Gateway: query registry → generate config → start ────────────────────
info "Generating gateway config from registry..."
python3 scripts/gen_gateway_config.py \
  --registry http://localhost:8080 \
  --out gateway/config.yaml \
  --port 3000

echo -e "\n${YELLOW}Generated gateway/config.yaml:${NC}"
cat gateway/config.yaml
echo ""

info "Starting agentgateway on :3000..."
agentgateway -f gateway/config.yaml &
GW_PID=$!

info "Waiting for agentgateway..."
MAX=20; ATTEMPTS=0
until curl -sf -X POST http://localhost:3000/mcp \
    -H "Content-Type: application/json" \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"healthcheck","version":"1.0"}}}' \
    >/dev/null 2>&1; do
  ATTEMPTS=$((ATTEMPTS + 1))
  [ "$ATTEMPTS" -ge "$MAX" ] && error "agentgateway not ready." && exit 1
  sleep 1
done
info "agentgateway is up."

# ── 5. Run the agent (fixed gateway URL — no registry lookup) ────────────────
info "Syncing agent..."
(cd agent && uv sync -q)

info "Running the weather agent demo (connecting via gateway, no registry lookup)..."
echo ""
echo -e "${YELLOW}══════════════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  Agent  →  gateway (:3000)  →  MCP server (:8000)        ${NC}"
echo -e "${YELLOW}  Gateway discovered backends from registry at startup      ${NC}"
echo -e "${YELLOW}══════════════════════════════════════════════════════════${NC}"
(cd agent && MCP_URL=http://localhost:3000/mcp uv run python -m weather_agent.main)
echo -e "${YELLOW}══════════════════════════════════════════════════════════${NC}"
echo ""
info "Demo complete. Services are still running:"
echo -e "  ${GREEN}Registry${NC}      → http://localhost:8080/v0/servers"
echo -e "  ${GREEN}MCP server${NC}    → http://localhost:8000/health"
echo -e "  ${GREEN}agentgateway${NC}  → http://localhost:3000/mcp"
echo ""
info "Open architecture.html in a browser, switch to Phase 2, then click 'Check Phase 2'."
info "Press Ctrl+C to stop all services."
wait
