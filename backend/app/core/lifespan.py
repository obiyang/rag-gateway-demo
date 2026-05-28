from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.services.document_ingestion import DocumentIngestionService
from app.services.elasticsearch import ElasticsearchService
from app.services.groundedness_verifier import GroundednessVerifier
from app.services.postgres import PostgresService
from app.services.query_analyzer import QueryAnalyzer
from app.services.rag_gateway import RAGGatewayService
from app.services.redis import RedisService
from app.services.vertex_ai import VertexAIService


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    app.state.postgres = PostgresService(settings.postgres_dsn)
    app.state.redis = RedisService(settings.redis_url)
    app.state.elasticsearch = ElasticsearchService(settings.elasticsearch_url)
    app.state.vertex_ai = VertexAIService(settings)
    app.state.query_analyzer = QueryAnalyzer()
    app.state.groundedness_verifier = GroundednessVerifier()
    app.state.documents = DocumentIngestionService(
        settings=settings,
        postgres=app.state.postgres,
        elasticsearch=app.state.elasticsearch,
        vertex_ai=app.state.vertex_ai,
    )
    app.state.rag_gateway = RAGGatewayService(
        settings=settings,
        postgres=app.state.postgres,
        redis=app.state.redis,
        elasticsearch=app.state.elasticsearch,
        vertex_ai=app.state.vertex_ai,
        query_analyzer=app.state.query_analyzer,
        groundedness_verifier=app.state.groundedness_verifier,
    )

    try:
        if settings.auto_create_tables:
            await app.state.postgres.create_schema()
        yield
    finally:
        await app.state.elasticsearch.close()
        await app.state.redis.close()
        await app.state.postgres.close()
