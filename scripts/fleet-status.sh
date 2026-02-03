#!/bin/bash
#
# SwarmOrb Fleet Status Check
# Checks health of all deployed Bees
#
# Usage: ./fleet-status.sh [nodes-file]
#        ./fleet-status.sh              # Uses default nodes.txt
#

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NODES_FILE="${1:-${SCRIPT_DIR}/nodes.txt}"
SWARMORB_PORT="8430"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
GRAY='\033[0;90m'
NC='\033[0m'

if [ ! -f "$NODES_FILE" ]; then
    echo -e "${RED}Error: Nodes file not found: ${NODES_FILE}${NC}"
    echo "Create nodes.txt or specify a file: ./fleet-status.sh <nodes-file>"
    exit 1
fi

echo -e "${BLUE}═══════════════════════════════════════════════════════════════════════${NC}"
echo -e "${BLUE}  SwarmOrb Fleet Status${NC}"
echo -e "${BLUE}═══════════════════════════════════════════════════════════════════════${NC}"
echo ""
printf "${GRAY}%-12s %-18s %-10s %-10s %s${NC}\n" "NODE" "IP" "STATUS" "LATENCY" "VERSION"
echo -e "${GRAY}─────────────────────────────────────────────────────────────────────────${NC}"

ONLINE=0
OFFLINE=0
TOTAL=0

while IFS=' ' read -r NODE_ID NODE_IP || [ -n "$NODE_ID" ]; do
    # Skip comments and empty lines
    [[ "$NODE_ID" =~ ^#.*$ ]] && continue
    [[ -z "$NODE_ID" ]] && continue

    TOTAL=$((TOTAL + 1))

    # Health check with timing
    START=$(date +%s%N)
    HEALTH=$(curl -s --connect-timeout 2 --max-time 5 "http://${NODE_IP}:${SWARMORB_PORT}/health" 2>/dev/null)
    END=$(date +%s%N)

    if echo "$HEALTH" | grep -q "ok"; then
        LATENCY=$(( (END - START) / 1000000 ))
        VERSION=$(echo "$HEALTH" | grep -o '"version":"[^"]*"' | cut -d'"' -f4)
        printf "${GREEN}%-12s${NC} %-18s ${GREEN}%-10s${NC} %-10s %s\n" "$NODE_ID" "$NODE_IP" "ONLINE" "${LATENCY}ms" "$VERSION"
        ONLINE=$((ONLINE + 1))
    else
        printf "${RED}%-12s${NC} %-18s ${RED}%-10s${NC} %-10s %s\n" "$NODE_ID" "$NODE_IP" "OFFLINE" "-" "-"
        OFFLINE=$((OFFLINE + 1))
    fi

done < "$NODES_FILE"

echo -e "${GRAY}─────────────────────────────────────────────────────────────────────────${NC}"
echo ""
echo -e "  Total: ${TOTAL}  ${GREEN}Online: ${ONLINE}${NC}  ${RED}Offline: ${OFFLINE}${NC}"
echo ""

# Also check cathedrals
echo -e "${BLUE}═══════════════════════════════════════════════════════════════════════${NC}"
echo -e "${BLUE}  Cathedral Status${NC}"
echo -e "${BLUE}═══════════════════════════════════════════════════════════════════════${NC}"
echo ""

# Gateway
GW_HEALTH=$(curl -s --connect-timeout 2 --max-time 5 "http://100.69.222.16:8420/health" 2>/dev/null)
if echo "$GW_HEALTH" | grep -q "ok"; then
    echo -e "  ${GREEN}✓${NC} swarmwhale (Gateway)    100.69.222.16:8420"
else
    echo -e "  ${RED}✗${NC} swarmwhale (Gateway)    100.69.222.16:8420"
fi

# NAS
NAS_HEALTH=$(curl -s --connect-timeout 2 --max-time 5 "http://100.84.30.79:8402/api/query" -X POST -H "Content-Type: application/json" -d '{"query":"status"}' 2>/dev/null)
if [ -n "$NAS_HEALTH" ]; then
    echo -e "  ${GREEN}✓${NC} minechain-nas (Memory) 100.84.30.79:8402"
else
    echo -e "  ${RED}✗${NC} minechain-nas (Memory) 100.84.30.79:8402"
fi

echo ""
