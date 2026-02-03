"""
SwarmApedia Internal API Client
Communicates with the internal SwarmApedia service over Tailscale
Processes results through hephaestus-7b via local ollama
Uses multi-probe consensus for high-stakes domains (medical, legal, financial)

RULE 3: NO SINGLE SOURCE OF TRUTH
High-stakes domains require multi-probe consensus.
"""
import httpx
import logging
import json
from typing import Optional, Dict, Any, List
from datetime import datetime
import uuid

from ..config import get_settings
from ..models.requests import QueryRequest, CompressRequest, RememberRequest, RecallRequest
from ..models.responses import (
    QueryResponse, CompressResponse, RememberResponse, RecallResponse,
    LineageInfo, StructuredOutput, OntologyOutput, RecallItem
)
from .consensus import get_consensus_engine, ConsensusStatus, Domain

logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434"
HEPH_MODEL = "hephaestus:7b"


class SwarmApediaClient:
    """
    Client for internal SwarmApedia API.
    Handles authentication, request forwarding, and response transformation.
    Uses multi-probe consensus for high-stakes domains.
    """

    def __init__(self):
        self.settings = get_settings()
        self.base_url = self.settings.INTERNAL_SWARMAPEDIA_URL
        self.secret = self.settings.INTERNAL_SHARED_SECRET
        self.consensus_engine = get_consensus_engine()

    def _get_headers(self) -> Dict[str, str]:
        """Get headers for internal API calls"""
        return {
            "X-Swarm-Internal": self.secret,
            "Content-Type": "application/json",
            "X-Request-Source": "swarmi2a-gateway"
        }

    async def _call_heph7b(self, prompt: str) -> Dict[str, Any]:
        """Call hephaestus-7b via ollama for processing"""
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{OLLAMA_URL}/api/generate",
                    json={
                        "model": HEPH_MODEL,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": 0.3,
                            "num_predict": 1024
                        }
                    }
                )
                if response.status_code == 200:
                    data = response.json()
                    return {"response": data.get("response", ""), "ok": True}
                else:
                    logger.error(f"Ollama error: {response.status_code}")
                    return {"response": "", "ok": False}
        except Exception as e:
            logger.error(f"Heph7b call error: {e}")
            return {"response": "", "ok": False}

    def _build_query_prompt(self, query: str, results: List[Dict]) -> str:
        """Build prompt for heph7b from search results"""
        context = "\n\n".join([
            f"Source: {r.get('source', 'unknown')}\nTopic: {r.get('topic', '')}\nContent: {r.get('content', '')[:500]}"
            for r in results[:5]
        ])

        return f"""You are SwarmApedia, a structured intelligence API. Answer the query using the provided context.

CONTEXT:
{context}

QUERY: {query}

Respond in JSON format:
{{
    "answer": "<concise answer based on context>",
    "claims": ["<factual claim 1>", "<factual claim 2>"],
    "entities": ["<entity1>", "<entity2>"],
    "confidence": <0.0-1.0>
}}

JSON:"""

    def _parse_heph_response(self, response: str) -> Dict[str, Any]:
        """Parse heph7b JSON response"""
        try:
            response = response.strip()
            if response.startswith("```"):
                parts = response.split("```")
                if len(parts) > 1:
                    response = parts[1]
                    if response.startswith("json"):
                        response = response[4:]

            start = response.find("{")
            end = response.rfind("}") + 1
            if start >= 0 and end > start:
                response = response[start:end]

            data = json.loads(response)
            raw_claims = data.get("claims", [])
            claims = []
            for c in raw_claims:
                if isinstance(c, str):
                    claims.append({"claim": c, "confidence": 0.7})
                elif isinstance(c, dict):
                    claims.append(c)
            return {
                "answer": data.get("answer", ""),
                "claims": claims,
                "entities": data.get("entities", []),
                "confidence": float(data.get("confidence", 0.7))
            }
        except Exception as e:
            logger.warning(f"Failed to parse JSON response: {e}")
            return {
                "answer": response[:500] if response else "",
                "claims": [],
                "entities": [],
                "confidence": 0.5
            }

    async def _get_backend_results(self, query: str) -> List[Dict]:
        """Get search results from backend"""
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/query",
                    headers=self._get_headers(),
                    json={"query": query}
                )
                if response.status_code == 200:
                    data = response.json()
                    return data.get("results", [])
                else:
                    logger.error(f"Backend error: {response.status_code}")
                    return []
        except Exception as e:
            logger.error(f"Backend query error: {e}")
            return []

    async def query(
        self,
        request: QueryRequest,
        request_id: str,
        payment_receipt: Optional[str] = None
    ) -> QueryResponse:
        """
        Process query through SwarmApedia with domain-appropriate handling.

        For high-stakes domains (medical, legal, financial):
          - Uses multi-probe consensus engine
          - Requires agreement between multiple models
          - Returns consensus status and disagreements

        For standard domains:
          - Gets results from backend
          - Processes through heph7b
          - Returns single-probe result
        """
        try:
            # Step 1: Classify domain
            domain = self.consensus_engine.classify_domain(request.query)
            requires_consensus = self.consensus_engine.requires_consensus(domain)

            logger.info(f"Query domain: {domain.value}, requires_consensus: {requires_consensus}")

            # Step 2: Get backend context
            backend_results = await self._get_backend_results(request.query)
            context = "\n".join([
                f"{r.get('topic', '')}: {r.get('content', '')[:300]}"
                for r in backend_results[:3]
            ])

            # Step 3: Process based on domain
            if requires_consensus:
                # HIGH-STAKES: Use multi-probe consensus
                consensus_result = await self.consensus_engine.probe_with_consensus(
                    query=request.query,
                    context=context,
                    domain=domain
                )

                # Build response from consensus
                claims = consensus_result.merged_claims

                # Add warning if disagreement detected
                answer = consensus_result.merged_answer
                if consensus_result.status == ConsensusStatus.DISAGREEMENT:
                    answer = f"[CONSENSUS WARNING: Probe disagreement detected]\n\n{answer}\n\nDisagreements: {', '.join(consensus_result.disagreements)}"
                elif consensus_result.status == ConsensusStatus.PARTIAL:
                    answer = f"[PARTIAL CONSENSUS]\n\n{answer}"

                return QueryResponse(
                    request_id=request_id,
                    created_at=datetime.utcnow(),
                    answer=answer,
                    structured=StructuredOutput(
                        claims=claims,
                        entities=[],
                        relationships=[]
                    ),
                    confidence=consensus_result.confidence,
                    citations=None,
                    lineage=LineageInfo(
                        source_run_id=request_id,
                        upstream_calls=[f"internal:{self.base_url}"] + [
                            f"probe:{p.source}" for p in consensus_result.probe_results if p.success
                        ],
                        payment_receipt=payment_receipt,
                        forged_by="consensus-engine-v1",
                        consensus_status=consensus_result.status.value,
                        agreement_score=consensus_result.agreement_score,
                        probe_count=len([p for p in consensus_result.probe_results if p.success])
                    )
                )

            else:
                # STANDARD: Single-probe through heph7b
                if backend_results:
                    prompt = self._build_query_prompt(request.query, backend_results)
                    heph_result = await self._call_heph7b(prompt)

                    if heph_result["ok"]:
                        parsed = self._parse_heph_response(heph_result["response"])
                    else:
                        parsed = {"answer": "", "claims": [], "entities": [], "confidence": 0.5}
                else:
                    parsed = {
                        "answer": "No relevant information found in knowledge base.",
                        "claims": [],
                        "entities": [],
                        "confidence": 0.3
                    }

                return QueryResponse(
                    request_id=request_id,
                    created_at=datetime.utcnow(),
                    answer=parsed["answer"],
                    structured=StructuredOutput(
                        claims=parsed["claims"],
                        entities=parsed["entities"],
                        relationships=[]
                    ),
                    confidence=parsed["confidence"],
                    citations=None,
                    lineage=LineageInfo(
                        source_run_id=request_id,
                        upstream_calls=[f"internal:{self.base_url}", f"ollama:{HEPH_MODEL}"],
                        payment_receipt=payment_receipt,
                        forged_by=HEPH_MODEL
                    )
                )

        except httpx.TimeoutException:
            logger.error("Internal API timeout")
            raise Exception("Internal service timeout")
        except Exception as e:
            logger.error(f"Query error: {e}")
            raise

    async def compress(
        self,
        request: CompressRequest,
        request_id: str,
        payment_receipt: Optional[str] = None
    ) -> CompressResponse:
        """
        Forward compress request to internal SwarmApedia.
        """
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/compress",
                    headers=self._get_headers(),
                    json={
                        "content": request.content,
                        "content_type": request.content_type,
                        "goal": request.goal
                    }
                )

                if response.status_code != 200:
                    logger.error(f"Internal API error: {response.status_code}")
                    raise Exception(f"Internal API error: {response.status_code}")

                data = response.json()

                return CompressResponse(
                    request_id=request_id,
                    created_at=datetime.utcnow(),
                    ontology=OntologyOutput(
                        concepts=data.get("concepts", []),
                        relationships=data.get("ontology_relationships", []),
                        hierarchy=data.get("hierarchy")
                    ),
                    key_points=data.get("key_points", []),
                    extracted_claims=data.get("claims", []),
                    recommended_followups=data.get("followups", []),
                    confidence=data.get("confidence", 0.5),
                    lineage=LineageInfo(
                        source_run_id=data.get("run_id", request_id),
                        upstream_calls=[f"internal:{self.base_url}"],
                        payment_receipt=payment_receipt,
                        forged_by="hephaestus-7b"
                    )
                )

        except Exception as e:
            logger.error(f"Compress error: {e}")
            raise

    async def remember(
        self,
        request: RememberRequest,
        request_id: str,
        payment_receipt: Optional[str] = None
    ) -> RememberResponse:
        """
        Store content in SwarmApedia memory.
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/remember",
                    headers=self._get_headers(),
                    json={
                        "namespace": request.namespace,
                        "key": request.key,
                        "content": request.content,
                        "ttl": request.ttl,
                        "tags": request.tags
                    }
                )

                if response.status_code != 200:
                    raise Exception(f"Internal API error: {response.status_code}")

                data = response.json()

                return RememberResponse(
                    request_id=request_id,
                    created_at=datetime.utcnow(),
                    ok=data.get("ok", True),
                    object_id=data.get("object_id", str(uuid.uuid4())),
                    lineage=LineageInfo(
                        source_run_id=request_id,
                        upstream_calls=[f"internal:{self.base_url}"],
                        payment_receipt=payment_receipt
                    )
                )

        except Exception as e:
            logger.error(f"Remember error: {e}")
            raise

    async def recall(
        self,
        request: RecallRequest,
        request_id: str,
        payment_receipt: Optional[str] = None
    ) -> RecallResponse:
        """
        Recall content from SwarmApedia memory.
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/recall",
                    headers=self._get_headers(),
                    json={
                        "namespace": request.namespace,
                        "key": request.key,
                        "query": request.query,
                        "k": request.k
                    }
                )

                if response.status_code != 200:
                    raise Exception(f"Internal API error: {response.status_code}")

                data = response.json()

                items = []
                for item in data.get("items", []):
                    items.append(RecallItem(
                        key=item.get("key", ""),
                        content=item.get("content", ""),
                        score=item.get("score", 0.0),
                        tags=item.get("tags", []),
                        created_at=datetime.fromisoformat(
                            item.get("created_at", datetime.utcnow().isoformat())
                        )
                    ))

                return RecallResponse(
                    request_id=request_id,
                    created_at=datetime.utcnow(),
                    items=items,
                    confidence=data.get("confidence", 0.5),
                    lineage=LineageInfo(
                        source_run_id=request_id,
                        upstream_calls=[f"internal:{self.base_url}"],
                        payment_receipt=payment_receipt
                    )
                )

        except Exception as e:
            logger.error(f"Recall error: {e}")
            raise

    async def health_check(self) -> bool:
        """Check if internal API is healthy"""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{self.base_url}/health",
                    headers=self._get_headers()
                )
                return response.status_code == 200
        except:
            return False


# Singleton instance
_client: Optional[SwarmApediaClient] = None


def get_swarmapedia_client() -> SwarmApediaClient:
    """Get or create SwarmApedia client instance"""
    global _client
    if _client is None:
        _client = SwarmApediaClient()
    return _client
