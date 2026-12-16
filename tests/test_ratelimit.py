from types import SimpleNamespace

import pytest

from middlewares.ratelimit import RateLimitMiddleware


@pytest.mark.asyncio
async def test_rate_limit_blocks_after_configured_count():
    middleware = RateLimitMiddleware(limit=1, window_seconds=60)
    event = SimpleNamespace(from_user=SimpleNamespace(id=7))
    calls = []

    async def handler(_event, _data):
        calls.append(True)
        return "ok"

    assert await middleware(handler, event, {}) == "ok"
    assert await middleware(handler, event, {}) is None
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_allowlist_blocks_unknown_users():
    middleware = RateLimitMiddleware(allowed_users={5})
    event = SimpleNamespace(from_user=SimpleNamespace(id=7))

    async def handler(_event, _data):
        return "ran"

    assert await middleware(handler, event, {}) is None
