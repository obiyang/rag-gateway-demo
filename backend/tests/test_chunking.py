from app.services.document_chunker import DocumentChunker, SourceSection


def test_document_chunker_preserves_section_metadata_and_order() -> None:
    chunker = DocumentChunker(chunk_size=80, chunk_overlap=10)
    sections = [
        SourceSection(
            title="Authentication",
            text=(
                "Clients must send a bearer token in the Authorization header. "
                "Tokens expire after sixty minutes and should be refreshed early."
            ),
            metadata={"page": 1},
        ),
        SourceSection(
            title="Rollback",
            text="Rollback by routing traffic back to the previous healthy environment.",
            metadata={"page": 2},
        ),
    ]

    chunks = chunker.chunk(sections)

    assert chunks
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    assert chunks[0].section_title == "Authentication"
    assert chunks[0].section_index == 0
    assert chunks[0].metadata == {"page": 1}
    assert chunks[-1].section_title == "Rollback"
    assert chunks[-1].section_index == 1


def test_document_chunker_skips_empty_sections() -> None:
    chunker = DocumentChunker(chunk_size=80, chunk_overlap=10)

    chunks = chunker.chunk(
        [
            SourceSection(title="Empty", text="   "),
            SourceSection(title="Useful", text="Redis query cache TTL defaults to 300 seconds."),
        ]
    )

    assert len(chunks) == 1
    assert chunks[0].section_title == "Useful"

