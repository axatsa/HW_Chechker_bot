from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from handlers.common import UserStates, activate_mode, english_kb, quick_modes_kb, subject_kb

router = Router()


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.set_state(UserStates.choosing_subject)
    await message.answer(
        "👋 Привет! Я помогу с домашними заданиями.\n\n"
        "📘 Английский — откроет IELTS: Task 1 (графики и таблицы), "
        "Task 2 (эссе) и Speaking (голосовые ответы). В /help: General — проверка английского, "
        "Тесты — ответы на вопросы с вариантами.\n"
        "➗ Математика — решение по шагам и графики. Команда /checkmath проверит ваше решение и найдёт ошибку.\n\n"
        "📎 Отправляйте текст, фото или PDF до 20 страниц. Голосовые сообщения принимаются в IELTS Speaking.\n"
        "После ответа можно уточнить, попросить объяснить подробнее, решить иначе или перевести.\n\n"
        "Выберите предмет кнопкой ниже:",
        reply_markup=subject_kb(),
    )


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer("Выберите режим, затем отправьте условие текстом, фото, PDF или голосовым сообщением для IELTS Speaking.", reply_markup=quick_modes_kb())


@router.message(Command("math"))
async def math_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "math")


@router.message(Command("checkmath"))
async def check_math_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "math_check")


@router.message(Command("english"))
async def english_command(message: Message, state: FSMContext):
    await state.set_state(UserStates.choosing_english_type)
    await message.answer("Выберите раздел IELTS:", reply_markup=english_kb())


@router.message(Command("ielts"))
async def ielts_command(message: Message, state: FSMContext):
    await english_command(message, state)


@router.message(Command("general"))
async def general_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "general")


@router.message(Command("tests"))
async def tests_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "tests")


@router.message(UserStates.choosing_subject, F.text == "🇬🇧 Английский")
async def choose_english(message: Message, state: FSMContext):
    await state.set_state(UserStates.choosing_english_type)
    await message.answer("Выберите раздел:", reply_markup=english_kb())


@router.message(UserStates.choosing_subject, F.text == "🔢 Математика")
async def choose_math(message: Message, state: FSMContext):
    await activate_mode(message, state, "math")


@router.message(F.text == "⬅️ Назад")
async def back(message: Message, state: FSMContext):
    data = await state.get_data()
    if data.get("subject") == "english":
        await state.set_state(UserStates.choosing_english_type)
        await message.answer("Выберите раздел:", reply_markup=english_kb())
    else:
        await state.set_state(UserStates.choosing_subject)
        await message.answer("Выберите предмет:", reply_markup=subject_kb())
