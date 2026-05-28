from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_rag_gateway_service
from app.schemas.rag import QueryTraceResponse, RAGQueryRequest, RAGQueryResponse
from app.services.rag_gateway import RAGGatewayError, RAGGatewayService

router = APIRouter(tags=["query"])


@router.post("/query", response_model=RAGQueryResponse)
async def query(
    payload: RAGQueryRequest,
    rag_gateway: RAGGatewayService = Depends(get_rag_gateway_service),
) -> RAGQueryResponse:
    try:
        return await rag_gateway.query(payload)
    except RAGGatewayError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get("/query/{query_id}/trace", response_model=QueryTraceResponse)
async def get_query_trace(
    query_id: UUID,
    rag_gateway: RAGGatewayService = Depends(get_rag_gateway_service),
) -> QueryTraceResponse:
    trace = await rag_gateway.get_trace(query_id)
    if trace is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Query trace {query_id} was not found.",
        )
    return trace
