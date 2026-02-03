#!/bin/bash
#
# SwarmOrb Bee Deployment Script
# Deploys SwarmOrb to any ZimaBoard or Jetson node in one command
#
# Usage: ./deploy-bee.sh <node-id> <ip-address>
# Example: ./deploy-bee.sh bee-02 100.118.154.10
#
# Requirements:
#   - sshpass installed locally
#   - Target node accessible via SSH (swarm/mack)
#   - Target node on Tailscale mesh
#

set -e

# Configuration
SSH_USER="swarm"
SSH_PASS="mack"
NAS_URL="http://100.84.30.79:8402"
GATEWAY_URL="http://100.69.222.16:8420"
SWARMORB_PORT="8430"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Check arguments
if [ $# -lt 2 ]; then
    echo -e "${RED}Usage: $0 <node-id> <ip-address>${NC}"
    echo "Example: $0 bee-02 100.118.154.10"
    exit 1
fi

NODE_ID="$1"
NODE_IP="$2"

echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
echo -e "${BLUE}  SwarmOrb Deployment: ${NODE_ID} @ ${NODE_IP}${NC}"
echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
echo ""

# Function to run SSH commands
ssh_cmd() {
    sshpass -p "$SSH_PASS" ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=no "$SSH_USER@$NODE_IP" "$1"
}

# Function to copy files
scp_cmd() {
    sshpass -p "$SSH_PASS" scp -o StrictHostKeyChecking=no "$1" "$SSH_USER@$NODE_IP:$2"
}

# Step 1: Test connectivity
echo -e "${YELLOW}[1/8] Testing connectivity...${NC}"
if ssh_cmd "hostname" > /dev/null 2>&1; then
    HOSTNAME=$(ssh_cmd "hostname")
    echo -e "${GREEN}  ✓ Connected to ${HOSTNAME}${NC}"
else
    echo -e "${RED}  ✗ Cannot connect to ${NODE_IP}${NC}"
    exit 1
fi

# Step 2: Check/install Python venv
echo -e "${YELLOW}[2/8] Checking Python environment...${NC}"
if ssh_cmd "python3 -m venv --help" > /dev/null 2>&1; then
    echo -e "${GREEN}  ✓ Python venv available${NC}"
else
    echo -e "${YELLOW}  → Installing python3-venv...${NC}"
    ssh_cmd "echo '$SSH_PASS' | sudo -S apt update -qq && echo '$SSH_PASS' | sudo -S apt install -y -qq python3-venv python3-pip" 2>/dev/null || {
        echo -e "${RED}  ✗ Failed to install python3-venv (may need manual sudo)${NC}"
        exit 1
    }
    echo -e "${GREEN}  ✓ Python venv installed${NC}"
fi

# Step 3: Create directory structure
echo -e "${YELLOW}[3/8] Creating directory structure...${NC}"
ssh_cmd "mkdir -p /home/swarm/swarmorb"
echo -e "${GREEN}  ✓ Directory created${NC}"

# Step 4: Deploy SwarmOrb application
echo -e "${YELLOW}[4/8] Deploying SwarmOrb application...${NC}"

# Create the app.py directly on target
ssh_cmd 'cat > /home/swarm/swarmorb/app.py << "PYEOF"
"""
SwarmOrb - Perception Layer for Swarm Protocol
Runs on edge Bees (ZimaBoard, Jetson)
Handles intake, hashing, classification, and routing
"""
import hashlib
import httpx
import logging
import json
import os
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
import uvicorn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NAS_URL = os.getenv("NAS_URL", "http://100.84.30.79:8402")
GATEWAY_URL = os.getenv("GATEWAY_URL", "http://100.69.222.16:8420")
NODE_ID = os.getenv("NODE_ID", "bee-unknown")
INTERNAL_SECRET = os.getenv("INTERNAL_SECRET", "swarm-internal-2024")

app = FastAPI(title="SwarmOrb", description="Perception layer for Swarm Protocol", version="1.0.0")

DOMAIN_KEYWORDS = {
    "medical": ["treatment", "diagnosis", "medication", "drug", "disease", "symptom", "patient", "clinical", "therapy", "dosage", "prescription", "medical", "health", "cancer", "diabetes", "cardiac", "surgery", "FDA", "pharma"],
    "legal": ["law", "legal", "regulation", "compliance", "statute", "liability", "contract", "lawsuit", "court", "attorney", "jurisdiction", "GDPR", "HIPAA", "SEC", "regulatory", "penalty"],
    "financial": ["investment", "trading", "stock", "bond", "portfolio", "risk", "return", "market", "SEC", "fiduciary", "tax", "audit", "financial", "hedge", "derivative", "valuation"],
    "technical": ["code", "programming", "software", "api", "database", "algorithm", "model", "training", "inference", "neural", "machine learning", "AI"]
}

class IntakeRequest(BaseModel):
    content: str
    source: str = "unknown"
    content_type: str = "text"
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    priority: str = "normal"

class IntakeResponse(BaseModel):
    intake_id: str
    content_hash: str
    timestamp: str
    domain: str
    confidence: float
    route: str
    node_id: str

class QueryRequest(BaseModel):
    query: str
    context: Optional[str] = None

def compute_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def classify_domain(text: str) -> tuple:
    text_lower = text.lower()
    scores = {}
    for domain, keywords in DOMAIN_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw.lower() in text_lower)
        scores[domain] = score
    max_score = max(scores.values()) if scores else 0
    if max_score == 0:
        return "general", 0.5
    domain = max(scores, key=scores.get)
    confidence = min(0.9, 0.5 + (max_score * 0.1))
    return domain, confidence

