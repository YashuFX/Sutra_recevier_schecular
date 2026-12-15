"""Redis readiness check: the server answers PING within the deadline (`/health/ready`)."""

from __future__ import annotations

import asyncio

from redis.asyncio import Redis
from redis.exceptions import RedisError

from srs_contracts.health import CheckReport

_EXPECTED_FAILURES = (RedisError, OSError)


class RedisCheck:
    """Redis answers PING; the client is created per check so a dead server is never pooled."""

    name = "redis"

    def __init__(self, url: str, *, timeout_s: int) -> None:
        self._url = url
        self._timeout_s = timeout_s

    async def check(self) -> CheckReport:
        client: Redis = Redis.from_url(
            self._url, socket_connect_timeout=self._timeout_s, socket_timeout=self._timeout_s
        )
        try:
            async with asyncio.timeout(self._timeout_s):
                await client.ping()  # type: ignore[misc]  # redis-py types ping() as a union
        except _EXPECTED_FAILURES as error:
            return CheckReport(ok=False, detail={"error": type(error).__name__})
        finally:
            await client.aclose()
        return CheckReport(ok=True, detail={})
