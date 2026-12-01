import asyncio

import pytest

from dpdpcompass.workers.ingest import Pace, get_file, ingest_document, sha256_of


def test_sha256_of(tmp_path):
    path = tmp_path / "sample.txt"
    path.write_bytes(b"hello")

    assert len(sha256_of(path)) == 64


def test_pace_rejects_non_positive_rate():
    with pytest.raises(ValueError, match="greater than zero"):
        Pace(0)


def test_pace_waits_between_requests():
    now = 0.0
    sleeps = []

    def clock():
        return now

    async def sleep(delay):
        sleeps.append(delay)

    pace = Pace(60, clock=clock, sleep=sleep)

    asyncio.run(pace.wait())
    asyncio.run(pace.wait())

    assert sleeps == [1.0]


def test_get_file_returns_downloaded_file(tmp_path, monkeypatch):
    downloaded = tmp_path / "raw" / "document.pdf"
    downloaded.parent.mkdir(parents=True)
    downloaded.write_bytes(b"pdf")

    class FakeClient:
        async def aclose(self):
            pass

    async def fake_fetch_one(*args, **kwargs):
        return {
            "status": "downloaded",
            "path": "raw/document.pdf",
        }

    monkeypatch.setattr(
        "dpdpcompass.workers.ingest.make_client",
        lambda max_concurrency: FakeClient(),
    )
    monkeypatch.setattr(
        "dpdpcompass.workers.ingest.fetch_one",
        fake_fetch_one,
    )

    settings = type("Settings", (), {"data_dir": tmp_path})()

    result = asyncio.run(
        get_file(
            {
                "url": "https://example.com/document.pdf",
                "source": "Example",
                "title": "Example document",
            },
            tmp_path,
            settings,
        )
    )

    assert result == downloaded


def test_ingest_document_ignores_missing_item(monkeypatch):
    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, model, item_id):
            return None

    monkeypatch.setattr(
        "dpdpcompass.workers.ingest.SessionLocal",
        lambda: FakeSession(),
    )

    ctx = {
        "settings": type(
            "Settings",
            (),
            {"ingest_max_tries": 3},
        )()
    }

    assert asyncio.run(ingest_document(ctx, 999)) == "ignored"
