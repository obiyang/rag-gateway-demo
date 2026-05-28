from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

QueryType = Literal["simple", "normal", "ambiguous", "complex"]


class RAGQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, examples=["What is our refund policy?"])
    filters: dict[str, str | int | float | bool] = Field(default_factory=dict)


class SourceCitation(BaseModel):
    document: str
    section: str
    chunk_id: str


class RetrievedChunk(BaseModel):
    chunk_id: str
    document: str
    section: str
    text: str
    score: float
    bm25_score: float
    vector_score: float
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class QueryAnalysisResult(BaseModel):
    query_type: QueryType
    top_k: int
    reasons: list[str] = Field(default_factory=list)


class RAGQueryResponse(BaseModel):
    query_id: UUID | None = None
    answer: str
    cache_hit: bool = False
    latency_ms: float = 0.0
    confidence_score: float = 0.0
    sources: list[SourceCitation] = Field(default_factory=list)
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    query_analysis: QueryAnalysisResult


class QueryTraceResponse(BaseModel):
    id: UUID
    query_text: str
    query_type: QueryType
    top_k: int
    retrieved_chunk_ids: list[str]
    model_name: str
    cache_hit: bool
    latency_ms: float
    confidence_score: float
    final_answer: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())
