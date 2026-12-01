from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from dpdpcompass.api.deps import get_ingest_repository, require_admin
from dpdpcompass.config import get_settings
from dpdpcompass.db.ingest_repository import IngestRepository
from dpdpcompass.workers.ingest import plan
from dpdpcompass.workers.queue import create_queue_pool

router = APIRouter(prefix="/v1/ingest", tags=["ingest"])


class IngestRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=2000)
    source: str = Field(default="", max_length=100)
    retry_failed: bool = False


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def start_ingestion(
    body: IngestRequest,
    _: Annotated[None, Depends(require_admin)],
    repo: Annotated[IngestRepository, Depends(get_ingest_repository)],
):
    """Queue a new ingestion job."""
    if body.retry_failed:
        items = repo.dead_letter()[: body.limit]
    else:
        known = repo.known_ids()

        items = plan(
            get_settings().data_file,
            known,
            source=body.source,
            limit=body.limit,
        )

    if not items:
        return {
            "job_id": None,
            "queued": 0,
            "detail": "Nothing to do: all matching sources are already ingested.",
        }

    job, item_ids = repo.create(items)

    pool = await create_queue_pool()
    try:
        for item_id in item_ids:
            await pool.enqueue_job("ingest_document", item_id)
    finally:
        await pool.close()

    return {
        "job_id": job.id,
        "queued": len(item_ids),
        "status_url": f"/v1/ingest/{job.id}",
    }


@router.get("/dead-letter")
def get_dead_letter(
    repo: Annotated[IngestRepository, Depends(get_ingest_repository)],
):
    """Return permanently failed ingestion items."""
    items = repo.dead_letter()
    return {"count": len(items), "items": items}


@router.get("/{job_id}")
def get_ingestion_progress(
    job_id: int,
    repo: Annotated[IngestRepository, Depends(get_ingest_repository)],
):
    """Return ingestion job progress."""
    progress = repo.progress(job_id)

    if progress is None:
        raise HTTPException(status_code=404, detail="Ingestion job not found")

    return progress
