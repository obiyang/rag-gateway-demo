from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.schemas.rag import SourceCitation

SAFE_FALLBACK_ANSWER = (
    "I couldn't find enough information in the internal documentation to answer this confidently."
)


@dataclass(frozen=True, slots=True)
class GroundednessResult:
    supported: bool
    confidence_score: float
    support_score: float
    reasons: list[str] = field(default_factory=list)


class GroundednessVerifier:
    _stopwords = {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "use",
        "with",
        "you",
        "your",
    }

    def verify(
        self,
        answer: str,
        chunks: list[dict[str, Any]],
        sources: list[SourceCitation],
        retrieval_confidence: float,
        min_confidence: float,
        min_support_score: float,
    ) -> GroundednessResult:
        reasons: list[str] = []
        support_score = self._support_score(answer=answer, chunks=chunks)
        confidence_score = round(min(retrieval_confidence, support_score), 4)

        if not sources:
            reasons.append("missing citations")

        if retrieval_confidence < min_confidence:
            reasons.append("low retrieval confidence")

        if support_score < min_support_score:
            reasons.append("low context support")

        return GroundednessResult(
            supported=not reasons,
            confidence_score=confidence_score,
            support_score=support_score,
            reasons=reasons,
        )

    def _support_score(self, answer: str, chunks: list[dict[str, Any]]) -> float:
        answer_tokens = self._content_tokens(answer)
        if not answer_tokens:
            return 0.0

        context_text = " ".join(str(chunk.get("text") or "") for chunk in chunks)
        context_tokens = set(self._content_tokens(context_text))
        if not context_tokens:
            return 0.0

        supported_tokens = [token for token in answer_tokens if token in context_tokens]
        return round(len(supported_tokens) / len(answer_tokens), 4)

    def _content_tokens(self, text: str) -> list[str]:
        tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower())
        return [
            token
            for token in tokens
            if len(token) >= 3 and token not in self._stopwords
        ]
