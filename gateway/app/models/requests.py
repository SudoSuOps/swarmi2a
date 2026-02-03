"""
Request models for SwarmI2A Gateway
"""
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Literal
from enum import Enum


class QueryMode(str, Enum):
    SUMMARY = "summary"
    SCHEMA = "schema"
    FULL = "full"


class QueryRequest(BaseModel):
    """POST /v1/query request body"""
    query: str = Field(..., min_length=1, max_length=10000, description="The query to process")
    mode: QueryMode = Field(default=QueryMode.SUMMARY, description="Output mode")
    constraints: Optional[dict] = Field(default=None, description="Query constraints")
    sources: Optional[List[str]] = Field(default=None, description="Limit to specific sources")

    @validator('query')
    def sanitize_query(cls, v):
        # Basic injection prevention
        forbidden = ['__', '{{', '}}', '<script', 'javascript:']
        for f in forbidden:
            if f.lower() in v.lower():
                raise ValueError(f"Invalid characters in query")
        return v.strip()


class CompressRequest(BaseModel):
    """POST /v1/compress request body"""
    content: str = Field(..., min_length=1, max_length=100000, description="Content to compress")
    content_type: str = Field(default="text", description="Type of content (text, html, json, etc.)")
    goal: str = Field(default="ontology", description="Compression goal (ontology, summary, claims)")

    @validator('content')
    def validate_content(cls, v):
        if len(v.strip()) == 0:
            raise ValueError("Content cannot be empty")
        return v


class RememberRequest(BaseModel):
    """POST /v1/remember request body"""
    namespace: str = Field(..., min_length=1, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')
    key: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1, max_length=100000)
    ttl: Optional[int] = Field(default=None, ge=0, le=31536000, description="TTL in seconds")
    tags: Optional[List[str]] = Field(default_factory=list, max_items=20)

    @validator('tags', each_item=True)
    def validate_tag(cls, v):
        if len(v) > 50:
            raise ValueError("Tag too long")
        return v.lower().strip()


class RecallRequest(BaseModel):
    """POST /v1/recall request body"""
    namespace: str = Field(..., min_length=1, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')
    key: Optional[str] = Field(default=None, max_length=500)
    query: Optional[str] = Field(default=None, max_length=5000)
    k: int = Field(default=5, ge=1, le=100, description="Number of results to return")

    @validator('query')
    def require_key_or_query(cls, v, values):
        if v is None and values.get('key') is None:
            raise ValueError("Either 'key' or 'query' must be provided")
        return v
