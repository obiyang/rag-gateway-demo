from app.services.vertex_ai import MockEmbeddingProvider, MockLLMProvider


def test_mock_embeddings_are_deterministic() -> None:
    provider = MockEmbeddingProvider()

    first = provider.embed_query("Why does the API return 403?")
    second = provider.embed_query("Why does the API return 403?")

    assert first == second
    assert len(first) == provider.dimensions


def test_mock_llm_returns_context_grounded_answer() -> None:
    prompt = "\n".join(
        [
            "Question: Why does the API return 403?",
            "",
            "Context:",
            "[Source 1]",
            "document: api_auth.md",
            "section: Why the API Returns 403",
            "chunk_id: doc-1:0",
            "content:",
            (
                "A `403 Forbidden` response means the token was accepted but the "
                "caller is not authorized for the requested resource or action."
            ),
        ]
    )

    response = MockLLMProvider().invoke(prompt)

    assert "403 Forbidden" in response.content
    assert "not authorized" in response.content
