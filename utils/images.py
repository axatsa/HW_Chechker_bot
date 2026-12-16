import asyncio
import io
from typing import Optional

from aiogram import Bot
from aiogram.types import Message
from PIL import Image, ImageOps

SUPPORTED_IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}


def prepare_image_sync(file_bytes_io: io.BytesIO) -> Image.Image:
    with Image.open(file_bytes_io) as raw_img:
        img = ImageOps.exif_transpose(raw_img)
        img.thumbnail((1500, 1500), Image.Resampling.LANCZOS)
        if img.mode != "RGB":
            return img.convert("RGB")
        return img.copy()


async def process_photo_message(message: Message, bot: Bot) -> Optional[Image.Image]:
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document and message.document.mime_type in SUPPORTED_IMAGE_MIME_TYPES:
        file_id = message.document.file_id
    else:
        return None

    file_info = await bot.get_file(file_id)
    file_bytes_io = await bot.download_file(file_info.file_path)
    return await asyncio.to_thread(prepare_image_sync, file_bytes_io)
