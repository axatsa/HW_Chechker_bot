from typing import Dict, Tuple
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


class UserStates(StatesGroup):
    choosing_subject = State()
    choosing_english_type = State()
    active = State()
    follow_up = State()

MODE_CONFIG: Dict[str, Tuple[str, str, str]] = {
    "math": ("math", "math", "Математика выбрана. Отправьте текст или фото задания."),
    "math_check": ("math", "math_check", "Режим проверки решения выбран. Пришлите условие вместе со своими шагами."),
    "general": ("english", "general", "General English выбран. Отправьте задание."),
    "ielts_task1": ("english", "ielts_task1", "IELTS Writing Task 1: пришлите график/таблицу или ответ."),
    "ielts_task2": ("english", "ielts_task2", "IELTS Writing Task 2: отправьте тему и эссе."),
    "ielts_speaking": ("english", "ielts_speaking", "IELTS Speaking: отправьте голосовое сообщение на английском."),
    "tests": ("english", "tests", "Режим тестов выбран. Отправьте вопросы или фото."),
}


def subject_kb():
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text="🇬🇧 Английский"), KeyboardButton(text="🔢 Математика"))
    return b.as_markup(resize_keyboard=True)


def english_kb():
    b = InlineKeyboardBuilder()
    b.button(text="General English", callback_data="mode:general")
    b.button(text="Тесты", callback_data="mode:tests")
    b.button(text="Writing Task 1", callback_data="mode:ielts_task1")
    b.button(text="Writing Task 2", callback_data="mode:ielts_task2")
    b.button(text="Speaking 🎙", callback_data="mode:ielts_speaking")
    b.adjust(2, 2, 1)
    return b.as_markup()


def quick_modes_kb():
    b = InlineKeyboardBuilder()
    for label, value in [("Математика", "math"), ("Проверить моё решение", "math_check"), ("General", "general"), ("IELTS Task 1", "ielts_task1"), ("IELTS Task 2", "ielts_task2"), ("IELTS Speaking", "ielts_speaking"), ("Тесты", "tests")]:
        b.button(text=label, callback_data=f"mode:{value}")
    b.adjust(2, 1, 2, 2)
    return b.as_markup()


def result_kb():
    b = InlineKeyboardBuilder()
    b.button(text="❓ Уточнить", callback_data="follow:ask")
    b.button(text="❓ Объяснить подробнее", callback_data="follow:explain")
    b.button(text="🔄 Решить иначе", callback_data="follow:redo")
    b.button(text="🇷🇺 Перевести", callback_data="follow:translate")
    b.button(text="🔄 Сменить режим", callback_data="open_mode_picker")
    b.adjust(2, 2, 1)
    return b.as_markup()


def retry_kb():
    b = InlineKeyboardBuilder()
    b.button(text="🔁 Попробовать снова", callback_data="retry:last")
    b.button(text="🔄 Сменить режим", callback_data="open_mode_picker")
    b.adjust(1)
    return b.as_markup()


async def activate_mode(message, state, mode: str):
    subject, mode_type, text = MODE_CONFIG[mode]
    await state.update_data(subject=subject, type=mode_type)
    await state.set_state(UserStates.active)
    await message.answer(text)
