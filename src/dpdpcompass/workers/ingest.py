"""One job = one document, from download through persistence."""

import asyncio
import hashlib
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from sqlalchemy import select

from dpdpcompass.config import Settings
from dpdpcompass.db.chunks import ChunkRepository
from dpdpcompass.db.models import Document, IngestItem
from dpdpcompass.db.session import SessionLocal
from dpdpcompass.ingest.chunk import chunk_pages
from dpdpcompass.ingest.fetch import (
    HostGate,
    Robots,
    Source,
    fetch_one,
    make_client,
    read_sources,
)
from dpdpcompass.ingest.parse import ParsedDoc, ParseError, parse_file
from dpdpcompass.ingest.store import store_parsed_document


class Pace:
    """Allow at most `per_minute` passes per minute."""

    def __init__(
        self,
        per_minute: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if per_minute <= 0:
            raise ValueError("per_minute must be greater than zero")

        self._gap = 60.0 / per_minute
        self._clock = clock
        self._sleep = sleep
        self._next = 0.0

    async def wait(self) -> None:
        """Wait until the next request is allowed."""
        now = self._clock()
        delay = max(0.0, self._next - now)
        self._next = max(now, self._next) + self._gap

        if delay:
            await self._sleep(delay)


def sha256_of(path: Path) -> str:
    """Return the SHA-256 digest of a file."""
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


async def get_file(
    record: dict[str, str],
    folder: Path,
    settings: Settings,
) -> Path:
    """Return a local file for one ingestion record."""
    raw_dir = folder / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    source = Source(
        url=record["url"],
        source=record["source"],
        licence=record.get("licence", ""),
        title=record.get("title", ""),
    )

    client = make_client(max_concurrency=1)
    robots = Robots(client)
    gate = HostGate(0.5, asyncio.sleep)
    slots = asyncio.Semaphore(1)

    try:
        result = await fetch_one(
            client,
            source,
            root=folder,
            raw_dir=raw_dir,
            robots=robots,
            gate=gate,
            slots=slots,
            max_attempts=2,
            sleep=asyncio.sleep,
        )
    finally:
        await client.aclose()

    if result["status"] != "downloaded":
        raise RuntimeError(
            f"download failed for {source.url}: {result.get('error', result['status'])}"
        )

    path = folder / result["path"]

    if not path.is_file():
        raise FileNotFoundError(f"downloaded file not found: {path}")

    return path


async def process(
    ctx: dict,
    session,
    item,
) -> tuple[Path, str, Document | None, ParsedDoc | None]:
    """Download, hash, check idempotency, and parse a new document."""
    record = {
        "url": item.source_url,
        "source": item.source,
        "title": item.title,
    }

    folder = Path(ctx["settings"].data_dir)

    path = await get_file(
        record,
        folder,
        ctx["settings"],
    )

    file_sha256 = await asyncio.to_thread(sha256_of, path)

    existing = session.scalar(
        select(Document).where(
            Document.sha256 == file_sha256,
        )
    )

    if existing is not None:
        return path, file_sha256, existing, None

    try:
        parsed = await asyncio.to_thread(parse_file, path)
    except ParseError as error:
        raise RuntimeError(f"parse failed: {error}") from error

    document = Document(
        external_id=file_sha256,
        title=item.title,
        source=item.source,
        source_url=item.source_url,
        document_type=parsed.doc_type,
        year=parsed.metadata.get("year", 0),
        description=parsed.metadata.get("description", ""),
        sha256=file_sha256,
        document_metadata={
            "source": item.source,
            "parser": parsed.metadata.get("parser"),
            "pages": parsed.metadata.get("pages", len(parsed.pages)),
        },
        metadata_source=item.source,
    )

    session.add(document)
    session.flush()

    await asyncio.to_thread(
        store_parsed_document,
        session,
        parsed,
        document.id,
    )

    settings = ctx["settings"]
    chunks = ChunkRepository(session)

    if not chunks.exists(document.id, settings.chunk_strategy):
        pieces = chunk_pages(
            chunks.pages(document.id),
            strategy=settings.chunk_strategy,
            max_tokens=settings.chunk_tokens,
            overlap=settings.chunk_overlap,
        )
        chunks.replace(document, settings.chunk_strategy, pieces)

    return path, file_sha256, document, parsed


class Permanent(Exception):
    """Raised when an ingestion item cannot succeed by retrying."""


async def ingest_document(ctx: dict, item_id: int) -> str:
    """Process one queued ingestion item."""
    from arq import Retry

    max_tries = ctx["settings"].ingest_max_tries

    with SessionLocal() as session:
        item = session.get(IngestItem, item_id)

        if item is None or item.status not in {"queued", "running"}:
            return "ignored"

        if item.attempts >= max_tries:
            item.status = "failed"
            item.error = (f"gave up: started {item.attempts} times and never finished")[:500]
            session.commit()
            return "failed"

        item.status = "running"
        item.attempts += 1
        attempt = item.attempts
        session.commit()

        try:
            path, _sha256, existing, parsed = await process(
                ctx,
                session,
                item,
            )

            if existing is not None and parsed is None:
                item.status = "skipped"
                item.pages = 0
            else:
                item.status = "done"
                item.pages = len(parsed.pages) if parsed is not None else 0

            item.error = ""
            session.commit()

            return item.status

        except Permanent as error:
            session.rollback()
            item.status = "failed"
            item.error = str(error)[:500]
            session.commit()
            return "failed"

        except Exception as error:
            session.rollback()

            reason = f"{type(error).__name__}: {error}"[:500]

            if attempt >= max_tries:
                item.status = "failed"
                item.error = f"gave up after {attempt} tries: {reason}"
                session.commit()
                return "failed"

            item.status = "queued"
            item.error = f"try {attempt} failed: {reason}"
            session.commit()

            raise Retry(defer=attempt * 30) from error


def plan(
    sources_file: Path,
    known: set[str],
    *,
    source: str = "",
    limit: int = 20,
) -> list[dict[str, str]]:
    """Plan source records that are not already known."""
    sources = read_sources(sources_file)

    planned = [
        {
            "url": item.url,
            "source": item.source,
            "title": item.title,
        }
        for item in sources
        if item.url not in known and (not source or item.source == source)
    ]

    return planned[:limit]
