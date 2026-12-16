import time

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from handlers.common import MODE_CONFIG, UserStates, activate_mode, quick_modes_kb, result_kb
from services.gemini import ERROR_MESSAGES
from utils.html_format import format_safe_html, chunk_html_text

router = Router()


@router.callback_query(F.data == "open_mode_picker")
async def open_mode_picker(callback: CallbackQuery):
    await callback.answer()
    if callback.message:
        await callback.message.answer("Выберите режим:", reply_markup=quick_modes_kb())


@router.callback_query(F.data.startswith("mode:"))
async def switch_mode(callback: CallbackQuery, state: FSMContext):
    mode = callback.data.split(":", 1)[1]
    if mode not in MODE_CONFIG:
        await callback.answer("Неизвестный режим", show_alert=True)
        return
    await callback.answer()
    if callback.message:
        await activate_mode(callback.message, state, mode)


@router.callback_query(F.data == "follow:ask")
async def ask_followup(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(UserStates.follow_up)
    if callback.message:
        await callback.message.answer("Напишите уточняющий вопрос по последнему заданию.")


@router.callback_query(F.data.in_({"follow:redo", "follow:translate", "follow:explain"}))
async def followup_action(callback: CallbackQuery, db, gemini):
    if not callback.message:
        await callback.answer()
        return
    ctx = await db.get_context(callback.from_user.id)
    if not ctx:
        await callback.answer("Сначала отправьте задание.", show_alert=True)
        return
    await callback.answer("Готовлю ответ…")
    if callback.data == "follow:translate":
        instruction = "Translate the following answer into natural Russian. Preserve equations and layout."
    elif callback.data == "follow:explain":
        instruction = "Explain the previous solution step by step in simpler language, with a small example if useful."
    else:
        instruction = "Solve the same task by a different valid method. Be concise and explain the key steps."
    contents = [f"Task: {ctx['question']}\nPrevious answer: {ctx['answer']}\nInstruction: {instruction}"]
    started = time.monotonic()
    text, error, model = await gemini.generate_homework_response(contents, instruction, False)
    await db.log_request(callback.from_user.id, ctx["subject"], ctx["mode_type"], False,
                         bool(text), error_kind=error, model_name=model,
                         duration_ms=round((time.monotonic() - started) * 1000))
    if not text:
        await callback.message.answer(ERROR_MESSAGES.get(error, ERROR_MESSAGES["api_error"]))
        return
    for part in chunk_html_text(format_safe_html(text)):
        await callback.message.answer(part, parse_mode="HTML", reply_markup=result_kb())


