from functools import lru_cache

from redis import ConnectionPool, Redis

from app.core.config import settings


@lru_cache
def _pool(url: str) -> ConnectionPool:
    return ConnectionPool.from_url(
        url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def create_redis_client() -> Redis:
    """Cliente leve sobre um pool compartilhado: fechar o cliente não fecha o pool."""
    return Redis(connection_pool=_pool(settings.REDIS_URL))
