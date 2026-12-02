from dpdpcompass.db.chunks import ChunkRepository
from dpdpcompass.db.models import Chunk, Document, Page
from dpdpcompass.ingest.chunk import chunk_pages


def test_chunk_repository_pages(db_session):
    document = Document(
        external_id="chunk-test-pages",
        title="Chunk pages test",
        source="test",
        source_url="https://example.com/pages.pdf",
        document_type="pdf",
        year=2025,
        description="",
        sha256="chunk-test-pages",
        document_metadata={},
        metadata_source="test",
    )
    db_session.add(document)
    db_session.flush()

    db_session.add(
        Page(
            doc_id=document.id,
            page_no=1,
            text="Hello world",
            headings=["Test heading"],
        )
    )
    db_session.commit()

    repository = ChunkRepository(db_session)
    pages = repository.pages(document.id)

    assert pages == [(1, "Hello world", ["Test heading"])]

    db_session.delete(document)
    db_session.commit()


def test_chunk_repository_exists_and_replace(db_session):
    document = Document(
        external_id="chunk-test-replace",
        title="Chunk replace test",
        source="test",
        source_url="https://example.com/replace.pdf",
        document_type="pdf",
        year=2025,
        description="",
        sha256="chunk-test-replace",
        document_metadata={},
        metadata_source="test",
    )
    db_session.add(document)
    db_session.flush()

    db_session.add(
        Page(
            doc_id=document.id,
            page_no=1,
            text="This is enough text to create a meaningful chunk. " * 10,
            headings=["Test heading"],
        )
    )
    db_session.commit()

    repository = ChunkRepository(db_session)
    pieces = chunk_pages(
        repository.pages(document.id),
        strategy="structure",
        max_tokens=400,
        overlap=60,
    )

    count = repository.replace(document, "structure", pieces)

    assert count > 0
    assert repository.exists(document.id, "structure")
    assert not repository.exists(document.id, "fixed")

    stored = (
        db_session.query(Chunk)
        .filter(
            Chunk.document_id == document.id,
            Chunk.strategy == "structure",
        )
        .all()
    )

    assert len(stored) == count

    db_session.delete(document)
    db_session.commit()


def test_chunk_repository_replace_is_idempotent(db_session):
    document = Document(
        external_id="chunk-test-idempotent",
        title="Chunk idempotent test",
        source="test",
        source_url="https://example.com/idempotent.pdf",
        document_type="pdf",
        year=2025,
        description="",
        sha256="chunk-test-idempotent",
        document_metadata={},
        metadata_source="test",
    )
    db_session.add(document)
    db_session.flush()

    db_session.add(
        Page(
            doc_id=document.id,
            page_no=1,
            text="Idempotent chunking test content. " * 10,
            headings=["Test heading"],
        )
    )
    db_session.commit()

    repository = ChunkRepository(db_session)
    pieces = chunk_pages(
        repository.pages(document.id),
        strategy="structure",
        max_tokens=400,
        overlap=60,
    )

    first_count = repository.replace(document, "structure", pieces)
    first_ids = [
        chunk.id
        for chunk in db_session.query(Chunk)
        .filter(
            Chunk.document_id == document.id,
            Chunk.strategy == "structure",
        )
        .all()
    ]

    second_count = repository.replace(document, "structure", pieces)
    second_ids = [
        chunk.id
        for chunk in db_session.query(Chunk)
        .filter(
            Chunk.document_id == document.id,
            Chunk.strategy == "structure",
        )
        .all()
    ]

    assert first_count == second_count
    assert len(second_ids) == second_count
    assert first_ids != second_ids

    db_session.delete(document)
    db_session.commit()


def test_chunk_repository_parent_child_relationship(db_session):
    document = Document(
        external_id="chunk-test-parent",
        title="Chunk parent test",
        source="test",
        source_url="https://example.com/parent.pdf",
        document_type="pdf",
        year=2025,
        description="",
        sha256="chunk-test-parent",
        document_metadata={},
        metadata_source="test",
    )
    db_session.add(document)
    db_session.flush()

    db_session.add(
        Page(
            doc_id=document.id,
            page_no=1,
            text="Parent child relationship test. " * 100,
            headings=["Test heading"],
        )
    )
    db_session.commit()

    repository = ChunkRepository(db_session)
    pieces = chunk_pages(
        repository.pages(document.id),
        strategy="structure",
        max_tokens=400,
        overlap=60,
    )

    parent_pieces = [piece for piece in pieces if piece.kind == "parent"]
    child_pieces = [piece for piece in pieces if piece.parent is not None]

    assert parent_pieces
    assert child_pieces

    repository.replace(document, "structure", pieces)

    stored_children = (
        db_session.query(Chunk)
        .filter(
            Chunk.document_id == document.id,
            Chunk.strategy == "structure",
            Chunk.parent_id.is_not(None),
        )
        .all()
    )

    assert stored_children

    db_session.delete(document)
    db_session.commit()
