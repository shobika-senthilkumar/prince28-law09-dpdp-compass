from unittest.mock import patch

from fastapi.testclient import TestClient

from dpdpcompass.api.deps import get_document_repository, get_ingest_repository, require_admin
from dpdpcompass.api.main import app

client = TestClient(app)


async def _async_noop():
    pass


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready():
    with patch("dpdpcompass.api.routes.health.SessionLocal") as mock_session_local:
        mock_session = mock_session_local.return_value.__enter__.return_value
        mock_session.scalar.return_value = 20

        response = client.get("/ready")

        assert response.status_code == 200
        assert response.json() == {
            "status": "ready",
            "checks": {"database": True},
            "records_count": 20,
        }
        mock_session.execute.assert_called_once()


def test_ready_not_enough_records():
    with patch("dpdpcompass.api.routes.health.SessionLocal") as mock_session_local:
        mock_session = mock_session_local.return_value.__enter__.return_value
        mock_session.scalar.return_value = 19

        response = client.get("/ready")

        assert response.status_code == 503
        assert response.json() == {
            "status": "not_ready",
            "checks": {"database": True},
            "records_count": 19,
        }


def test_ready_database_failure():
    from sqlalchemy.exc import SQLAlchemyError

    with patch("dpdpcompass.api.routes.health.SessionLocal") as mock_session_local:
        mock_session = mock_session_local.return_value.__enter__.return_value
        mock_session.execute.side_effect = SQLAlchemyError("database unavailable")

        response = client.get("/ready")

        assert response.status_code == 503
        assert response.json() == {
            "status": "not_ready",
            "checks": {"database": False},
            "records_count": 0,
        }


def test_document_stats():
    response = client.get("/v1/documents/stats")

    assert response.status_code == 200
    assert response.json() == {
        "total": 23,
        "by_source": {
            "Government of India": 1,
            "India Code": 9,
            "MeitY": 3,
            "local": 10,
        },
    }


