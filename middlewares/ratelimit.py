import time
from collections import defaultdict, deque
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery


class RateLimitMiddleware(BaseMiddleware):
    """Per-user sliding-window limit and optional user allowlist."""

    def __init__(self, limit: int = 6, window_seconds: int = 60, allowed_users=()):
        self.limit = limit
        self.window_seconds = window_seconds
        self.allowed_users = set(allowed_users)
        self.events: dict[int, deque[float]] = defaultdict(deque)

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject, data: dict[str, Any]) -> Any:
        actor = getattr(event, "from_user", None)
        if actor is None:
            return await handler(event, data)
        if self.allowed_users and actor.id not in self.allowed_users:
            if isinstance(event, Message):
                await event.answer("⛔ Доступ к боту ограничен.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Доступ ограничен.", show_alert=True)
            return None
        now = time.monotonic()
        bucket = self.events[actor.id]
        while bucket and now - bucket[0] >= self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.limit:
            if isinstance(event, Message):
                await event.answer("⏳ Слишком много запросов. Подождите минуту и попробуйте снова.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Слишком много запросов. Подождите минуту.", show_alert=True)
            return None
        bucket.append(now)
        return await handler(event, data)
