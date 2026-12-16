import asyncio

import pytest

from middlewares.album import MediaGroupMiddleware


@pytest.mark.asyncio
async def test_album_is_sorted_and_passed_to_handler():
    middleware = MediaGroupMiddleware(latency=0)
    events = [
        type("Msg", (), {"media_group_id": "g", "message_id": n})()
        for n in (3, 1, 2)
    ]
    result = {}

    async def handler(event, data):
        result["ids"] = [msg.message_id for msg in data["album"]]
        return "done"

    returns = await asyncio.gather(*(middleware(handler, event, {}) for event in events))
    assert "done" in returns
    assert result["ids"] == [1, 2, 3]
    assert "g" not in middleware.album_data


@pytest.mark.asyncio
async def test_album_data_is_cleared_when_handler_raises():
    middleware = MediaGroupMiddleware(latency=0)
    event = type("Msg", (), {"media_group_id": "g", "message_id": 1})()

    async def handler(_event, _data):
        raise RuntimeError("handler failed")

    with pytest.raises(RuntimeError):
        await middleware(handler, event, {})
    assert middleware.album_data == {}
