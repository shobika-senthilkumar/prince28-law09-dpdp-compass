from arq import create_pool
from arq.connections import RedisSettings

from dpdpcompass.config import Settings


def get_redis_settings(settings: Settings) -> RedisSettings:
    """Build ARQ Redis settings from application configuration."""
    return RedisSettings.from_dsn(settings.redis_url)


async def create_queue_pool(settings: Settings | None = None):
    """Create an ARQ Redis connection pool."""
    settings = settings or Settings()
    return await create_pool(get_redis_settings(settings))