def test_document_page():
    fake_repo = type(
        "FakeRepo",
        (),
        {
            "get_page": lambda self, external_id, page_no: {
                "id": external_id,
                "page_no": page_no,
                "text": "DPDP Act page text",
                "headings": ["Chapter 1", "Definitions"],
            }
        },
    )()

    app.dependency_overrides[get_document_repository] = lambda: fake_repo
    try:
        response = client.get("/v1/documents/1/pages?page_no=1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "1"
    assert data["page_no"] == 1
    assert data["text"] == "DPDP Act page text"
    assert data["headings"] == ["Chapter 1", "Definitions"]


def test_document_page_not_found():
    fake_repo = type(
        "FakeRepo",
        (),
        {"get_page": lambda self, external_id, page_no: None},
    )()

    app.dependency_overrides[get_document_repository] = lambda: fake_repo
    try:
        response = client.get("/v1/documents/1/pages?page_no=999")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    data = response.json()
    assert data["status"] == 404
    assert "Page '999' for document '1' was not found." in data["detail"]


def test_ingest_requires_admin():
    response = client.post("/v1/ingest", json={"limit": 1})

    assert response.status_code == 401


def test_ingest_validates_limit():
    app.dependency_overrides[require_admin] = lambda: None
    response = client.post(
        "/v1/ingest",
        json={"limit": 0},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 422


def test_ingest_queues_job():
    fake_repo = type(
        "FakeRepo",
        (),
        {
            "known_ids": lambda self: set(),
            "create": lambda self, items: (
                type("Job", (), {"id": 42})(),
                [101, 102],
            ),
        },
    )()

    class FakePool:
        def __init__(self):
            self.enqueued = []

        async def enqueue_job(self, name, item_id):
            self.enqueued.append((name, item_id))

        async def close(self):
            pass

    fake_pool = FakePool()

    with patch("dpdpcompass.api.routes.ingest.get_settings") as mock_settings:
        mock_settings.return_value.data_file = __import__("pathlib").Path("data") / "sources.csv"

        with patch(
            "dpdpcompass.api.routes.ingest.create_queue_pool",
            return_value=fake_pool,
        ):
            app.dependency_overrides[get_ingest_repository] = lambda: fake_repo
            app.dependency_overrides[require_admin] = lambda: None

            try:
                response = client.post(
                    "/v1/ingest",
                    json={"limit": 2},
                    headers={"Authorization": "Bearer test-token"},
                )
            finally:
                app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json() == {
        "job_id": 42,
        "queued": 2,
        "status_url": "/v1/ingest/42",
    }
    assert fake_pool.enqueued == [
        ("ingest_document", 101),
        ("ingest_document", 102),
    ]


def test_ingest_nothing_to_do():
    fake_repo = type(
        "FakeRepo",
        (),
        {
            "known_ids": lambda self: {"https://example.com/doc.pdf"},
        },
    )()

    with patch("dpdpcompass.api.routes.ingest.plan", return_value=[]):
        app.dependency_overrides[get_ingest_repository] = lambda: fake_repo
        app.dependency_overrides[require_admin] = lambda: None

        try:
            response = client.post(
                "/v1/ingest",
                json={"limit": 20},
                headers={"Authorization": "Bearer test-token"},
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json()["job_id"] is None
    assert response.json()["queued"] == 0


def test_ingest_source_filter():
    fake_repo = type(
        "FakeRepo",
        (),
        {
            "known_ids": lambda self: set(),
            "create": lambda self, items: (
                type("Job", (), {"id": 7})(),
                [1],
            ),
        },
    )()

    with (
        patch(
            "dpdpcompass.api.routes.ingest.plan",
            return_value=[
                {
                    "url": "https://example.com/meity.pdf",
                    "source": "meity",
                    "title": "MeitY document",
                }
            ],
        ),
        patch("dpdpcompass.api.routes.ingest.create_queue_pool") as mock_pool,
    ):
        mock_pool.return_value = type(
            "Pool",
            (),
            {
                "enqueue_job": lambda self, name, item_id: _async_noop(),
                "close": lambda self: _async_noop(),
            },
        )()

        app.dependency_overrides[get_ingest_repository] = lambda: fake_repo
        app.dependency_overrides[require_admin] = lambda: None

        try:
            response = client.post(
                "/v1/ingest",
                json={"limit": 1, "source": "meity"},
                headers={"Authorization": "Bearer test-token"},
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 202


def test_ingest_retry_failed():
    fake_repo = type(
        "FakeRepo",
        (),
        {
            "dead_letter": lambda self: [
                {
                    "url": "https://example.com/failed.pdf",
                    "source": "meity",
                    "title": "Failed document",
                    "reason": "download failed",
                }
            ],
            "create": lambda self, items: (
                type("Job", (), {"id": 9})(),
                [55],
            ),
        },
    )()

    fake_pool = type(
        "Pool",
        (),
        {
            "enqueue_job": lambda self, name, item_id: _async_noop(),
            "close": lambda self: _async_noop(),
        },
    )()

    with patch(
        "dpdpcompass.api.routes.ingest.create_queue_pool",
        return_value=fake_pool,
    ):
        app.dependency_overrides[get_ingest_repository] = lambda: fake_repo
        app.dependency_overrides[require_admin] = lambda: None

        try:
            response = client.post(
                "/v1/ingest",
                json={"limit": 1, "retry_failed": True},
                headers={"Authorization": "Bearer test-token"},
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json()["job_id"] == 9


def test_ingest_progress():
    fake_repo = type(
        "FakeRepo",
        (),
        {
            "progress": lambda self, job_id: {
                "job_id": job_id,
                "status": "running",
                "total": 10,
                "queued": 5,
                "running": 1,
                "done": 3,
                "skipped": 1,
                "failed": 0,
            }
        },
    )()

    app.dependency_overrides[get_ingest_repository] = lambda: fake_repo

    try:
        response = client.get("/v1/ingest/42")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["job_id"] == 42
    assert response.json()["done"] == 3
