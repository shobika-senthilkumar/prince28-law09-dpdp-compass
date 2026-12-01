from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dpdpcompass.db.models import IngestItem, IngestJob


def create_ingest_job(
    session: Session,
    items: list[dict[str, str]],
) -> IngestJob:
    """Create an ingestion job and its manifest items."""
    job = IngestJob(total_items=len(items))
    session.add(job)
    session.flush()

    for item in items:
        session.add(
            IngestItem(
                job_id=job.id,
                source_url=item["url"],
                source=item["source"],
                title=item["title"],
            )
        )

    session.commit()
    session.refresh(job)
    return job


def get_ingest_job(session: Session, job_id: int) -> IngestJob | None:
    """Return an ingestion job by ID."""
    return session.scalar(select(IngestJob).where(IngestJob.id == job_id))


def update_ingest_item(
    session: Session,
    item_id: int,
    *,
    status: str,
    attempts: int | None = None,
    error: str | None = None,
) -> IngestItem | None:
    """Update the status and execution details for an ingestion item."""
    item = session.scalar(select(IngestItem).where(IngestItem.id == item_id))

    if item is None:
        return None

    item.status = status

    if attempts is not None:
        item.attempts = attempts

    if error is not None:
        item.error = error

    now = datetime.now(UTC)

    if status == "running":
        item.started_at = now
    elif status in {"done", "skipped", "failed"}:
        item.finished_at = now

    session.commit()
    session.refresh(item)
    return item


def refresh_ingest_job_status(
    session: Session,
    job_id: int,
) -> IngestJob | None:
    """Recalculate job counters from its ingestion items."""
    job = session.scalar(select(IngestJob).where(IngestJob.id == job_id))

    if job is None:
        return None

    counts = session.execute(
        select(
            IngestItem.status,
            func.count(IngestItem.id),
        )
        .where(IngestItem.job_id == job_id)
        .group_by(IngestItem.status)
    ).all()

    status_counts = dict(counts)

    job.total_items = sum(status_counts.values())
    job.done_items = status_counts.get("done", 0)
    job.skipped_items = status_counts.get("skipped", 0)
    job.failed_items = status_counts.get("failed", 0)

    session.commit()
    session.refresh(job)
    return job
