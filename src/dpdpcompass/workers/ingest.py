"""One job = one document, from download through persistence."""

import asyncio
import hashlib
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from sqlalchemy import select

from dpdpcompass.config import Settings
from dpdpcompass.db.models import Document
from dpdpcompass.ingest.fetch import (
    HostGate,
    Robots,
    Source,
    fetch_one,
    make_client,
)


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
) -> tuple[Path, str, Document | None]:
    """Download one ingestion item and check document idempotency."""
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

    return path, file_sha256, existing
