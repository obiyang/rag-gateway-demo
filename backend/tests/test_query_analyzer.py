import pytest

from app.services.query_analyzer import QueryAnalyzer


@pytest.mark.parametrize(
    ("query", "expected_type", "expected_top_k"),
    [
        ("How do I authenticate?", "simple", 3),
        (
            "Where are webhook retry settings configured for production alerts and delivery logs",
            "normal",
            5,
        ),
        ("How does it work?", "ambiguous", 10),
        (
            "Compare authentication and token refresh tradeoffs across mobile and web clients.",
            "complex",
            20,
        ),
    ],
)
def test_query_analyzer_classifies_queries_and_selects_top_k(
    query: str,
    expected_type: str,
    expected_top_k: int,
) -> None:
    analysis = QueryAnalyzer().analyze(query)

    assert analysis.query_type == expected_type
    assert analysis.top_k == expected_top_k
    assert analysis.reasons
