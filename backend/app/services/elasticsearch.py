from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any
from uuid import UUID

from elasticsearch import AsyncElasticsearch, NotFoundError
from elasticsearch.helpers import async_bulk

if TYPE_CHECKING:
    from app.models.document import Document
    from app.services.document_chunker import DocumentChunk


class ElasticsearchService:
    def __init__(self, url: str) -> None:
        self.client = AsyncElasticsearch(hosts=[url])

    async def ping(self) -> bool:
        return bool(await self.client.ping())

    async def ensure_chunks_index(self, index_name: str, embedding_dimensions: int) -> None:
        exists = await self.client.indices.exists(index=index_name)
        if exists:
            return

        await self.client.indices.create(
            index=index_name,
            mappings={
                "properties": {
                    "document_id": {"type": "keyword"},
                    "chunk_id": {"type": "keyword"},
                    "chunk_index": {"type": "integer"},
                    "section_index": {"type": "integer"},
                    "section_title": {
                        "type": "text",
                        "fields": {"keyword": {"type": "keyword"}},
                    },
                    "filename": {"type": "keyword"},
                    "content_type": {"type": "keyword"},
                    "text": {"type": "text"},
                    "embedding": {
                        "type": "dense_vector",
                        "dims": embedding_dimensions,
                        "index": True,
                        "similarity": "cosine",
                    },
                    "metadata": {"type": "object", "enabled": True},
                    "created_at": {"type": "date"},
                }
            },
        )

    async def index_document_chunks(
        self,
        index_name: str,
        document: "Document",
        chunks: list["DocumentChunk"],
        embeddings: list[list[float]],
    ) -> None:
        actions: list[dict[str, Any]] = []
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            chunk_id = f"{document.id}:{chunk.index}"
            actions.append(
                {
                    "_op_type": "index",
                    "_index": index_name,
                    "_id": chunk_id,
                    "_source": {
                        "document_id": str(document.id),
                        "chunk_id": chunk_id,
                        "chunk_index": chunk.index,
                        "section_index": chunk.section_index,
                        "section_title": chunk.section_title,
                        "filename": document.filename,
                        "content_type": document.content_type,
                        "text": chunk.text,
                        "embedding": embedding,
                        "metadata": {
                            **document.document_metadata,
                            **chunk.metadata,
                        },
                        "created_at": document.created_at.isoformat(),
                    },
                }
            )

        if actions:
            await async_bulk(self.client, actions, refresh=True)

    async def delete_document_chunks(self, index_name: str, document_id: UUID) -> None:
        try:
            await self.client.delete_by_query(
                index=index_name,
                query={"term": {"document_id": str(document_id)}},
                conflicts="proceed",
                refresh=True,
            )
        except NotFoundError:
            return

    async def fetch_document_chunks(
        self,
        index_name: str,
        document_id: UUID,
        size: int = 10_000,
    ) -> list[dict[str, Any]]:
        try:
            response = await self.client.search(
                index=index_name,
                query={"term": {"document_id": str(document_id)}},
                sort=[{"chunk_index": {"order": "asc"}}],
                size=size,
            )
        except NotFoundError:
            return []

        return [hit["_source"] for hit in response["hits"]["hits"]]

    async def search_similar_chunks(
        self,
        index_name: str,
        query_embedding: list[float],
        top_k: int,
        filters: dict[str, str | int | float | bool] | None = None,
    ) -> list[dict[str, Any]]:
        filter_clauses = self._build_metadata_filters(filters or {})
        try:
            response = await self.client.search(
                index=index_name,
                knn={
                    "field": "embedding",
                    "query_vector": query_embedding,
                    "k": top_k,
                    "num_candidates": max(top_k * 5, 50),
                    **({"filter": filter_clauses} if filter_clauses else {}),
                },
                _source=[
                    "chunk_id",
                    "document_id",
                    "filename",
                    "section_title",
                    "text",
                    "metadata",
                ],
                size=top_k,
            )
        except NotFoundError:
            return []

        return [
            {
                **hit["_source"],
                "score": hit.get("_score"),
            }
            for hit in response["hits"]["hits"]
        ]

    async def hybrid_search_chunks(
        self,
        index_name: str,
        query_text: str,
        query_embedding: list[float],
        top_k: int,
        filters: dict[str, str | int | float | bool] | None = None,
        bm25_weight: float = 0.4,
        vector_weight: float = 0.6,
        candidate_multiplier: int = 5,
    ) -> list[dict[str, Any]]:
        candidate_size = max(top_k * candidate_multiplier, top_k, 10)
        bm25_results, vector_results = await asyncio.gather(
            self._search_keyword_chunks(
                index_name=index_name,
                query_text=query_text,
                size=candidate_size,
                filters=filters,
            ),
            self._search_vector_chunks(
                index_name=index_name,
                query_embedding=query_embedding,
                size=candidate_size,
                filters=filters,
            ),
        )

        return self._merge_hybrid_results(
            bm25_results=bm25_results,
            vector_results=vector_results,
            top_k=top_k,
            bm25_weight=bm25_weight,
            vector_weight=vector_weight,
        )

    async def _search_keyword_chunks(
        self,
        index_name: str,
        query_text: str,
        size: int,
        filters: dict[str, str | int | float | bool] | None,
    ) -> list[dict[str, Any]]:
        filter_clauses = self._build_metadata_filters(filters or {})
        try:
            response = await self.client.search(
                index=index_name,
                query={
                    "bool": {
                        "must": [
                            {
                                "multi_match": {
                                    "query": query_text,
                                    "fields": ["text^3", "section_title^2", "filename"],
                                    "type": "best_fields",
                                }
                            }
                        ],
                        **({"filter": filter_clauses} if filter_clauses else {}),
                    }
                },
                _source=[
                    "chunk_id",
                    "document_id",
                    "filename",
                    "section_title",
                    "text",
                    "metadata",
                ],
                size=size,
            )
        except NotFoundError:
            return []

        return self._hits_to_scored_sources(response, score_key="bm25_raw_score")

    async def _search_vector_chunks(
        self,
        index_name: str,
        query_embedding: list[float],
        size: int,
        filters: dict[str, str | int | float | bool] | None,
    ) -> list[dict[str, Any]]:
        filter_clauses = self._build_metadata_filters(filters or {})
        try:
            response = await self.client.search(
                index=index_name,
                knn={
                    "field": "embedding",
                    "query_vector": query_embedding,
                    "k": size,
                    "num_candidates": max(size * 2, 50),
                    **({"filter": filter_clauses} if filter_clauses else {}),
                },
                _source=[
                    "chunk_id",
                    "document_id",
                    "filename",
                    "section_title",
                    "text",
                    "metadata",
                ],
                size=size,
            )
        except NotFoundError:
            return []

        return self._hits_to_scored_sources(response, score_key="vector_raw_score")

    def _hits_to_scored_sources(
        self,
        response: dict[str, Any],
        score_key: str,
    ) -> list[dict[str, Any]]:
        return [
            {
                **hit["_source"],
                score_key: float(hit.get("_score") or 0.0),
            }
            for hit in response["hits"]["hits"]
        ]

    def _merge_hybrid_results(
        self,
        bm25_results: list[dict[str, Any]],
        vector_results: list[dict[str, Any]],
        top_k: int,
        bm25_weight: float,
        vector_weight: float,
    ) -> list[dict[str, Any]]:
        bm25_scores = self._normalize_scores(bm25_results, "bm25_raw_score")
        vector_scores = self._normalize_scores(vector_results, "vector_raw_score")
        merged: dict[str, dict[str, Any]] = {}

        for result in [*bm25_results, *vector_results]:
            chunk_id = str(result.get("chunk_id") or "")
            if not chunk_id:
                continue

            existing = merged.setdefault(chunk_id, {**result})
            existing.update({key: value for key, value in result.items() if value is not None})
            existing["bm25_score"] = bm25_scores.get(chunk_id, existing.get("bm25_score", 0.0))
            existing["vector_score"] = vector_scores.get(
                chunk_id,
                existing.get("vector_score", 0.0),
            )

        for result in merged.values():
            bm25_score = float(result.get("bm25_score") or 0.0)
            vector_score = float(result.get("vector_score") or 0.0)
            result["score"] = (bm25_weight * bm25_score) + (vector_weight * vector_score)
            result["retrieval"] = {
                "bm25_score": bm25_score,
                "vector_score": vector_score,
                "combined_score": result["score"],
            }

        return sorted(
            merged.values(),
            key=lambda item: float(item.get("score") or 0.0),
            reverse=True,
        )[:top_k]

    def _normalize_scores(
        self,
        results: list[dict[str, Any]],
        score_key: str,
    ) -> dict[str, float]:
        scored = [
            (str(result.get("chunk_id") or ""), float(result.get(score_key) or 0.0))
            for result in results
            if result.get("chunk_id")
        ]
        if not scored:
            return {}

        values = [score for _, score in scored]
        min_score = min(values)
        max_score = max(values)
        if max_score == min_score:
            return {chunk_id: 1.0 for chunk_id, score in scored if score > 0}

        return {
            chunk_id: (score - min_score) / (max_score - min_score)
            for chunk_id, score in scored
        }

    def _build_metadata_filters(
        self,
        filters: dict[str, str | int | float | bool],
    ) -> list[dict[str, Any]]:
        clauses: list[dict[str, Any]] = []
        for key, value in filters.items():
            clauses.append({"term": {f"metadata.{key}": value}})
        return clauses

    async def close(self) -> None:
        await self.client.close()
