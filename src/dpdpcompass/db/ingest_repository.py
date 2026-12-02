from sqlalchemy import select
from sqlalchemy.orm import Session

from dpdpcompass.db.models import Document, IngestItem, IngestJob


class IngestRepository:
    """Database operations for ingestion jobs."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def known_ids(self) -> set[str]:
        """Return source URLs already represented by documents."""
        rows = self.session.scalars(
            select(Document.source_url).where(Document.source_url.is_not(None))
        ).all()
        return set(rows)

    def create(self, items: list[dict[str, str]]) -> tuple[IngestJob, list[int]]:
        """Create an ingestion job and return its item IDs."""
        job = IngestJob(total_items=len(items))
        self.session.add(job)
        self.session.flush()

        item_ids: list[int] = []

        for item in items:
            ingest_item = IngestItem(
                job_id=job.id,
                source_url=item["url"],
                source=item["source"],
                title=item["title"],
            )
            self.session.add(ingest_item)
            self.session.flush()
            item_ids.append(ingest_item.id)

        self.session.commit()
        self.session.refresh(job)

        return job, item_ids

    def progress(self, job_id: int) -> dict | None:
        """Return current progress for an ingestion job."""
        job = self.session.get(IngestJob, job_id)

        if job is None:
            return None

        counts = {
            "queued": 0,
            "running": 0,
            "done": 0,
            "skipped": 0,
            "failed": 0,
        }

        for item in job.items:
            if item.status in counts:
                counts[item.status] += 1

        return {
            "job_id": job.id,
            "status": job.status,
            "total": job.total_items,
            "queued": counts["queued"],
            "running": counts["running"],
            "done": counts["done"],
            "skipped": counts["skipped"],
            "failed": counts["failed"],
        }

    def dead_letter(self) -> list[dict]:
        """Return permanently failed ingestion items."""
        items = self.session.scalars(
            select(IngestItem).where(IngestItem.status == "failed").order_by(IngestItem.id)
        ).all()

        return [
            {
                "id": item.id,
                "job_id": item.job_id,
                "url": item.source_url,
                "source": item.source,
                "title": item.title,
                "attempts": item.attempts,
                "reason": item.error or "",
            }
            for item in items
        ]
