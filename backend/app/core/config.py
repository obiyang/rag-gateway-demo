from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "RAG Gateway"
    app_version: str = "0.1.0"
    environment: Literal["local", "development", "staging", "production", "test"] = "local"
    debug: bool = False
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"
    enable_docs: bool = True
    cors_origins: list[str] = Field(default_factory=list)

    postgres_dsn: str = "postgresql+asyncpg://rag_gateway:rag_gateway@postgres:5432/rag_gateway"
    redis_url: str = "redis://redis:6379/0"
    elasticsearch_url: str = "http://elasticsearch:9200"

    use_mock_ai: bool = False
    vertex_ai_project: str | None = None
    vertex_ai_location: str = "us-central1"
    vertex_ai_chat_model: str = "gemini-2.0-flash"
    vertex_ai_embedding_model: str = "text-embedding-005"

    auto_create_tables: bool = True
    document_chunk_size: int = 1200
    document_chunk_overlap: int = 150
    document_max_upload_size_mb: int = 20
    elasticsearch_chunks_index: str = "rag-document-chunks"
    hybrid_bm25_weight: float = 0.4
    hybrid_vector_weight: float = 0.6
    hybrid_candidate_multiplier: int = 5
    query_cache_ttl_seconds: int = 300
    groundedness_min_confidence: float = 0.25
    groundedness_min_support_score: float = 0.35

    health_check_timeout_seconds: float = 2.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return json.loads(stripped)
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
