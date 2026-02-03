"""
V1 API Routes - Paid Endpoints
"""
import time
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse

from ..models.requests import QueryRequest, CompressRequest, RememberRequest, RecallRequest
from ..models.responses import (
    QueryResponse, CompressResponse, RememberResponse, RecallResponse, ErrorResponse
)
from ..services.swarmapedia import get_swarmapedia_client
from ..utils.lineage import generate_request_id, get_request_logger

router = APIRouter(prefix="/v1", tags=["v1"])


@router.post("/query", response_model=QueryResponse)
async def query(request: Request, body: QueryRequest):
    """
    Query SwarmApedia for structured intelligence.

    **Payment Required**: $0.002 per request (x402)

    Modes:
    - summary: Concise answer with key claims
    - schema: Structured ontology output
    - full: Complete analysis with citations
    """
    start_time = time.time()
    request_id = generate_request_id()
    logger = get_request_logger()

    try:
        # Get payment receipt from middleware
        payment_receipt = getattr(request.state, 'payment_receipt', None)

        # Call internal SwarmApedia
        client = get_swarmapedia_client()
        response = await client.query(body, request_id, payment_receipt)

        # Log request
        logger.log_request(
            request_id=request_id,
            endpoint="/v1/query",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            payment_receipt=payment_receipt,
            payment_amount=getattr(request.state, 'payment_amount', None),
            response_status=200,
            response_time_ms=(time.time() - start_time) * 1000,
            lineage=response.lineage.model_dump()
        )

        return response

    except Exception as e:
        logger.log_request(
            request_id=request_id,
            endpoint="/v1/query",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            response_status=500,
            response_time_ms=(time.time() - start_time) * 1000
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/compress", response_model=CompressResponse)
async def compress(request: Request, body: CompressRequest):
    """
    Compress content into structured ontology.

    **Payment Required**: $0.005 per request (x402)

    Goals:
    - ontology: Extract concepts and relationships
    - summary: Key points and claims
    - claims: Factual claims with confidence
    """
    start_time = time.time()
    request_id = generate_request_id()
    logger = get_request_logger()

    try:
        payment_receipt = getattr(request.state, 'payment_receipt', None)

        client = get_swarmapedia_client()
        response = await client.compress(body, request_id, payment_receipt)

        logger.log_request(
            request_id=request_id,
            endpoint="/v1/compress",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            payment_receipt=payment_receipt,
            payment_amount=getattr(request.state, 'payment_amount', None),
            response_status=200,
            response_time_ms=(time.time() - start_time) * 1000,
            lineage=response.lineage.model_dump()
        )

        return response

    except Exception as e:
        logger.log_request(
            request_id=request_id,
            endpoint="/v1/compress",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            response_status=500,
            response_time_ms=(time.time() - start_time) * 1000
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/remember", response_model=RememberResponse)
async def remember(request: Request, body: RememberRequest):
    """
    Store content in SwarmApedia memory.

    **Payment Required**: $0.001 per request (x402)

    Namespaces isolate memory by agent/context.
    """
    start_time = time.time()
    request_id = generate_request_id()
    logger = get_request_logger()

    try:
        payment_receipt = getattr(request.state, 'payment_receipt', None)

        client = get_swarmapedia_client()
        response = await client.remember(body, request_id, payment_receipt)

        logger.log_request(
            request_id=request_id,
            endpoint="/v1/remember",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            payment_receipt=payment_receipt,
            payment_amount=getattr(request.state, 'payment_amount', None),
            response_status=200,
            response_time_ms=(time.time() - start_time) * 1000,
            lineage=response.lineage.model_dump()
        )

        return response

    except Exception as e:
        logger.log_request(
            request_id=request_id,
            endpoint="/v1/remember",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            response_status=500,
            response_time_ms=(time.time() - start_time) * 1000
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/recall", response_model=RecallResponse)
async def recall(request: Request, body: RecallRequest):
    """
    Recall content from SwarmApedia memory.

    **Payment Required**: $0.001 per request (x402)

    Can recall by exact key or semantic query.
    """
    start_time = time.time()
    request_id = generate_request_id()
    logger = get_request_logger()

    try:
        payment_receipt = getattr(request.state, 'payment_receipt', None)

        client = get_swarmapedia_client()
        response = await client.recall(body, request_id, payment_receipt)

        logger.log_request(
            request_id=request_id,
            endpoint="/v1/recall",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            payment_receipt=payment_receipt,
            payment_amount=getattr(request.state, 'payment_amount', None),
            response_status=200,
            response_time_ms=(time.time() - start_time) * 1000,
            lineage=response.lineage.model_dump()
        )

        return response

    except Exception as e:
        logger.log_request(
            request_id=request_id,
            endpoint="/v1/recall",
            method="POST",
            client_ip=request.client.host if request.client else "unknown",
            response_status=500,
            response_time_ms=(time.time() - start_time) * 1000
        )
        raise HTTPException(status_code=500, detail=str(e))
