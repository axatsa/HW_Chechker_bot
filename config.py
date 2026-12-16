import os
from dataclasses import dataclass
from typing import List, Optional

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    gemini_tokens: List[str]
    db_path: str = "data/bot.db"
    cooldown_seconds: float = 60.0
    album_latency: float = 0.5
    admin_ids: Optional[List[int]] = None
    allowed_users: Optional[List[int]] = None
    rate_limit: int = 6
    pdf_max_bytes: int = 10 * 1024 * 1024
    pdf_max_pages: int = 20


def parse_gemini_tokens(raw_tokens: str) -> List[str]:
    return [token.strip() for token in raw_tokens.split(",") if token.strip()]


def load_settings(env_file: str | None = None) -> Settings:
    if env_file:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    raw_tokens = os.getenv("GEMINI_TOKENS") or os.getenv("GEMINI_TOKEN") or ""
    gemini_tokens = parse_gemini_tokens(raw_tokens)

    if not bot_token or not gemini_tokens:
        raise ValueError("BOT_TOKEN or GEMINI_TOKENS is missing in .env file.")

    db_path = os.getenv("DB_PATH", "data/bot.db").strip() or "data/bot.db"
    cooldown_seconds = float(os.getenv("GEMINI_COOLDOWN_SECONDS", "60.0"))
    album_latency = float(os.getenv("ALBUM_LATENCY", "0.5"))
    rate_limit = int(os.getenv("RATE_LIMIT_PER_MINUTE", "6"))
    pdf_max_bytes = int(os.getenv("PDF_MAX_BYTES", str(10 * 1024 * 1024)))
    pdf_max_pages = int(os.getenv("PDF_MAX_PAGES", "20"))
    if cooldown_seconds <= 0 or album_latency < 0:
        raise ValueError("GEMINI_COOLDOWN_SECONDS must be positive and ALBUM_LATENCY cannot be negative.")
    if rate_limit < 1 or pdf_max_bytes < 1 or pdf_max_pages < 1:
        raise ValueError("Rate and PDF limits must be positive integers.")
    admin_ids = _parse_ids(os.getenv("ADMIN_IDS", ""))
    allowed_users = _parse_ids(os.getenv("ALLOWED_USERS", ""))

    return Settings(
        bot_token=bot_token,
        gemini_tokens=gemini_tokens,
        db_path=db_path,
        cooldown_seconds=cooldown_seconds,
        album_latency=album_latency,
        admin_ids=admin_ids,
        allowed_users=allowed_users,
        rate_limit=rate_limit,
        pdf_max_bytes=pdf_max_bytes,
        pdf_max_pages=pdf_max_pages,
    )


def _parse_ids(raw: str) -> List[int]:
    result = []
    for item in raw.split(","):
        item = item.strip()
        if item:
            try:
                result.append(int(item))
            except ValueError as exc:
                raise ValueError(f"Invalid Telegram numeric ID: {item!r}") from exc
    return result
