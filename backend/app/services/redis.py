from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis


class RedisService:
    def __init__(self, url: str) -> None:
        self.client: Redis = Redis.from_url(
            url,
            encoding="utf-8",
            decode_responses=True,
        )

    async def ping(self) -> bool:
        return bool(await self.client.ping())

    async def get_json(self, key: str) -> dict[str, Any] | list[Any] | None:
        value = await self.client.get(key)
        if value is None:
            return None
        return json.loads(value)

    async def set_json(
        self,
        key: str,
        value: dict[str, Any] | list[Any],
        ttl_seconds: int,
    ) -> None:
        await self.client.set(key, json.dumps(value), ex=ttl_seconds)

    async def close(self) -> None:
        await self.client.aclose()
