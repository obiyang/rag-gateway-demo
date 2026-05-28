from __future__ import annotations

import os
from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("POSTGRES_DSN", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("ELASTICSEARCH_URL", "http://localhost:9200")
os.environ.setdefault("AUTO_CREATE_TABLES", "false")


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    import app.main as main
    from app.core.config import get_settings

    @asynccontextmanager
    async def test_lifespan(app) -> AsyncIterator[None]:
        app.state.postgres = FakeDependency("postgres")
        app.state.redis = FakeDependency("redis")
        app.state.elasticsearch = FakeDependency("elasticsearch")
        app.state.vertex_ai = FakeDependency("vertex_ai")
        app.state.rag_gateway = None
        yield

    get_settings.cache_clear()
    monkeypatch.setattr(main, "lifespan", test_lifespan)
    app = main.create_app()
    with TestClient(app) as test_client:
        yield test_client


class FakeDependency:
    def __init__(self, name: str) -> None:
        self.name = name

    async def ping(self) -> bool:
        return True
