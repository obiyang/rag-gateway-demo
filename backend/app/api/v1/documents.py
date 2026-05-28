from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.dependencies import get_document_ingestion_service
from app.schemas.documents import (
    DocumentDetail,
    DocumentListResponse,
    ReindexRequest,
    ReindexResponse,
)
from app.services.document_ingestion import (
    DocumentIngestionError,
    DocumentIngestionService,
    DocumentNotFoundError,
    DocumentParsingError,
    EmbeddingProviderError,
    UnsupportedDocumentTypeError,
)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentDetail, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    metadata: str | None = Form(default=None),
    ingestion: DocumentIngestionService = Depends(get_document_ingestion_service),
) -> DocumentDetail:
    try:
        parsed_metadata = _parse_metadata(metadata)
        return await ingestion.ingest_upload(file=file, metadata=parsed_metadata)
    except UnsupportedDocumentTypeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DocumentParsingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except EmbeddingProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except DocumentIngestionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post("/reindex", response_model=ReindexResponse)
async def reindex_documents(
    payload: ReindexRequest | None = Body(default=None),
    ingestion: DocumentIngestionService = Depends(get_document_ingestion_service),
) -> ReindexResponse:
    try:
        return await ingestion.reindex(document_id=payload.document_id if payload else None)
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except EmbeddingProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ingestion: DocumentIngestionService = Depends(get_document_ingestion_service),
) -> DocumentListResponse:
    return await ingestion.list_documents(limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentDetail)
async def get_document(
    document_id: UUID,
    ingestion: DocumentIngestionService = Depends(get_document_ingestion_service),
) -> DocumentDetail:
    document = await ingestion.get_document(document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} was not found.",
        )
    return document


def _parse_metadata(raw_metadata: str | None) -> dict[str, str | int | float | bool]:
    if raw_metadata is None or not raw_metadata.strip():
        return {}

    try:
        metadata = json.loads(raw_metadata)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="metadata must be valid JSON.",
        ) from exc

    if not isinstance(metadata, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="metadata must be a JSON object.",
        )

    invalid_values = [
        key for key, value in metadata.items() if not isinstance(value, str | int | float | bool)
    ]
    if invalid_values:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="metadata values must be strings, numbers, or booleans.",
        )

    return metadata
