from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from fastapi import UploadFile
from sqlalchemy import func, select

from app.core.config import Settings
from app.models.document import Document
from app.schemas.documents import (
    DocumentDetail,
    DocumentListResponse,
    ReindexFailure,
    ReindexResponse,
)
from app.services.document_chunker import DocumentChunk, DocumentChunker
from app.services.document_parser import (
    DocumentParser,
    DocumentParsingError,
    UnsupportedDocumentTypeError,
)
from app.services.elasticsearch import ElasticsearchService
from app.services.postgres import PostgresService
from app.services.vertex_ai import VertexAIService

logger = structlog.get_logger(__name__)


class DocumentIngestionError(RuntimeError):
    pass


class DocumentNotFoundError(DocumentIngestionError):
    pass


class EmbeddingProviderError(DocumentIngestionError):
    pass


class DocumentIngestionService:
    def __init__(
        self,
        settings: Settings,
        postgres: PostgresService,
        elasticsearch: ElasticsearchService,
        vertex_ai: VertexAIService,
    ) -> None:
        self.settings = settings
        self.postgres = postgres
        self.elasticsearch = elasticsearch
        self.vertex_ai = vertex_ai
        self.parser = DocumentParser()
        self.chunker = DocumentChunker(
            chunk_size=settings.document_chunk_size,
            chunk_overlap=settings.document_chunk_overlap,
        )

    async def ingest_upload(
        self,
        file: UploadFile,
        metadata: dict[str, str | int | float | bool],
    ) -> DocumentDetail:
        filename = file.filename or "uploaded-document"
        content = await file.read()
        self._validate_upload(filename=filename, content=content)

        try:
            sections = self.parser.parse(filename=filename, content=content)
            chunks = self.chunker.chunk(sections)
        except (DocumentParsingError, UnsupportedDocumentTypeError):
            raise
        except Exception as exc:
            raise DocumentIngestionError(f"Could not parse document: {exc}") from exc

        if not chunks:
            raise DocumentIngestionError("Document did not produce any chunks.")

        source_hash = hashlib.sha256(content).hexdigest()
        document = await self._create_document(
            filename=filename,
            content_type=file.content_type,
            source_hash=source_hash,
            metadata={
                **metadata,
                "file_size_bytes": len(content),
                "section_count": len(sections),
            },
        )

        try:
            embeddings = await self._embed_chunks(chunks)
            await self.elasticsearch.ensure_chunks_index(
                index_name=self.settings.elasticsearch_chunks_index,
                embedding_dimensions=len(embeddings[0]),
            )
            await self.elasticsearch.delete_document_chunks(
                index_name=self.settings.elasticsearch_chunks_index,
                document_id=document.id,
            )
            await self.elasticsearch.index_document_chunks(
                index_name=self.settings.elasticsearch_chunks_index,
                document=document,
                chunks=chunks,
                embeddings=embeddings,
            )
            document = await self._set_document_status(
                document_id=document.id,
                status="indexed",
                chunk_count=len(chunks),
            )
            await self._bump_corpus_version()
            return DocumentDetail.model_validate(document)
        except Exception as exc:
            await self._set_document_status(
                document_id=document.id,
                status="failed",
                error_message=str(exc),
            )
            if isinstance(exc, EmbeddingProviderError):
                raise
            raise DocumentIngestionError(f"Could not ingest document: {exc}") from exc

    async def reindex(self, document_id: UUID | None = None) -> ReindexResponse:
        documents = (
            [await self._get_document_model_or_raise(document_id)]
            if document_id
            else await self._list_document_models()
        )

        indexed_ids: list[UUID] = []
        failures: list[ReindexFailure] = []

        for document in documents:
            try:
                chunks = await self._load_existing_chunks(document.id)
                if not chunks:
                    raise DocumentIngestionError(
                        "No existing Elasticsearch chunks were found for this document."
                    )
                embeddings = await self._embed_chunks(chunks)
                await self.elasticsearch.ensure_chunks_index(
                    index_name=self.settings.elasticsearch_chunks_index,
                    embedding_dimensions=len(embeddings[0]),
                )
                await self.elasticsearch.delete_document_chunks(
                    index_name=self.settings.elasticsearch_chunks_index,
                    document_id=document.id,
                )
                await self.elasticsearch.index_document_chunks(
                    index_name=self.settings.elasticsearch_chunks_index,
                    document=document,
                    chunks=chunks,
                    embeddings=embeddings,
                )
                await self._set_document_status(
                    document_id=document.id,
                    status="indexed",
                    chunk_count=len(chunks),
                )
                indexed_ids.append(document.id)
            except Exception as exc:
                await self._set_document_status(
                    document_id=document.id,
                    status="failed",
                    error_message=str(exc),
                )
                failures.append(ReindexFailure(document_id=document.id, error=str(exc)))

        if indexed_ids:
            await self._bump_corpus_version()

        return ReindexResponse(
            document_ids=indexed_ids,
            indexed_count=len(indexed_ids),
            failed=failures,
        )

    async def list_documents(self, limit: int, offset: int) -> DocumentListResponse:
        async with self.postgres.session() as session:
            total = await session.scalar(select(func.count()).select_from(Document))
            result = await session.execute(
                select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
            )
            documents = list(result.scalars().all())

        return DocumentListResponse(
            items=[DocumentDetail.model_validate(document) for document in documents],
            total=total or 0,
            limit=limit,
            offset=offset,
        )

    async def get_document(self, document_id: UUID) -> DocumentDetail | None:
        async with self.postgres.session() as session:
            document = await session.get(Document, document_id)
            return DocumentDetail.model_validate(document) if document else None

    def _validate_upload(self, filename: str, content: bytes) -> None:
        extension = Path(filename).suffix.lower()
        if extension not in self.parser.supported_extensions:
            supported = ", ".join(sorted(self.parser.supported_extensions))
            raise UnsupportedDocumentTypeError(
                f"Unsupported document type '{extension or 'unknown'}'. "
                f"Supported types: {supported}."
            )

        max_bytes = self.settings.document_max_upload_size_mb * 1024 * 1024
        if len(content) > max_bytes:
            raise DocumentIngestionError(
                f"Document is too large. Maximum size is "
                f"{self.settings.document_max_upload_size_mb} MB."
            )

        if not content:
            raise DocumentIngestionError("Document is empty.")

    async def _create_document(
        self,
        filename: str,
        content_type: str | None,
        source_hash: str,
        metadata: dict[str, Any],
    ) -> Document:
        async with self.postgres.session() as session:
            document = Document(
                filename=filename,
                content_type=content_type,
                file_extension=Path(filename).suffix.lower(),
                source_hash=source_hash,
                status="processing",
                document_metadata=metadata,
            )
            session.add(document)
            await session.commit()
            await session.refresh(document)
            return document

    async def _set_document_status(
        self,
        document_id: UUID,
        status: str,
        chunk_count: int | None = None,
        error_message: str | None = None,
    ) -> Document:
        async with self.postgres.session() as session:
            document = await session.get(Document, document_id)
            if document is None:
                raise DocumentNotFoundError(f"Document {document_id} was not found.")

            document.status = status
            if chunk_count is not None:
                document.chunk_count = chunk_count
            document.error_message = error_message

            await session.commit()
            await session.refresh(document)
            return document

    async def _get_document_model_or_raise(self, document_id: UUID) -> Document:
        async with self.postgres.session() as session:
            document = await session.get(Document, document_id)
            if document is None:
                raise DocumentNotFoundError(f"Document {document_id} was not found.")
            return document

    async def _list_document_models(self) -> list[Document]:
        async with self.postgres.session() as session:
            result = await session.execute(select(Document).order_by(Document.created_at.desc()))
            return list(result.scalars().all())

    async def _embed_chunks(self, chunks: list[DocumentChunk]) -> list[list[float]]:
        try:
            embeddings = await self.vertex_ai.embed_documents([chunk.text for chunk in chunks])
        except Exception as exc:
            raise EmbeddingProviderError(f"Could not generate Vertex AI embeddings: {exc}") from exc

        if len(embeddings) != len(chunks):
            raise EmbeddingProviderError("Vertex AI returned an unexpected number of embeddings.")
        if not embeddings or not embeddings[0]:
            raise EmbeddingProviderError("Vertex AI returned empty embeddings.")
        return embeddings

    async def _load_existing_chunks(self, document_id: UUID) -> list[DocumentChunk]:
        sources = await self.elasticsearch.fetch_document_chunks(
            index_name=self.settings.elasticsearch_chunks_index,
            document_id=document_id,
        )

        chunks: list[DocumentChunk] = []
        for source in sources:
            chunks.append(
                DocumentChunk(
                    index=int(source["chunk_index"]),
                    text=str(source["text"]),
                    section_title=str(source.get("section_title") or "Document"),
                    section_index=int(source.get("section_index") or 0),
                    metadata=dict(source.get("metadata") or {}),
                )
            )
        return chunks

    async def _bump_corpus_version(self) -> None:
        try:
            version = await self.postgres.bump_corpus_version()
        except Exception as exc:
            logger.exception("corpus_version_bump_failed")
            raise DocumentIngestionError("Could not update corpus version.") from exc

        logger.info("corpus_version_bumped", corpus_version=version)