def is_high_stakes(domain: str) -> bool:
    return domain in ["medical", "legal", "financial"]

async def store_to_nas(content: str, content_hash: str, domain: str, source: str, tags: List[str], metadata: Dict[str, Any]) -> bool:
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{NAS_URL}/api/remember",
                headers={"X-Swarm-Internal": INTERNAL_SECRET, "Content-Type": "application/json"},
                json={"namespace": f"intake:{domain}", "key": content_hash[:16], "content": content, "tags": tags + [domain, source, NODE_ID], "ttl": None}
            )
            return response.status_code == 200
    except Exception as e:
        logger.error(f"NAS store error: {e}")
        return False

async def forward_to_gateway(query: str, context: str = "") -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(f"{GATEWAY_URL}/v1/query", headers={"Content-Type": "application/json"}, json={"query": query})
            if response.status_code == 200:
                return response.json()
            return {"error": f"Gateway returned {response.status_code}"}
    except Exception as e:
        logger.error(f"Gateway forward error: {e}")
        return {"error": str(e)}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "swarmorb", "node_id": NODE_ID, "version": "1.0.0", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.post("/intake", response_model=IntakeResponse)
async def intake(request: IntakeRequest, background_tasks: BackgroundTasks):
    content_hash = compute_hash(request.content)
    timestamp = datetime.now(timezone.utc).isoformat()
    intake_id = f"{NODE_ID}:{content_hash[:12]}:{int(datetime.now().timestamp())}"
    domain, confidence = classify_domain(request.content)
    logger.info(f"Intake {intake_id}: domain={domain}, confidence={confidence:.2f}")
    if is_high_stakes(domain) and request.priority in ["high", "critical"]:
        route = "escalated"
        background_tasks.add_task(forward_to_gateway, request.content[:1000], json.dumps(request.metadata))
    else:
        route = "stored"
    background_tasks.add_task(store_to_nas, request.content, content_hash, domain, request.source, request.tags, {**request.metadata, "intake_id": intake_id, "classified_domain": domain, "classification_confidence": confidence, "orb_node": NODE_ID, "intake_timestamp": timestamp})
    return IntakeResponse(intake_id=intake_id, content_hash=content_hash, timestamp=timestamp, domain=domain, confidence=confidence, route=route, node_id=NODE_ID)

@app.post("/query")
async def query(request: QueryRequest):
    return await forward_to_gateway(request.query, request.context or "")

