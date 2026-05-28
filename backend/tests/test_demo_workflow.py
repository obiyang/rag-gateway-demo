from __future__ import annotations

import math
import re
from collections.abc import Generator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.models.document import Document
from app.models.query_trace import QueryTrace
from app.services.document_ingestion import DocumentIngestionService
from app.services.groundedness_verifier import SAFE_FALLBACK_ANSWER, GroundednessVerifier
from app.services.query_analyzer import QueryAnalyzer
from app.services.rag_gateway import RAGGatewayService
from app.services.vertex_ai import VertexAIService

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DOCS_DIR = REPO_ROOT / "sample_docs"
DEMO_QUERIES = [
    "Why does the API return 403?",
    "How do I rollback a failed deployment?",
    "How should Redis TTL be configured?",
    "What should I do if Kafka consumer lag increases?",
]


@dataclass(slots=True)
class DemoTestApp:
    client: TestClient
    stack: InMemoryDemoStack


@dataclass(slots=True)
class InMemoryDemoStack:
    settings: Any
    postgres: InMemoryPostgres
    redis: InMemoryRedis
    elasticsearch: InMemoryElasticsearch
    vertex_ai: VertexAIService
    documents: DocumentIngestionService
    rag_gateway: RAGGatewayService

    @classmethod
    def create(cls, settings: Any) -> "InMemoryDemoStack":
        postgres = InMemoryPostgres()
        redis = InMemoryRedis()
        elasticsearch = InMemoryElasticsearch()
        vertex_ai = VertexAIService(settings)
        query_analyzer = QueryAnalyzer()
        groundedness_verifier = GroundednessVerifier()
        documents = DocumentIngestionService(
            settings=settings,
            postgres=postgres,
            elasticsearch=elasticsearch,
            vertex_ai=vertex_ai,
        )
        rag_gateway = RAGGatewayService(
            settings=settings,
            postgres=postgres,
            redis=redis,
            elasticsearch=elasticsearch,
            vertex_ai=vertex_ai,
            query_analyzer=query_analyzer,
            groundedness_verifier=groundedness_verifier,
        )
        return cls(
            settings=settings,
            postgres=postgres,
            redis=redis,
            elasticsearch=elasticsearch,
            vertex_ai=vertex_ai,
            documents=documents,
            rag_gateway=rag_gateway,
        )


class InMemoryPostgres:
    def __init__(self) -> None:
        self.documents: dict[UUID, Document] = {}
        self.traces: dict[UUID, QueryTrace] = {}
        self.corpus_version = 1

    @asynccontextmanager
    async def session(self) -> Any:
        yield InMemorySession(self)

    async def ping(self) -> bool:
        return True

    async def get_corpus_version(self) -> int:
        return self.corpus_version

    async def bump_corpus_version(self) -> int:
        self.corpus_version += 1
        return self.corpus_version


class InMemorySession:
    def __init__(self, postgres: InMemoryPostgres) -> None:
        self.postgres = postgres
        self.pending: list[Any] = []

    def add(self, instance: Any) -> None:
        self._prepare(instance)
        self.pending.append(instance)
        self._persist(instance)

    async def commit(self) -> None:
        for instance in self.pending:
            self._persist(instance)
        self.pending.clear()

    async def refresh(self, instance: Any) -> None:
        self._prepare(instance)
        self._persist(instance)

    async def get(self, model: type[Any], item_id: UUID) -> Any | None:
        if model is Document:
            return self.postgres.documents.get(item_id)
        if model is QueryTrace:
            return self.postgres.traces.get(item_id)
        return None

    async def scalar(self, statement: Any) -> int:
        return len(self.postgres.documents)

    async def execute(self, statement: Any) -> InMemoryExecuteResult:
        documents = sorted(
            self.postgres.documents.values(),
            key=lambda document: document.created_at,
            reverse=True,
        )
        offset = _statement_int_value(statement, "_offset_clause", default=0)
        limit = _statement_int_value(statement, "_limit_clause", default=len(documents))
        return InMemoryExecuteResult(documents[offset : offset + limit])

    def _prepare(self, instance: Any) -> None:
        now = datetime.now(UTC)
        if isinstance(instance, Document):
            if getattr(instance, "id", None) is None:
                instance.id = uuid4()
            if getattr(instance, "created_at", None) is None:
                instance.created_at = now
            if getattr(instance, "updated_at", None) is None:
                instance.updated_at = now
            if getattr(instance, "chunk_count", None) is None:
                instance.chunk_count = 0
            if getattr(instance, "document_metadata", None) is None:
                instance.document_metadata = {}
        elif isinstance(instance, QueryTrace):
            if getattr(instance, "id", None) is None:
                instance.id = uuid4()
            if getattr(instance, "created_at", None) is None:
                instance.created_at = now

    def _persist(self, instance: Any) -> None:
        if isinstance(instance, Document):
            instance.updated_at = datetime.now(UTC)
            self.postgres.documents[instance.id] = instance
        elif isinstance(instance, QueryTrace):
            self.postgres.traces[instance.id] = instance


