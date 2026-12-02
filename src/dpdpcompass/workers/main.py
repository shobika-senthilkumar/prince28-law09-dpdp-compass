from arq.connections import RedisSettings

from dpdpcompass.config import Settings
from dpdpcompass.workers.ingest import ingest_document

settings = Settings()


async def startup(ctx: dict) -> None:
    ctx["settings"] = settings


class WorkerSettings:
    functions = [ingest_document]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    on_startup = startup
    max_jobs = settings.ingest_concurrency
    job_timeout = settings.ingest_job_timeout
    max_tries = settings.ingest_max_tries
