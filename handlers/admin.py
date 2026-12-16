from datetime import datetime, timedelta, timezone
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router()


@router.message(Command("stats"))
async def stats(message: Message, db, settings):
    if not message.from_user or message.from_user.id not in (settings.admin_ids or []):
        return
    day = await db.get_stats((datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"))
    week = await db.get_stats((datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"))
    await message.answer(
        f"24 часа: запросов {day['requests']}, успешных {day['successes']}, пользователей {day['active_users']}\n"
        f"7 дней: запросов {week['requests']}, успешных {week['successes']}, пользователей {week['active_users']}\n"
        f"Всего пользователей: {day['total_users']}"
    )


@router.message(Command("tokens"))
async def token_status(message: Message, settings, gemini):
    if not message.from_user or message.from_user.id not in (settings.admin_ids or []):
        return
    lines = []
    now = gemini.clock()
    for idx, _client in enumerate(gemini.clients, 1):
        waits = [until - now for (token_idx, _model), until in gemini.cooldowns.items() if token_idx == idx - 1 and until > now]
        status = gemini.token_status[idx - 1]
        lines.append(f"Ключ {idx}: {status}" + (f"; cooldown {round(max(waits))}с" if waits else ""))
    lines.append(f"Моделей обнаружено: {len(gemini.vision_models)} vision, {len(gemini.text_models)} text")
    await message.answer("\n".join(lines))