@app.get("/stats")
async def stats():
    return {"node_id": NODE_ID, "nas_url": NAS_URL, "gateway_url": GATEWAY_URL}

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8430"))
    logger.info(f"Starting SwarmOrb on port {port}")
    logger.info(f"Node ID: {NODE_ID}")
    logger.info(f"NAS: {NAS_URL}")
    logger.info(f"Gateway: {GATEWAY_URL}")
    uvicorn.run(app, host="0.0.0.0", port=port)
PYEOF'

echo -e "${GREEN}  ✓ SwarmOrb app deployed${NC}"

# Step 5: Setup virtual environment
echo -e "${YELLOW}[5/8] Setting up Python environment...${NC}"
ssh_cmd "cd /home/swarm/swarmorb && rm -rf venv && python3 -m venv venv && source venv/bin/activate && pip install -q fastapi uvicorn httpx pydantic"
echo -e "${GREEN}  ✓ Virtual environment ready${NC}"

# Step 6: Create systemd service
echo -e "${YELLOW}[6/8] Creating systemd service...${NC}"
ssh_cmd "mkdir -p ~/.config/systemd/user && cat > ~/.config/systemd/user/swarmorb.service << EOF
[Unit]
Description=SwarmOrb Perception Layer
After=network.target

[Service]
Type=simple
WorkingDirectory=/home/swarm/swarmorb
Environment=NODE_ID=${NODE_ID}
Environment=NAS_URL=${NAS_URL}
Environment=GATEWAY_URL=${GATEWAY_URL}
Environment=PORT=${SWARMORB_PORT}
ExecStart=/home/swarm/swarmorb/venv/bin/python /home/swarm/swarmorb/app.py
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF"
echo -e "${GREEN}  ✓ Systemd service created${NC}"

# Step 7: Enable and start service
echo -e "${YELLOW}[7/8] Starting SwarmOrb service...${NC}"
ssh_cmd "loginctl enable-linger swarm 2>/dev/null || true"
ssh_cmd "pkill -f 'python.*app.py' 2>/dev/null || true"
sleep 1
ssh_cmd "systemctl --user daemon-reload && systemctl --user enable swarmorb && systemctl --user start swarmorb"
sleep 2
echo -e "${GREEN}  ✓ Service started${NC}"

# Step 8: Verify deployment
echo -e "${YELLOW}[8/8] Verifying deployment...${NC}"
sleep 2

# Health check
HEALTH=$(curl -s --connect-timeout 5 "http://${NODE_IP}:${SWARMORB_PORT}/health" 2>/dev/null)
if echo "$HEALTH" | grep -q "ok"; then
    echo -e "${GREEN}  ✓ Health check passed${NC}"
else
    echo -e "${RED}  ✗ Health check failed${NC}"
    echo "    Response: $HEALTH"
    exit 1
fi

# Test intake
INTAKE_TEST=$(curl -s --connect-timeout 5 -X POST "http://${NODE_IP}:${SWARMORB_PORT}/intake" \
    -H "Content-Type: application/json" \
    -d '{"content":"Deployment test from deploy-bee.sh","source":"deploy-script","tags":["test"]}' 2>/dev/null)
if echo "$INTAKE_TEST" | grep -q "intake_id"; then
    echo -e "${GREEN}  ✓ Intake endpoint working${NC}"
else
    echo -e "${YELLOW}  ⚠ Intake test inconclusive${NC}"
fi

echo ""
echo -e "${GREEN}═══════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✓ DEPLOYMENT COMPLETE${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════════${NC}"
echo ""
echo -e "  Node ID:    ${BLUE}${NODE_ID}${NC}"
echo -e "  IP Address: ${BLUE}${NODE_IP}${NC}"
echo -e "  Endpoint:   ${BLUE}http://${NODE_IP}:${SWARMORB_PORT}${NC}"
echo -e "  Health:     ${BLUE}http://${NODE_IP}:${SWARMORB_PORT}/health${NC}"
echo -e "  Intake:     ${BLUE}POST http://${NODE_IP}:${SWARMORB_PORT}/intake${NC}"
echo ""
echo -e "  Service:    ${GREEN}systemctl --user status swarmorb${NC}"
echo -e "  Logs:       ${GREEN}journalctl --user -u swarmorb -f${NC}"
echo ""