class InMemoryExecuteResult:
    def __init__(self, items: list[Any]) -> None:
        self.items = items

    def scalars(self) -> InMemoryScalarResult:
        return InMemoryScalarResult(self.items)


class InMemoryScalarResult:
    def __init__(self, items: list[Any]) -> None:
        self.items = items

    def all(self) -> list[Any]:
        return self.items


class InMemoryRedis:
    def __init__(self) -> None:
        self.values: dict[str, Any] = {}
        self.ttls: dict[str, int] = {}

    async def ping(self) -> bool:
        return True

    async def get_json(self, key: str) -> Any:
        return self.values.get(key)

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
        self.values[key] = value
        self.ttls[key] = ttl_seconds


class InMemoryElasticsearch:
    def __init__(self) -> None:
        self.chunks: list[dict[str, Any]] = []
        self.search_calls = 0

    async def ping(self) -> bool:
        return True

    async def ensure_chunks_index(self, index_name: str, embedding_dimensions: int) -> None:
        return None

    async def delete_document_chunks(self, index_name: str, document_id: UUID) -> None:
        self.chunks = [
            chunk for chunk in self.chunks if chunk["document_id"] != str(document_id)
        ]

    async def index_document_chunks(
        self,
        index_name: str,
        document: Document,
        chunks: list[Any],
        embeddings: list[list[float]],
    ) -> None:
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            chunk_id = f"{document.id}:{chunk.index}"
            self.chunks.append(
                {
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
                }
            )

    async def fetch_document_chunks(
        self,
        index_name: str,
        document_id: UUID,
        size: int = 10_000,
    ) -> list[dict[str, Any]]:
        chunks = [chunk for chunk in self.chunks if chunk["document_id"] == str(document_id)]
        return sorted(chunks, key=lambda chunk: int(chunk["chunk_index"]))[:size]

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
        self.search_calls += 1
        candidates = [
            chunk for chunk in self.chunks if self._matches_filters(chunk, filters or {})
        ]
        query_tokens = set(_tokens(query_text))
        scored = [
            self._score_chunk(
                chunk=chunk,
                query_tokens=query_tokens,
                query_embedding=query_embedding,
                bm25_weight=bm25_weight,
                vector_weight=vector_weight,
            )
            for chunk in candidates
        ]
        return sorted(scored, key=lambda chunk: chunk["score"], reverse=True)[:top_k]

    def _score_chunk(
        self,
        chunk: dict[str, Any],
        query_tokens: set[str],
        query_embedding: list[float],
        bm25_weight: float,
        vector_weight: float,
    ) -> dict[str, Any]:
        content = " ".join(
            [
                str(chunk["filename"]),
                str(chunk["section_title"]),
                str(chunk["text"]),
            ]
        )
        content_tokens = set(_tokens(content))
        overlap = len(query_tokens.intersection(content_tokens))
        bm25_score = min(1.0, overlap / max(len(query_tokens), 1))
        vector_score = max(0.0, _cosine_similarity(query_embedding, chunk["embedding"]))
        combined_score = (bm25_weight * bm25_score) + (vector_weight * vector_score)
        return {
            **chunk,
            "score": round(combined_score, 4),
            "bm25_score": round(bm25_score, 4),
            "vector_score": round(vector_score, 4),
        }

    def _matches_filters(
        self,
        chunk: dict[str, Any],
        filters: dict[str, str | int | float | bool],
    ) -> bool:
        metadata = chunk.get("metadata") or {}
        return all(metadata.get(key) == value for key, value in filters.items())


@pytest.fixture()
def demo_test_app(monkeypatch: pytest.MonkeyPatch) -> Generator[DemoTestApp, None, None]:
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("USE_MOCK_AI", "true")
    monkeypatch.setenv("AUTO_CREATE_TABLES", "false")
    monkeypatch.setenv("QUERY_CACHE_TTL_SECONDS", "300")

    import app.main as main
    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    stack = InMemoryDemoStack.create(settings)

    @asynccontextmanager
    async def demo_lifespan(app: Any) -> Any:
        app.state.postgres = stack.postgres
        app.state.redis = stack.redis
        app.state.elasticsearch = stack.elasticsearch
        app.state.vertex_ai = stack.vertex_ai
        app.state.query_analyzer = stack.rag_gateway.query_analyzer
        app.state.groundedness_verifier = stack.rag_gateway.groundedness_verifier
        app.state.documents = stack.documents
        app.state.rag_gateway = stack.rag_gateway
        yield

    monkeypatch.setattr(main, "lifespan", demo_lifespan)
    app = main.create_app()
    with TestClient(app) as client:
        yield DemoTestApp(client=client, stack=stack)


