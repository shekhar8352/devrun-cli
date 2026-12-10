import asyncio
import time

import asyncpg
import pytest
import redis.asyncio as aioredis

pytestmark = pytest.mark.acc


def test_postgres_reachable(pg_dsn):
    async def go():
        conn = await asyncpg.connect(pg_dsn, timeout=5)
        try:
            return await conn.fetchval("SELECT 1")
        finally:
            await conn.close()

    assert asyncio.run(go()) == 1


def test_redis_reachable(redis_url):
    async def go():
        r = aioredis.from_url(redis_url, socket_connect_timeout=5)
        try:
            return await r.ping()
        finally:
            await r.aclose()

    assert asyncio.run(go()) is True


def test_postgres_unreachable_fails_fast():
    t0 = time.monotonic()
    with pytest.raises((OSError, asyncio.TimeoutError)):
        asyncio.run(asyncpg.connect("postgresql://x:x@127.0.0.1:1/x", timeout=5))
    assert time.monotonic() - t0 < 6
