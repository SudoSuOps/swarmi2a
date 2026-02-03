"""
SwarmOrb - Perception Layer for Swarm Protocol
Runs on edge Bees (ZimaBoard, Jetson)
Handles intake, hashing, classification, and routing

RULE 1: ALL KNOWLEDGE FLOWS THROUGH THE FORGE
Nothing enters memory raw.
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

# Configuration
NAS_URL = os.getenv("NAS_URL", "http://100.84.30.79:8402")
GATEWAY_URL = os.getenv("GATEWAY_URL", "http://100.69.222.16:8420")
NODE_ID = os.getenv("NODE_ID", "bee-01")
INTERNAL_SECRET = os.getenv("INTERNAL_SECRET", "swarm-internal-2024")

app = FastAPI(
    title="SwarmOrb",
    description="Perception layer for Swarm Protocol",
    version="1.0.0"
)

# Domain keywords for local classification
DOMAIN_KEYWORDS = {
    "medical": [
        "treatment", "diagnosis", "medication", "drug", "disease", "symptom",
        "patient", "clinical", "therapy", "dosage", "prescription", "medical",
        "health", "cancer", "diabetes", "cardiac", "surgery", "FDA", "pharma"
    ],
    "legal": [
        "law", "legal", "regulation", "compliance", "statute", "liability",
        "contract", "lawsuit", "court", "attorney", "jurisdiction", "act",
        "GDPR", "HIPAA", "SEC", "regulatory", "penalty", "enforcement"
    ],
    "financial": [
        "investment", "trading", "stock", "bond", "portfolio", "risk",
        "return", "market", "SEC", "fiduciary", "tax", "audit", "financial",
        "hedge", "derivative", "valuation", "asset", "liability"
    ],
    "technical": [
        "code", "programming", "software", "api", "database", "algorithm",
        "model", "training", "inference", "neural", "machine learning", "AI"
    ]
}


class IntakeRequest(BaseModel):
    """Incoming content for processing"""
    content: str
    source: str = "unknown"
    content_type: str = "text"
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    priority: str = "normal"  # low, normal, high, critical


class IntakeResponse(BaseModel):
    """Response after intake processing"""
    intake_id: str
    content_hash: str
    timestamp: str
    domain: str
    confidence: float
    route: str  # "stored", "forwarded", "escalated"
    node_id: str


class QueryRequest(BaseModel):
    """Query to forward to gateway"""
    query: str
    context: Optional[str] = None


def compute_hash(content: str) -> str:
    """Compute SHA256 hash of content"""
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def classify_domain(text: str) -> tuple[str, float]:
    """Local domain classification"""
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
    """Check if domain requires consensus"""
    return domain in ["medical", "legal", "financial"]


async def store_to_nas(
    content: str,
    content_hash: str,
    domain: str,
    source: str,
    tags: List[str],
    metadata: Dict[str, Any]
) -> bool:
    """Store content to SwarmApedia via NAS"""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{NAS_URL}/api/remember",
                headers={
                    "X-Swarm-Internal": INTERNAL_SECRET,
                    "Content-Type": "application/json"
                },
                json={
                    "namespace": f"intake:{domain}",
                    "key": content_hash[:16],
                    "content": content,
                    "tags": tags + [domain, source, NODE_ID],
                    "ttl": None  # Permanent until forge processes
                }
            )
            return response.status_code == 200
    except Exception as e:
        logger.error(f"NAS store error: {e}")
        return False


async def forward_to_gateway(query: str, context: str = "") -> Dict[str, Any]:
    """Forward query to gateway for consensus processing"""
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(
                f"{GATEWAY_URL}/v1/query",
                headers={"Content-Type": "application/json"},
                json={"query": query}
            )
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Gateway error: {response.status_code}")
                return {"error": f"Gateway returned {response.status_code}"}
    except Exception as e:
        logger.error(f"Gateway forward error: {e}")
        return {"error": str(e)}


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {
        "status": "ok",
        "service": "swarmorb",
        "node_id": NODE_ID,
        "version": "1.0.0",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.post("/intake", response_model=IntakeResponse)
async def intake(request: IntakeRequest, background_tasks: BackgroundTasks):
    """
    Primary intake endpoint.
    Hashes, timestamps, classifies, and routes incoming content.
    """
    # Step 1: Hash and timestamp
    content_hash = compute_hash(request.content)
    timestamp = datetime.now(timezone.utc).isoformat()
    intake_id = f"{NODE_ID}:{content_hash[:12]}:{int(datetime.now().timestamp())}"

    # Step 2: Classify domain
    domain, confidence = classify_domain(request.content)

    logger.info(f"Intake {intake_id}: domain={domain}, confidence={confidence:.2f}")

    # Step 3: Determine routing
    if is_high_stakes(domain) and request.priority in ["high", "critical"]:
        route = "escalated"
        # Forward to gateway for consensus (async)
        background_tasks.add_task(
            forward_to_gateway,
            request.content[:1000],
            json.dumps(request.metadata)
        )
    else:
        route = "stored"

    # Step 4: Store to NAS (always)
    background_tasks.add_task(
        store_to_nas,
        request.content,
        content_hash,
        domain,
        request.source,
        request.tags,
        {
            **request.metadata,
            "intake_id": intake_id,
            "classified_domain": domain,
            "classification_confidence": confidence,
            "orb_node": NODE_ID,
            "intake_timestamp": timestamp
        }
    )

    return IntakeResponse(
        intake_id=intake_id,
        content_hash=content_hash,
        timestamp=timestamp,
        domain=domain,
        confidence=confidence,
        route=route,
        node_id=NODE_ID
    )


@app.post("/query")
async def query(request: QueryRequest):
    """
    Forward query to gateway for processing.
    Used when Bee receives a direct query.
    """
    result = await forward_to_gateway(request.query, request.context or "")
    return result


@app.get("/stats")
async def stats():
    """Get node statistics"""
    return {
        "node_id": NODE_ID,
        "uptime": "TODO",
        "intakes_processed": "TODO",
        "queries_forwarded": "TODO",
        "nas_url": NAS_URL,
        "gateway_url": GATEWAY_URL
    }


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8430"))
    logger.info(f"Starting SwarmOrb on port {port}")
    logger.info(f"Node ID: {NODE_ID}")
    logger.info(f"NAS: {NAS_URL}")
    logger.info(f"Gateway: {GATEWAY_URL}")
    uvicorn.run(app, host="0.0.0.0", port=port)
