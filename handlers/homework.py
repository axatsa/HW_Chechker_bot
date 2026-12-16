import asyncio
import io
import json
import logging
import time
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, Message
from google.genai import types as genai_types
from pypdf import PdfReader

from handlers.common import UserStates, result_kb, retry_kb
from prompts.math import SYSTEM_PROMPT_MATH, SYSTEM_PROMPT_MATH_CHECK, SYSTEM_PROMPT_MATH_STRUCTURED, MATH_RESPONSE_SCHEMA
from prompts.english import (
    SYSTEM_PROMPT_ENGLISH_GENERAL, SYSTEM_PROMPT_IELTS, SYSTEM_PROMPT_IELTS_TASK1,
    SYSTEM_PROMPT_IELTS_TASK2, SYSTEM_PROMPT_IELTS_SPEAKING, SYSTEM_PROMPT_ENGLISH_TESTS,
)
from services.gemini import ERROR_MESSAGES, classify_genai_error
from services.plotter import render_plot
from utils.html_format import format_safe_html, chunk_html_text
from utils.images import SUPPORTED_IMAGE_MIME_TYPES, process_photo_message

router = Router()
MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 20
MAX_AUDIO_BYTES = 20 * 1024 * 1024
PROMPTS = {
    "math": SYSTEM_PROMPT_MATH,
    "math_check": SYSTEM_PROMPT_MATH_CHECK,
    "general": SYSTEM_PROMPT_ENGLISH_GENERAL,
    "ielts": SYSTEM_PROMPT_IELTS,
    "ielts_task1": SYSTEM_PROMPT_IELTS_TASK1,
    "ielts_task2": SYSTEM_PROMPT_IELTS_TASK2,
    "ielts_speaking": SYSTEM_PROMPT_IELTS_SPEAKING,
    "tests": SYSTEM_PROMPT_ENGLISH_TESTS,
}
LAST_FAILED: dict[int, dict[str, Any]] = {}


async def _keep_typing(bot: Bot, chat_id: int):
    try:
        while True:
            await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
            await asyncio.sleep(4)
    except asyncio.CancelledError:
        return


async def _download_document(message: Message, bot: Bot) -> bytes:
    file = await bot.get_file(message.document.file_id)
    data = await bot.download_file(file.file_path)
    return data.getvalue() if hasattr(data, "getvalue") else data.read()


