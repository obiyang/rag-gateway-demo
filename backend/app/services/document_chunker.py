from __future__ import annotations

from dataclasses import dataclass, field

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass(frozen=True, slots=True)
class SourceSection:
    title: str
    text: str
    metadata: dict[str, str | int | float | bool] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DocumentChunk:
    index: int
    text: str
    section_title: str
    section_index: int
    metadata: dict[str, str | int | float | bool] = field(default_factory=dict)


class DocumentChunker:
    def __init__(self, chunk_size: int, chunk_overlap: int) -> None:
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def chunk(self, sections: list[SourceSection]) -> list[DocumentChunk]:
        chunks: list[DocumentChunk] = []

        for section_index, section in enumerate(sections):
            text = section.text.strip()
            if not text:
                continue

            split_texts = self._splitter.split_text(text)
            for split_text in split_texts:
                cleaned = split_text.strip()
                if not cleaned:
                    continue
                chunks.append(
                    DocumentChunk(
                        index=len(chunks),
                        text=cleaned,
                        section_title=section.title,
                        section_index=section_index,
                        metadata=section.metadata,
                    )
                )

        return chunks
