from __future__ import annotations

from fastapi import Request

from app.services.document_ingestion import DocumentIngestionService
from app.services.rag_gateway import RAGGatewayService


def get_rag_gateway_service(request: Request) -> RAGGatewayService:
    return request.app.state.rag_gateway


def get_document_ingestion_service(request: Request) -> DocumentIngestionService:
    return request.app.state.documents
