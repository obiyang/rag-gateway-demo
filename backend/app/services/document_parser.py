from __future__ import annotations

from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from app.services.document_chunker import SourceSection


class UnsupportedDocumentTypeError(ValueError):
    pass


class DocumentParsingError(ValueError):
    pass


class DocumentParser:
    supported_extensions = {".md", ".markdown", ".txt", ".pdf"}

    def parse(self, filename: str, content: bytes) -> list[SourceSection]:
        extension = Path(filename).suffix.lower()
        if extension not in self.supported_extensions:
            supported = ", ".join(sorted(self.supported_extensions))
            raise UnsupportedDocumentTypeError(
                f"Unsupported document type '{extension or 'unknown'}'. "
                f"Supported types: {supported}."
            )

        if extension in {".md", ".markdown"}:
            sections = self._parse_markdown(content)
        elif extension == ".txt":
            sections = self._parse_text(content)
        else:
            sections = self._parse_pdf(content)

        sections = [section for section in sections if section.text.strip()]
        if not sections:
            raise DocumentParsingError("Document did not contain extractable text.")
        return sections

    def _parse_markdown(self, content: bytes) -> list[SourceSection]:
        text = self._decode_text(content)
        sections: list[SourceSection] = []
        current_title = "Document"
        current_lines: list[str] = []

        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
                if heading:
                    if current_lines:
                        sections.append(
                            SourceSection(
                                title=current_title,
                                text="\n".join(current_lines),
                            )
                        )
                    current_title = heading
                    current_lines = [line]
                    continue
            current_lines.append(line)

        if current_lines:
            sections.append(SourceSection(title=current_title, text="\n".join(current_lines)))

        return sections

    def _parse_text(self, content: bytes) -> list[SourceSection]:
        text = self._decode_text(content)
        blocks = [block.strip() for block in text.split("\n\n") if block.strip()]

        if len(blocks) <= 1:
            return [SourceSection(title="Document", text=text)]

        return [
            SourceSection(title=f"Section {index}", text=block)
            for index, block in enumerate(blocks, start=1)
        ]

    def _parse_pdf(self, content: bytes) -> list[SourceSection]:
        try:
            reader = PdfReader(BytesIO(content))
        except Exception as exc:
            raise DocumentParsingError(f"Could not read PDF: {exc}") from exc

        sections: list[SourceSection] = []
        for page_index, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                sections.append(
                    SourceSection(
                        title=f"Page {page_index}",
                        text=page_text,
                        metadata={"page": page_index},
                    )
                )
        return sections

    def _decode_text(self, content: bytes) -> str:
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentParsingError("Text documents must be UTF-8 encoded.") from exc
