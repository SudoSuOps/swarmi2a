#!/bin/bash
#
# SwarmOrb Fleet Deployment Script
# Deploys SwarmOrb to multiple Bees from a node list
#
# Usage: ./deploy-fleet.sh <nodes-file>
#
# nodes-file format (one per line):
#   bee-02 100.118.154.10
#   bee-03 100.118.154.11
#   orin-01 100.118.154.20
#

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_SCRIPT="${SCRIPT_DIR}/deploy-bee.sh"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

if [ $# -lt 1 ]; then
    echo -e "${RED}Usage: $0 <nodes-file>${NC}"
    echo ""
    echo "nodes-file format (one node per line):"
    echo "  bee-02 100.118.154.10"
    echo "  bee-03 100.118.154.11"
    echo "  orin-01 100.118.154.20"
    exit 1
fi

NODES_FILE="$1"

if [ ! -f "$NODES_FILE" ]; then
    echo -e "${RED}Error: Nodes file not found: ${NODES_FILE}${NC}"
    exit 1
fi

if [ ! -f "$DEPLOY_SCRIPT" ]; then
    echo -e "${RED}Error: Deploy script not found: ${DEPLOY_SCRIPT}${NC}"
    exit 1
fi

# Count nodes
TOTAL=$(grep -v '^#' "$NODES_FILE" | grep -v '^$' | wc -l)

echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
echo -e "${BLUE}  SwarmOrb Fleet Deployment${NC}"
echo -e "${BLUE}  Nodes to deploy: ${TOTAL}${NC}"
echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
echo ""

SUCCESS=0
FAILED=0
FAILED_NODES=""

# Read nodes file
while IFS=' ' read -r NODE_ID NODE_IP || [ -n "$NODE_ID" ]; do
    # Skip comments and empty lines
    [[ "$NODE_ID" =~ ^#.*$ ]] && continue
    [[ -z "$NODE_ID" ]] && continue

    echo -e "${YELLOW}────────────────────────────────────────────────────────────${NC}"
    echo -e "${YELLOW}Deploying: ${NODE_ID} @ ${NODE_IP}${NC}"
    echo -e "${YELLOW}────────────────────────────────────────────────────────────${NC}"

    if "$DEPLOY_SCRIPT" "$NODE_ID" "$NODE_IP"; then
        SUCCESS=$((SUCCESS + 1))
        echo -e "${GREEN}✓ ${NODE_ID} deployed successfully${NC}"
    else
        FAILED=$((FAILED + 1))
        FAILED_NODES="${FAILED_NODES}  - ${NODE_ID} @ ${NODE_IP}\n"
        echo -e "${RED}✗ ${NODE_ID} deployment failed${NC}"
    fi

    echo ""
done < "$NODES_FILE"

# Summary
echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
echo -e "${BLUE}  FLEET DEPLOYMENT SUMMARY${NC}"
echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
echo ""
echo -e "  Total nodes:  ${TOTAL}"
echo -e "  ${GREEN}Successful:   ${SUCCESS}${NC}"
echo -e "  ${RED}Failed:       ${FAILED}${NC}"

if [ $FAILED -gt 0 ]; then
    echo ""
    echo -e "${RED}Failed nodes:${NC}"
    echo -e "$FAILED_NODES"
fi

echo ""

# Exit with error if any failed
[ $FAILED -eq 0 ]
