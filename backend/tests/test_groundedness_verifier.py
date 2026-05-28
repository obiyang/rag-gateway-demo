from app.schemas.rag import SourceCitation
from app.services.groundedness_verifier import GroundednessVerifier


def test_groundedness_verifier_allows_supported_answer() -> None:
    verifier = GroundednessVerifier()

    result = verifier.verify(
        answer="Use a bearer token for authentication.",
        chunks=[
            {
                "text": "Authentication requires a bearer token in the Authorization header.",
            }
        ],
        sources=[
            SourceCitation(
                document="api_guide.md",
                section="Authentication",
                chunk_id="doc-1:0",
            )
        ],
        retrieval_confidence=0.8,
        min_confidence=0.25,
        min_support_score=0.35,
    )

    assert result.supported is True
    assert result.confidence_score > 0.0


def test_groundedness_verifier_blocks_missing_citations() -> None:
    verifier = GroundednessVerifier()

    result = verifier.verify(
        answer="Use a bearer token for authentication.",
        chunks=[
            {
                "text": "Authentication requires a bearer token in the Authorization header.",
            }
        ],
        sources=[],
        retrieval_confidence=0.8,
        min_confidence=0.25,
        min_support_score=0.35,
    )

    assert result.supported is False
    assert "missing citations" in result.reasons


def test_groundedness_verifier_blocks_low_context_support() -> None:
    verifier = GroundednessVerifier()

    result = verifier.verify(
        answer="Rotate the database password every seven days.",
        chunks=[
            {
                "text": "Authentication requires a bearer token in the Authorization header.",
            }
        ],
        sources=[
            SourceCitation(
                document="api_guide.md",
                section="Authentication",
                chunk_id="doc-1:0",
            )
        ],
        retrieval_confidence=0.8,
        min_confidence=0.25,
        min_support_score=0.35,
    )

    assert result.supported is False
    assert "low context support" in result.reasons
