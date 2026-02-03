"""
Response models for SwarmI2A Gateway
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class LineageInfo(BaseModel):
    """Provenance and lineage tracking"""
    source_run_id: str
    upstream_calls: List[str] = Field(default_factory=list)
    payment_receipt: Optional[str] = None
    forged_by: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    # Consensus fields (populated for high-stakes domain queries)
    consensus_status: Optional[str] = None
    agreement_score: Optional[float] = None
    probe_count: Optional[int] = None


class StructuredOutput(BaseModel):
    """Structured extraction from query"""
    claims: List[Dict[str, Any]] = Field(default_factory=list)
    entities: List[str] = Field(default_factory=list)
    relationships: List[Dict[str, str]] = Field(default_factory=list)


class QueryResponse(BaseModel):
    """POST /v1/query response"""
    request_id: str
    created_at: datetime
    answer: str
    structured: StructuredOutput
    confidence: float = Field(ge=0.0, le=1.0)
    citations: Optional[List[str]] = None
    lineage: LineageInfo


class OntologyOutput(BaseModel):
    """Ontology structure from compression"""
    concepts: List[str] = Field(default_factory=list)
    relationships: List[Dict[str, str]] = Field(default_factory=list)
    hierarchy: Optional[Dict[str, Any]] = None


class CompressResponse(BaseModel):
    """POST /v1/compress response"""
    request_id: str
    created_at: datetime
    ontology: OntologyOutput
    key_points: List[str]
    extracted_claims: List[Dict[str, Any]]
    recommended_followups: List[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    lineage: LineageInfo


class RememberResponse(BaseModel):
    """POST /v1/remember response"""
    request_id: str
    created_at: datetime
    ok: bool
    object_id: str
    lineage: LineageInfo


class RecallItem(BaseModel):
    """Single item from recall"""
    key: str
    content: str
    score: float = Field(ge=0.0, le=1.0)
    tags: List[str] = Field(default_factory=list)
    created_at: datetime


class RecallResponse(BaseModel):
    """POST /v1/recall response"""
    request_id: str
    created_at: datetime
    items: List[RecallItem]
    confidence: float = Field(ge=0.0, le=1.0)
    lineage: LineageInfo


class HealthResponse(BaseModel):
    """GET /health response"""
    status: str = "ok"
    service: str
    version: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class CapabilitiesResponse(BaseModel):
    """GET /.well-known/swarmi2a-capabilities.json response"""
    name: str
    version: str
    description: str
    endpoints: List[Dict[str, Any]]
    pricing: Dict[str, float]
    payment: Dict[str, str]
    ens: str


class ErrorResponse(BaseModel):
    """Error response"""
    error: str
    message: str
    request_id: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
