from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from handlers.common import UserStates, activate_mode, english_kb, quick_modes_kb, subject_kb

router = Router()


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(UserStates.choosing_subject)
    await message.answer(
        "👋 Привет! Я помогу с домашними заданиями.\n\n"
        "📘 Английский — General, тесты и IELTS: Task 1 (графики и таблицы), "
        "Task 2 (эссе), Speaking (голосовые ответы).\n"
        "➗ Математика — решение по шагам и графики. Команда /checkmath проверит ваше решение и найдёт ошибку.\n\n"
        "📎 Отправляйте текст, фото или PDF до 20 страниц. Голосовые сообщения принимаются в IELTS Speaking.\n"
        "После ответа можно уточнить, попросить объяснить подробнее, решить иначе или перевести.\n\n"
        "Выберите предмет кнопкой ниже:",
        reply_markup=subject_kb(),
    )


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "📚 <b>Что умеет бот</b>\n\n"
        "➗ <b>Математика</b> — разберёт пример по шагам, объяснит, откуда берётся каждый шаг, "
        "и построит график, если он нужен. Чтобы проверить своё решение, отправьте условие вместе со своими шагами.\n\n"
        "🇬🇧 <b>General English</b> — объяснит непонятную тему и ответит на вопросы; "
        "также поможет проверить упражнения.\n\n"
        "🎓 <b>IELTS</b> — проверит Writing Task 1 или Task 2, оценит по критериям, "
        "подскажет, что улучшить для подготовки к экзамену.\n"
        "🎙 <b>IELTS Speaking</b> — отправьте голосовой ответ на английском. Бот разберёт беглость речи, "
        "словарный запас, грамматику и произношение, даст примерный band score и советы. Оценка неофициальная.\n\n"
        "📝 <b>Тесты</b> — помогут быстро проверить задания с вариантами ответа и понять, "
        "почему подходит правильный вариант.\n\n"
        "📎 Принимаются текст, фото и PDF до 20 страниц. После ответа можно задать уточняющий вопрос, "
        "попросить объяснить подробнее, решить иначе или перевести.\n\n"
        "Выберите режим кнопкой ниже:",
        parse_mode="HTML",
        reply_markup=quick_modes_kb(),
    )


@router.message(Command("math"))
async def math_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "math")


@router.message(Command("checkmath"))
async def check_math_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "math_check")


@router.message(Command("english"))
async def english_command(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(UserStates.choosing_english_type)
    await message.answer("Выберите режим английского:", reply_markup=english_kb())


@router.message(Command("ielts"))
async def ielts_command(message: Message, state: FSMContext):
    await english_command(message, state)


@router.message(Command("general"))
async def general_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "general")


@router.message(Command("tests"))
async def tests_command(message: Message, state: FSMContext):
    await activate_mode(message, state, "tests")


@router.message(F.text == "🇬🇧 Английский")
async def choose_english(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(UserStates.choosing_english_type)
    await message.answer("Выберите режим английского:", reply_markup=english_kb())


@router.message(F.text == "🔢 Математика")
async def choose_math(message: Message, state: FSMContext):
    await state.clear()
    await activate_mode(message, state, "math")


@router.message(F.text == "⬅️ Назад")
async def back(message: Message, state: FSMContext):
    data = await state.get_data()
    if data.get("subject") == "english":
        await state.set_state(UserStates.choosing_english_type)
        await message.answer("Выберите режим английского:", reply_markup=english_kb())
    else:
        await state.set_state(UserStates.choosing_subject)
        await message.answer("Выберите предмет:", reply_markup=subject_kb())
