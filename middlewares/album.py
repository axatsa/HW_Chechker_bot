import asyncio
from typing import Any, Awaitable, Callable, Dict, List, Union

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject


class MediaGroupMiddleware(BaseMiddleware):
    def __init__(self, latency: Union[int, float] = 0.5):
        self.latency = latency
        self.album_data: dict[str, List[Message]] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any],
    ) -> Any:
        if not event.media_group_id:
            data["album"] = None
            return await handler(event, data)

        group_id = event.media_group_id
        if group_id in self.album_data:
            self.album_data[group_id].append(event)
            return None

        self.album_data[group_id] = [event]
        try:
            await asyncio.sleep(self.latency)
            data["album"] = sorted(self.album_data[group_id], key=lambda msg: msg.message_id)
            return await handler(event, data)
        finally:
            self.album_data.pop(group_id, None)
