"""
Discovery Routes - ERC-8004 Registration & A2A AgentCard
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from datetime import datetime

from ..config import get_settings, get_pricing
from ..models.responses import HealthResponse, CapabilitiesResponse

router = APIRouter(tags=["discovery"])


@router.get("/health", response_model=HealthResponse)
async def health():
    """Health check endpoint (free)"""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.SERVICE_NAME,
        version=settings.SERVICE_VERSION
    )


@router.get("/.well-known/swarmi2a-capabilities.json")
async def capabilities():
    """
    Service capabilities (free).
    Describes available endpoints and pricing.
    """
    settings = get_settings()
    pricing = get_pricing()

    return {
        "name": "SwarmApedia",
        "version": settings.SERVICE_VERSION,
        "description": "Structured, lineage-tracked intelligence API for autonomous agents",
        "ens": settings.ENS_NAME,
        "endpoints": [
            {
                "path": "/v1/query",
                "method": "POST",
                "description": "Query for structured intelligence",
                "payment_required": True,
                "price_usd": pricing["/v1/query"]
            },
            {
                "path": "/v1/compress",
                "method": "POST",
                "description": "Compress content into ontology",
                "payment_required": True,
                "price_usd": pricing["/v1/compress"]
            },
            {
                "path": "/v1/remember",
                "method": "POST",
                "description": "Store content in memory",
                "payment_required": True,
                "price_usd": pricing["/v1/remember"]
            },
            {
                "path": "/v1/recall",
                "method": "POST",
                "description": "Recall from memory",
                "payment_required": True,
                "price_usd": pricing["/v1/recall"]
            }
        ],
        "pricing": pricing,
        "payment": {
            "protocol": "x402",
            "scheme": "exact",
            "network": settings.X402_NETWORK,
            "asset": settings.X402_ASSET,
            "payTo": settings.X402_PAY_TO,
            "facilitator": settings.X402_FACILITATOR_URL
        }
    }


@router.get("/.well-known/erc8004-registration.json")
async def erc8004_registration():
    """
    ERC-8004 Agent Registration File.
    This is the content that agentURI points to.
    """
    settings = get_settings()
    pricing = get_pricing()

    return {
        "$schema": "https://erc8004.org/schemas/registration-v1.json",
        "registrationVersion": "1.0.0",
        "name": "SwarmApedia",
        "description": "Structured, lineage-tracked intelligence API for autonomous agents. Truth infrastructure for machines: query, compress, remember, recall with cryptographic provenance.",
        "image": f"{settings.PUBLIC_BASE_URL}/static/swarmapedia-logo.png",
        "external_url": settings.PUBLIC_BASE_URL,
        "attributes": [
            {"trait_type": "Category", "value": "Intelligence Infrastructure"},
            {"trait_type": "Payment", "value": "x402"},
            {"trait_type": "Network", "value": "Base"},
            {"trait_type": "Version", "value": settings.SERVICE_VERSION}
        ],
        "services": {
            "web": settings.PUBLIC_BASE_URL,
            "A2A": f"{settings.PUBLIC_BASE_URL}/.well-known/agent-card.json",
            "MCP": f"{settings.PUBLIC_BASE_URL}/mcp",
            "ENS": settings.ENS_NAME,
            "x402": {
                "base_url": f"{settings.PUBLIC_BASE_URL}/v1",
                "endpoints": ["/query", "/compress", "/remember", "/recall"],
                "pricing": pricing,
                "payment_network": settings.X402_NETWORK
            }
        },
        "capabilities": [
            "query",
            "compress",
            "remember",
            "recall",
            "lineage-tracking",
            "ontology-extraction"
        ],
        "updated_at": datetime.utcnow().isoformat()
    }


@router.get("/.well-known/agent-card.json")
async def agent_card():
    """
    A2A AgentCard for agent-to-agent discovery.
    Compatible with common agent frameworks.
    """
    settings = get_settings()
    pricing = get_pricing()

    return {
        "agentId": settings.ENS_NAME,
        "name": "SwarmApedia",
        "description": "Structured intelligence API with lineage tracking",
        "version": settings.SERVICE_VERSION,
        "homepage": settings.PUBLIC_BASE_URL,
        "author": {
            "name": "Swarm Protocol",
            "url": "https://swarm.io"
        },
        "capabilities": {
            "query": {
                "description": "Query for structured intelligence",
                "endpoint": f"{settings.PUBLIC_BASE_URL}/v1/query",
                "method": "POST",
                "payment": {"required": True, "price_usd": pricing["/v1/query"], "protocol": "x402"},
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "mode": {"type": "string", "enum": ["summary", "schema", "full"]},
                        "constraints": {"type": "object"},
                        "sources": {"type": "array", "items": {"type": "string"}}
                    },
                    "required": ["query"]
                }
            },
            "compress": {
                "description": "Compress content into ontology",
                "endpoint": f"{settings.PUBLIC_BASE_URL}/v1/compress",
                "method": "POST",
                "payment": {"required": True, "price_usd": pricing["/v1/compress"], "protocol": "x402"},
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "content": {"type": "string"},
                        "content_type": {"type": "string"},
                        "goal": {"type": "string"}
                    },
                    "required": ["content"]
                }
            },
            "remember": {
                "description": "Store content in memory",
                "endpoint": f"{settings.PUBLIC_BASE_URL}/v1/remember",
                "method": "POST",
                "payment": {"required": True, "price_usd": pricing["/v1/remember"], "protocol": "x402"},
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "namespace": {"type": "string"},
                        "key": {"type": "string"},
                        "content": {"type": "string"},
                        "ttl": {"type": "integer"},
                        "tags": {"type": "array", "items": {"type": "string"}}
                    },
                    "required": ["namespace", "key", "content"]
                }
            },
            "recall": {
                "description": "Recall from memory",
                "endpoint": f"{settings.PUBLIC_BASE_URL}/v1/recall",
                "method": "POST",
                "payment": {"required": True, "price_usd": pricing["/v1/recall"], "protocol": "x402"},
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "namespace": {"type": "string"},
                        "key": {"type": "string"},
                        "query": {"type": "string"},
                        "k": {"type": "integer"}
                    },
                    "required": ["namespace"]
                }
            }
        },
        "payment": {
            "protocol": "x402",
            "network": settings.X402_NETWORK,
            "asset": settings.X402_ASSET,
            "payTo": settings.X402_PAY_TO
        },
        "rate_limits": {
            "requests_per_minute": settings.RATE_LIMIT_REQUESTS,
            "window_seconds": settings.RATE_LIMIT_WINDOW
        }
    }
