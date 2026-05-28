from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentStatus = Literal["processing", "indexed", "failed"]
MetadataValue = str | int | float | bool


class DocumentDetail(BaseModel):
    id: UUID
    filename: str
    content_type: str | None
    file_extension: str
    source_hash: str
    status: DocumentStatus
    chunk_count: int
    metadata: dict[str, MetadataValue] = Field(
        default_factory=dict,
        validation_alias="document_metadata",
    )
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class DocumentListResponse(BaseModel):
    items: list[DocumentDetail]
    total: int
    limit: int
    offset: int


class ReindexRequest(BaseModel):
    document_id: UUID | None = None


class ReindexFailure(BaseModel):
    document_id: UUID
    error: str


class ReindexResponse(BaseModel):
    document_ids: list[UUID]
    indexed_count: int
    failed: list[ReindexFailure] = Field(default_factory=list)
