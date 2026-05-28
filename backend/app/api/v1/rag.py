from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_rag_gateway_service
from app.schemas.rag import RAGQueryRequest, RAGQueryResponse
from app.services.rag_gateway import RAGGatewayError, RAGGatewayService

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/query", response_model=RAGQueryResponse)
async def query_rag(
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
