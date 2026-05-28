from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

QueryType = Literal["simple", "normal", "ambiguous", "complex"]


TOP_K_BY_QUERY_TYPE: dict[QueryType, int] = {
    "simple": 3,
    "normal": 5,
    "ambiguous": 10,
    "complex": 20,
}


@dataclass(frozen=True, slots=True)
class QueryAnalysis:
    query_type: QueryType
    top_k: int
    reasons: list[str] = field(default_factory=list)


class QueryAnalyzer:
    _complex_markers = (
        "analyze",
        "compare",
        "contrast",
        "tradeoff",
        "tradeoffs",
        "troubleshoot",
        "debug",
        "architecture",
        "migration",
        "workflow",
        "step-by-step",
        "end-to-end",
        "pros and cons",
        "root cause",
        "dependencies",
        "integration",
        "implement",
        "strategy",
    )
    _ambiguous_markers = (
        "it",
        "this",
        "that",
        "they",
        "them",
        "thing",
        "stuff",
        "something",
        "anything",
        "best",
        "better",
        "recommend",
        "should i",
        "what about",
        "how about",
        "help",
    )
    _question_words = {"who", "what", "when", "where", "which", "how", "why"}

    def analyze(self, query: str) -> QueryAnalysis:
        normalized = self._normalize(query)
        words = self._words(normalized)
        reasons: list[str] = []

        if self._is_complex(normalized, words, reasons):
            return self._analysis("complex", reasons)

        if self._is_ambiguous(normalized, words, reasons):
            return self._analysis("ambiguous", reasons)

        if self._is_simple(normalized, words, reasons):
            return self._analysis("simple", reasons)

        reasons.append("default normal retrieval depth")
        return self._analysis("normal", reasons)

    def _is_complex(self, normalized: str, words: list[str], reasons: list[str]) -> bool:
        marker_matches = [marker for marker in self._complex_markers if marker in normalized]
        if marker_matches:
            reasons.append(f"complex marker: {marker_matches[0]}")
            return True

        if len(words) >= 18:
            reasons.append("long multi-clause query")
            return True

        if normalized.count("?") >= 2:
            reasons.append("multiple questions")
            return True

        if len(re.findall(r"\b(and|or|versus|vs|with|without)\b", normalized)) >= 3:
            reasons.append("many logical connectors")
            return True

        return False

    def _is_ambiguous(self, normalized: str, words: list[str], reasons: list[str]) -> bool:
        if len(words) <= 3 and not self._starts_with_question_word(words):
            reasons.append("very short query without a question word")
            return True

        marker_matches = [
            marker
            for marker in self._ambiguous_markers
            if re.search(rf"\b{re.escape(marker)}\b", normalized)
        ]
        if marker_matches and len(words) <= 10:
            reasons.append(f"ambiguous marker: {marker_matches[0]}")
            return True

        if normalized in {"how does it work", "how do i use it", "what is this"}:
            reasons.append("referential query without a clear subject")
            return True

        return False

    def _is_simple(self, normalized: str, words: list[str], reasons: list[str]) -> bool:
        if len(words) <= 8 and self._starts_with_question_word(words):
            reasons.append("short single-intent question")
            return True

        if len(words) <= 5:
            reasons.append("short keyword-style lookup")
            return True

        return False

    def _analysis(self, query_type: QueryType, reasons: list[str]) -> QueryAnalysis:
        return QueryAnalysis(
            query_type=query_type,
            top_k=TOP_K_BY_QUERY_TYPE[query_type],
            reasons=reasons,
        )

    def _normalize(self, query: str) -> str:
        return re.sub(r"\s+", " ", query.strip().lower())

    def _words(self, normalized: str) -> list[str]:
        return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", normalized)

    def _starts_with_question_word(self, words: list[str]) -> bool:
        return bool(words and words[0] in self._question_words)
