from __future__ import annotations

import asyncio
import hashlib
import math
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.core.config import Settings


@dataclass(slots=True)
class VertexAIService:
    settings: "Settings"
    _chat_model: Any | None = None
    _embeddings_model: Any | None = None

    async def ping(self) -> bool | None:
        if self.settings.use_mock_ai:
            return True
        if not self.settings.vertex_ai_project:
            return None
        return True

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        embeddings_model = self.get_embeddings_model()
        return await asyncio.to_thread(embeddings_model.embed_documents, texts)

    async def embed_query(self, text: str) -> list[float]:
        embeddings_model = self.get_embeddings_model()
        return await asyncio.to_thread(embeddings_model.embed_query, text)

    async def generate_answer(self, prompt: str) -> str:
        chat_model = self.get_chat_model()
        response = await asyncio.to_thread(chat_model.invoke, prompt)
        content = getattr(response, "content", response)
        return str(content).strip()

    def get_chat_model(self) -> Any:
        if self.settings.use_mock_ai:
            if self._chat_model is None:
                self._chat_model = MockLLMProvider()
            return self._chat_model

        from langchain_google_vertexai import ChatVertexAI

        if not self.settings.vertex_ai_project:
            raise RuntimeError("VERTEX_AI_PROJECT is required to create a Vertex AI chat model.")

        if self._chat_model is None:
            self._chat_model = ChatVertexAI(
                project=self.settings.vertex_ai_project,
                location=self.settings.vertex_ai_location,
                model_name=self.settings.vertex_ai_chat_model,
            )
        return self._chat_model

    def get_embeddings_model(self) -> Any:
        if self.settings.use_mock_ai:
            if self._embeddings_model is None:
                self._embeddings_model = MockEmbeddingProvider()
            return self._embeddings_model

        from langchain_google_vertexai import VertexAIEmbeddings

        if not self.settings.vertex_ai_project:
            raise RuntimeError(
                "VERTEX_AI_PROJECT is required to create a Vertex AI embeddings model."
            )

        if self._embeddings_model is None:
            self._embeddings_model = VertexAIEmbeddings(
                project=self.settings.vertex_ai_project,
                location=self.settings.vertex_ai_location,
                model_name=self.settings.vertex_ai_embedding_model,
            )
        return self._embeddings_model


@dataclass(frozen=True, slots=True)
class MockLLMResponse:
    content: str


class MockEmbeddingProvider:
    dimensions = 768

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = self._tokens(text)
        if not tokens:
            vector[0] = 1.0
            return vector

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign

        magnitude = math.sqrt(sum(value * value for value in vector))
        if magnitude == 0:
            vector[0] = 1.0
            return vector

        return [round(value / magnitude, 6) for value in vector]

    def _tokens(self, text: str) -> list[str]:
        return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower())


class MockLLMProvider:
    _stopwords = {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "do",
        "does",
        "for",
        "from",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "should",
        "the",
        "to",
        "what",
        "when",
        "why",
        "with",
    }

    def invoke(self, prompt: str) -> MockLLMResponse:
        question = self._extract_question(prompt)
        chunks = self._extract_chunks(prompt)
        answer = self._answer_from_context(question=question, chunks=chunks)
        return MockLLMResponse(content=answer)

    def _extract_question(self, prompt: str) -> str:
        match = re.search(
            r"Question:\s*(.*?)\n\s*(?:Untrusted context|Context):",
            prompt,
            flags=re.S,
        )
        return match.group(1).strip() if match else ""

    def _extract_chunks(self, prompt: str) -> list[dict[str, str]]:
        chunks: list[dict[str, str]] = []
        blocks = re.split(r"\n---\n", prompt)
        for block in blocks:
            if "content:" not in block:
                continue

            document = self._extract_field(block, "document")
            section = self._extract_field(block, "section")
            chunk_id = self._extract_field(block, "chunk_id")
            content = block.split("content:", maxsplit=1)[1].strip()
            chunks.append(
                {
                    "document": document,
                    "section": section,
                    "chunk_id": chunk_id,
                    "content": content,
                }
            )
        return chunks

    def _extract_field(self, block: str, field: str) -> str:
        match = re.search(rf"^{field}:\s*(.*)$", block, flags=re.M)
        return match.group(1).strip() if match else ""

    def _answer_from_context(self, question: str, chunks: list[dict[str, str]]) -> str:
        if not chunks:
            return "I do not know based on the provided context."

        selected_chunk = self._best_chunk(question=question, chunks=chunks)
        sentences = self._ranked_sentences(question=question, content=selected_chunk["content"])
        selected_sentences = sentences[:2] if len(sentences) >= 2 else sentences
        if not selected_sentences:
            selected_sentences = [selected_chunk["content"].splitlines()[0].strip()]

        return " ".join(sentence.strip() for sentence in selected_sentences if sentence.strip())

    def _best_chunk(self, question: str, chunks: list[dict[str, str]]) -> dict[str, str]:
        query_tokens = set(self._content_tokens(question))
        if not query_tokens:
            return chunks[0]

        return max(
            chunks,
            key=lambda chunk: len(
                query_tokens.intersection(self._content_tokens(chunk["content"]))
            ),
        )

    def _ranked_sentences(self, question: str, content: str) -> list[str]:
        query_tokens = set(self._content_tokens(question))
        sentences = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", content)
            if sentence.strip()
        ]
        scored = sorted(
            sentences,
            key=lambda sentence: len(query_tokens.intersection(self._content_tokens(sentence))),
            reverse=True,
        )
        return scored

    def _content_tokens(self, text: str) -> list[str]:
        tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower())
        return [
            token
            for token in tokens
            if len(token) >= 3 and token not in self._stopwords
        ]
