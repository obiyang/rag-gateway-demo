from fastapi.testclient import TestClient

from app.dependencies import get_rag_gateway_service
from app.schemas.rag import (
    QueryAnalysisResult,
    RAGQueryRequest,
    RAGQueryResponse,
    SourceCitation,
)


def test_root(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_liveness(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["dependencies"] == []


def test_query_endpoint_returns_answer_with_sources(client: TestClient) -> None:
    class FakeRAGGatewayService:
        async def query(self, payload: RAGQueryRequest) -> RAGQueryResponse:
            assert payload.query == "How do I authenticate?"
            return RAGQueryResponse(
                answer="Use a bearer token.",
                sources=[
                    SourceCitation(
                        document="api_guide.md",
                        section="Authentication",
                        chunk_id="doc-1:0",
                    )
                ],
                query_analysis=QueryAnalysisResult(
                    query_type="simple",
                    top_k=3,
                    reasons=["short single-intent question"],
                ),
            )

    client.app.dependency_overrides[get_rag_gateway_service] = FakeRAGGatewayService
    response = client.post("/query", json={"query": "How do I authenticate?"})
    client.app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "query_id": None,
        "answer": "Use a bearer token.",
        "cache_hit": False,
        "latency_ms": 0.0,
        "confidence_score": 0.0,
        "sources": [
            {
                "document": "api_guide.md",
                "section": "Authentication",
                "chunk_id": "doc-1:0",
            }
        ],
        "chunks": [],
        "query_analysis": {
            "query_type": "simple",
            "top_k": 3,
            "reasons": ["short single-intent question"],
        },
    }