def _pdf_to_text(data: bytes, max_pages: int) -> str:
    reader = PdfReader(io.BytesIO(data), strict=False)
    if len(reader.pages) > max_pages:
        raise ValueError(f"В PDF {len(reader.pages)} страниц; лимит — {max_pages}.")
    pages = []
    for i, page in enumerate(reader.pages, 1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(f"[Страница {i}]\n{text}")
    if not pages:
        raise ValueError("В PDF не найден текст. Для сканированного файла отправьте страницы как фото.")
    return "\n\n".join(pages)[:50000]


async def _collect_contents(messages: list[Message], bot: Bot, settings) -> tuple[list[Any], bool, str]:
    contents: list[Any] = []
    question_fragments = []
    has_media = False
    for message in messages:
        if message.text or message.caption:
            text = message.text or message.caption
            contents.append(text)
            question_fragments.append(text)
        if message.voice:
            if message.voice.file_size and message.voice.file_size > MAX_AUDIO_BYTES:
                raise ValueError("Голосовое сообщение больше лимита 20 МБ.")
            file = await bot.get_file(message.voice.file_id)
            payload = await bot.download_file(file.file_path)
            audio = payload.getvalue() if hasattr(payload, "getvalue") else payload.read()
            if len(audio) > MAX_AUDIO_BYTES:
                raise ValueError("Голосовое сообщение больше лимита 20 МБ.")
            contents.append(genai_types.Part.from_bytes(data=audio, mime_type="audio/ogg"))
            question_fragments.append("[голосовое сообщение IELTS Speaking]")
            has_media = True
        if message.document:
            doc = message.document
            if doc.mime_type == "application/pdf" or (doc.file_name or "").lower().endswith(".pdf"):
                if doc.file_size and doc.file_size > min(MAX_PDF_BYTES, settings.pdf_max_bytes):
                    raise ValueError("PDF больше лимита 10 МБ.")
                payload = await _download_document(message, bot)
                if len(payload) > min(MAX_PDF_BYTES, settings.pdf_max_bytes):
                    raise ValueError("PDF больше лимита 10 МБ.")
                extracted = _pdf_to_text(payload, min(MAX_PDF_PAGES, settings.pdf_max_pages))
                contents.append(extracted)
                question_fragments.append(extracted[:8000])
                has_media = True
            elif doc.mime_type not in SUPPORTED_IMAGE_MIME_TYPES:
                raise ValueError("Поддерживаются фото JPEG/PNG/WEBP, PDF и текстовые задания.")
            elif doc.file_size and doc.file_size > MAX_PDF_BYTES:
                raise ValueError("Файл изображения больше лимита 10 МБ.")
        image = await process_photo_message(message, bot)
        if image:
            contents.append(image)
            question_fragments.append("[изображение задания]")
            has_media = True
    return contents, has_media, "\n".join(question_fragments).strip()


async def _reply_chunks(message: Message, text: str, photo: io.BytesIO | None = None):
    chunks = chunk_html_text(format_safe_html(text))
    for index, chunk in enumerate(chunks):
        await message.answer(chunk, parse_mode="HTML", reply_markup=result_kb() if index == len(chunks) - 1 else None)
    if photo:
        photo.seek(0)
        await message.answer_photo(BufferedInputFile(photo.read(), filename="solution-plot.png"), caption="📊 График")


async def _make_response(contents: list[Any], prompt: str, subject: str, mode_type: str, gemini):
    if mode_type == "math":
        text, error, model = await gemini.generate_homework_response(
            contents, SYSTEM_PROMPT_MATH_STRUCTURED, any(not isinstance(item, str) for item in contents),
            response_schema=MATH_RESPONSE_SCHEMA,
        )
        if text:
            try:
                parsed = json.loads(text)
                formatted = (
                    f"📝 <b>Условие:</b>\n{parsed.get('condition','')}\n\n"
                    f"🔄 <b>Решение:</b>\n" + "\n".join(map(str, parsed.get("solution_steps", []))) +
                    f"\n\n✅ <b>Ответ:</b> <b>{parsed.get('answer','')}</b>"
                )
                plot = render_plot(parsed["plot_spec"]) if parsed.get("needs_plot") else None
                return formatted, None, model, plot
            except Exception as exc:
                logging.info("Structured math response unavailable; using plain text: %s", exc)
                return text, None, model, None
        # Schema-constrained generation may have fallen back to plain text.
        fallback, fallback_error, fallback_model = await gemini.generate_homework_response(
            contents, prompt, any(not isinstance(item, str) for item in contents)
        )
        return fallback, fallback_error or error, fallback_model or model, None
    text, error, model = await gemini.generate_homework_response(
        contents, prompt, any(not isinstance(item, str) for item in contents)
    )
    return text, error, model, None


@router.message(UserStates.follow_up, F.text)
async def typed_followup(message: Message, state: FSMContext, db, gemini):
    ctx = await db.get_context(message.from_user.id)
    if not ctx:
        await state.set_state(UserStates.active)
        await message.answer("Не нашёл предыдущую задачу. Отправьте задание заново.")
        return
    query = message.text.strip()
    prompt = "Answer the student's follow-up question using the given task and solution. Be clear and concise."
    contents = [f"Task: {ctx['question']}\nPrevious solution: {ctx['answer']}\nFollow-up: {query}"]
    started = time.monotonic()
    try:
        answer, error, model = await gemini.generate_homework_response(contents, prompt, False)
        await db.log_request(message.from_user.id, ctx["subject"], ctx["mode_type"], False,
                             bool(answer), error_kind=error, model_name=model,
                             duration_ms=round((time.monotonic() - started) * 1000))
        if not answer:
            await message.answer(ERROR_MESSAGES.get(error, ERROR_MESSAGES["api_error"]))
        else:
            await db.save_context(message.from_user.id, ctx["subject"], ctx["mode_type"], ctx["question"], answer)
            await _reply_chunks(message, answer)
    finally:
        await state.set_state(UserStates.active)


@router.message(UserStates.active, F.photo | F.document | F.text | F.voice)
async def handle_homework(message: Message, bot: Bot, state: FSMContext, db, gemini, settings, album: list[Message] | None = None):
    if message.text and message.text.startswith("/"):
        return
    messages = album or [message]
    data = await state.get_data()
    subject = data.get("subject", "math")
    mode_type = data.get("type", "general")
    if mode_type == "ielts_speaking" and not message.voice:
        await message.answer("Для IELTS Speaking отправьте голосовое сообщение.")
        return
    if mode_type != "ielts_speaking" and message.voice:
        await message.answer("Голосовой разбор доступен в режиме IELTS Speaking.")
        return
    if message.from_user:
        await db.upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    status = await message.answer("🔍 Проверяю задание…")
    started = time.monotonic()
    error = None
    model = None
    response = None
    plot = None
    try:
        contents, has_media, question = await _collect_contents(messages, bot, settings)
        if not contents:
            await status.edit_text("Отправьте текст, фото, PDF или голосовое сообщение в IELTS Speaking.")
            return
        prompt = PROMPTS.get(mode_type, SYSTEM_PROMPT_ENGLISH_GENERAL)
        if mode_type == "math_check":
            prompt = SYSTEM_PROMPT_MATH_CHECK
        typing_task = asyncio.create_task(_keep_typing(bot, message.chat.id))
        try:
            response, error, model, plot = await _make_response(contents, prompt, subject, mode_type, gemini)
        finally:
            typing_task.cancel()
            await typing_task
        if not response:
            await db.log_request(message.from_user.id if message.from_user else message.chat.id,
                                 subject, mode_type, has_media, False, error_kind=error,
                                 model_name=model, duration_ms=round((time.monotonic() - started) * 1000))
            if message.from_user and error in {"quota_exceeded", "network_error", "empty_response", "api_error"}:
                LAST_FAILED[message.from_user.id] = {
                    "contents": contents, "prompt": prompt, "mode_type": mode_type,
                    "subject": subject, "question": question,
                }
                await status.edit_text(ERROR_MESSAGES.get(error, ERROR_MESSAGES["api_error"]), reply_markup=retry_kb())
            else:
                await status.edit_text(ERROR_MESSAGES.get(error, ERROR_MESSAGES["api_error"]), reply_markup=result_kb())
            return
        await db.log_request(message.from_user.id if message.from_user else message.chat.id,
                             subject, mode_type, has_media, True, model_name=model,
                             duration_ms=round((time.monotonic() - started) * 1000))
        user_id = message.from_user.id if message.from_user else message.chat.id
        await db.save_context(user_id, subject, mode_type, question or "Задание по изображению/аудио", response)
        LAST_FAILED.pop(user_id, None)
        await status.delete()
        await _reply_chunks(message, response, plot)
    except ValueError as exc:
        await status.edit_text(str(exc))
    except Exception as exc:
        logging.exception("Homework handler failed")
        error = classify_genai_error(exc)
        if message.from_user:
            await db.log_request(message.from_user.id, subject, mode_type, False, False,
                                 error_kind=error, model_name=model,
                                 duration_ms=round((time.monotonic() - started) * 1000))
        await status.edit_text(ERROR_MESSAGES.get(error, "⚠️ Не удалось обработать запрос."), reply_markup=result_kb())


@router.message(UserStates.choosing_subject)
async def fallback_subject(message: Message):
    await message.answer("Пожалуйста, выберите предмет кнопками /start.")


@router.message(UserStates.choosing_english_type)
async def fallback_english(message: Message):
    await message.answer("Нажмите одну из кнопок меню английского или выберите предмет на панели внизу.")


@router.message(UserStates.active)
async def fallback_unsupported(message: Message):
    await message.answer("В этом режиме отправьте текст, фото, PDF или подходящее голосовое сообщение.")


@router.message()
async def fallback_no_state(message: Message, state: FSMContext):
    await state.set_state(UserStates.choosing_subject)
    await message.answer("Сессия не активна. Начните с /start.")


@router.callback_query(F.data == "retry:last")
async def retry_last(callback, bot: Bot, db, gemini, settings):
    if not callback.message:
        await callback.answer()
        return
    request = LAST_FAILED.get(callback.from_user.id)
    if not request:
        await callback.answer("Повтор устарел. Отправьте задание снова.", show_alert=True)
        return
    await callback.answer("Повторяю проверку…")
    status = await callback.message.answer("🔍 Повторяю проверку…")
    prompt = request["prompt"]
    started = time.monotonic()
    try:
        response, error, model, plot = await _make_response(
            request["contents"], prompt, request["subject"], request["mode_type"], gemini
        )
        if not response:
            await db.log_request(callback.from_user.id, request["subject"], request["mode_type"],
                                 any(not isinstance(item, str) for item in request["contents"]), False,
                                 error_kind=error, model_name=model,
                                 duration_ms=round((time.monotonic() - started) * 1000))
            await status.edit_text(ERROR_MESSAGES.get(error, ERROR_MESSAGES["api_error"]), reply_markup=retry_kb())
            return
        await db.log_request(callback.from_user.id, request["subject"], request["mode_type"],
                             any(not isinstance(item, str) for item in request["contents"]), True,
                             model_name=model, duration_ms=round((time.monotonic() - started) * 1000))
        await db.save_context(callback.from_user.id, request["subject"], request["mode_type"],
                              request["question"] or "Задание", response)
        await status.delete()
        await _reply_chunks(callback.message, response, plot)
        LAST_FAILED.pop(callback.from_user.id, None)
    except Exception:
        logging.exception("Retry failed")
        await status.edit_text("⚠️ Повтор не удался. Попробуйте позже.", reply_markup=retry_kb())
