import asyncio
from pathlib import Path
from uuid import uuid4

import pymupdf

from dpdpcompass.db.models import Chunk, IngestItem, IngestJob
from dpdpcompass.workers.ingest import process


def test_create_ingest_job(db_session):
    job = IngestJob(total_items=2)
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    assert job.id is not None
    assert job.status == "queued"
    assert job.total_items == 2
    assert job.done_items == 0

    db_session.delete(job)
    db_session.commit()


def test_create_ingest_items_for_job(db_session):
    job = IngestJob(total_items=2)
    db_session.add(job)
    db_session.flush()

    first = IngestItem(
        job_id=job.id,
        source_url=f"https://example.com/{uuid4().hex}/one.pdf",
        source="test",
        title="First document",
    )
    second = IngestItem(
        job_id=job.id,
        source_url=f"https://example.com/{uuid4().hex}/two.pdf",
        source="test",
        title="Second document",
    )

    db_session.add_all([first, second])
    db_session.commit()

    items = db_session.query(IngestItem).filter(IngestItem.job_id == job.id).all()

    assert len(items) == 2
    assert all(item.status == "queued" for item in items)
    assert all(item.attempts == 0 for item in items)

    db_session.delete(job)
    db_session.commit()


def test_ingest_item_status_and_attempts(db_session):
    job = IngestJob(total_items=1)
    db_session.add(job)
    db_session.flush()

    item = IngestItem(
        job_id=job.id,
        source_url=f"https://example.com/{uuid4().hex}/document.pdf",
        source="test",
        title="Status test",
    )
    db_session.add(item)
    db_session.commit()

    item.status = "running"
    item.attempts = 1
    item.error = "temporary failure"
    db_session.commit()
    db_session.refresh(item)

    assert item.status == "running"
    assert item.attempts == 1
    assert item.error == "temporary failure"

    db_session.delete(job)
    db_session.commit()


def test_ingest_item_unique_source_url_per_job(db_session):
    job = IngestJob(total_items=2)
    db_session.add(job)
    db_session.flush()

    source_url = f"https://example.com/{uuid4().hex}/duplicate.pdf"

    first = IngestItem(
        job_id=job.id,
        source_url=source_url,
        source="test",
        title="First",
    )
    second = IngestItem(
        job_id=job.id,
        source_url=source_url,
        source="test",
        title="Duplicate",
    )

    db_session.add(first)
    db_session.commit()

    db_session.add(second)

    try:
        db_session.commit()
    except Exception:
        db_session.rollback()
        duplicate_rejected = True
    else:
        duplicate_rejected = False

    assert duplicate_rejected

    db_session.delete(job)
    db_session.commit()


def test_process_creates_chunks(db_session, tmp_path: Path, monkeypatch) -> None:
    job = IngestJob(total_items=1)
    db_session.add(job)
    db_session.flush()

    item = IngestItem(
        job_id=job.id,
        source_url="https://example.com/chunk-test.pdf",
        source="test",
        title="Chunk Test Document",
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(item)

    pdf_path = tmp_path / "chunk-test.pdf"
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text(
        (72, 72),
        "This is a chunking integration test for DPDP Compass.",
    )
    pdf.save(pdf_path)
    pdf.close()

    async def fake_get_file(*args, **kwargs):
        return pdf_path

    monkeypatch.setattr(
        "dpdpcompass.workers.ingest.get_file",
        fake_get_file,
    )

    settings = type(
        "Settings",
        (),
        {
            "data_dir": tmp_path,
            "chunk_strategy": "structure",
            "chunk_tokens": 400,
            "chunk_overlap": 60,
        },
    )()

    ctx = {"settings": settings}

    _, _, document, parsed = asyncio.run(process(ctx, db_session, item))

    assert document is not None
    assert parsed is not None

    chunks = db_session.query(Chunk).filter(Chunk.document_id == document.id).all()

    assert len(chunks) > 0
    assert all(chunk.strategy == "structure" for chunk in chunks)
    assert all(chunk.page_no is not None for chunk in chunks)
    assert any("chunking integration test" in chunk.text for chunk in chunks)

    db_session.delete(document)
    db_session.delete(job)
    db_session.commit()