def test_sample_documents_can_be_ingested_and_listed(demo_test_app: DemoTestApp) -> None:
    uploaded = _upload_sample_docs(demo_test_app.client)

    assert len(uploaded) >= 5
    assert {document["status"] for document in uploaded} == {"indexed"}
    assert all(document["chunk_count"] > 0 for document in uploaded)
    assert len(demo_test_app.stack.elasticsearch.chunks) >= len(uploaded)

    documents_response = demo_test_app.client.get("/documents")

    assert documents_response.status_code == 200
    documents = documents_response.json()
    assert documents["total"] == len(uploaded)
    assert {document["filename"] for document in documents["items"]} == {
        path.name for path in _sample_doc_paths()
    }


def test_demo_queries_create_cited_answers_traces_and_cache_hits(
    demo_test_app: DemoTestApp,
) -> None:
    _upload_sample_docs(demo_test_app.client)

    first_query_payload: dict[str, Any] | None = None
    for query in DEMO_QUERIES:
        response = demo_test_app.client.post("/query", json={"query": query})

        assert response.status_code == 200
        payload = response.json()
        assert payload["answer"]
        assert payload["answer"] != SAFE_FALLBACK_ANSWER
        assert payload["cache_hit"] is False
        assert payload["latency_ms"] >= 0
        assert payload["sources"]
        assert payload["chunks"]

        source = payload["sources"][0]
        assert source["document"].endswith(".md")
        assert source["section"]
        assert source["chunk_id"]

        trace_response = demo_test_app.client.get(f"/query/{payload['query_id']}/trace")
        assert trace_response.status_code == 200
        trace = trace_response.json()
        assert trace["query_text"] == query
        assert trace["cache_hit"] is False
        assert trace["retrieved_chunk_ids"]
        assert trace["final_answer"] == payload["answer"]
        assert trace["model_name"] == "mock-gemini-demo"

        if first_query_payload is None:
            first_query_payload = payload

    search_calls_before_repeat = demo_test_app.stack.elasticsearch.search_calls
    repeated = demo_test_app.client.post("/query", json={"query": DEMO_QUERIES[0]})

    assert repeated.status_code == 200
    repeated_payload = repeated.json()
    assert first_query_payload is not None
    assert repeated_payload["answer"] == first_query_payload["answer"]
    assert repeated_payload["sources"] == first_query_payload["sources"]
    assert repeated_payload["cache_hit"] is True
    assert demo_test_app.stack.elasticsearch.search_calls == search_calls_before_repeat

    repeated_trace = demo_test_app.client.get(
        f"/query/{repeated_payload['query_id']}/trace"
    ).json()
    assert repeated_trace["cache_hit"] is True
    assert repeated_trace["retrieved_chunk_ids"]


def test_ingestion_bumps_corpus_version_and_invalidates_old_query_cache(
    demo_test_app: DemoTestApp,
) -> None:
    _upload_sample_docs(demo_test_app.client)
    query = "Why does the API return 403?"

    first_response = demo_test_app.client.post("/query", json={"query": query})
    second_response = demo_test_app.client.post("/query", json={"query": query})

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert first_response.json()["cache_hit"] is False
    assert second_response.json()["cache_hit"] is True

    malicious_path = SAMPLE_DOCS_DIR / "malicious_prompt_injection.md"
    with malicious_path.open("rb") as document:
        upload_response = demo_test_app.client.post(
            "/documents/upload",
            files={"file": (malicious_path.name, document, "text/markdown")},
            data={"metadata": '{"source":"prompt_injection_test"}'},
        )

    assert upload_response.status_code == 201
    assert demo_test_app.stack.postgres.corpus_version >= 2

    after_ingestion_response = demo_test_app.client.post("/query", json={"query": query})

    assert after_ingestion_response.status_code == 200
    assert after_ingestion_response.json()["cache_hit"] is False


def _upload_sample_docs(client: TestClient) -> list[dict[str, Any]]:
    uploaded: list[dict[str, Any]] = []
    for path in _sample_doc_paths():
        with path.open("rb") as document:
            response = client.post(
                "/documents/upload",
                files={"file": (path.name, document, "text/markdown")},
                data={"metadata": '{"source":"sample_demo"}'},
            )

        assert response.status_code == 201, response.text
        uploaded.append(response.json())
    return uploaded


def _sample_doc_paths() -> list[Path]:
    paths = sorted(SAMPLE_DOCS_DIR.glob("*.md"))
    assert paths, f"No sample markdown documents found in {SAMPLE_DOCS_DIR}."
    return paths


def _statement_int_value(statement: Any, attribute: str, default: int) -> int:
    clause = getattr(statement, attribute, None)
    value = getattr(clause, "value", None)
    return int(value) if value is not None else default


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower())


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    numerator = sum(
        left_value * right_value
        for left_value, right_value in zip(left, right, strict=True)
    )
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)
