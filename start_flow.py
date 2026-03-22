from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardRemove,
)

from flows.context import USER_REQUEST_CONTEXT

from flows.manager_flow import manager_alert

router = Router()

WELCOME_TEXT = (
    "👋 <b>Здравствуйте!</b>\n\n"
    "Я помогу подобрать банковскую гарантию по вашей закупке."
)

HOW_IT_WORKS_TEXT = (
    "<b>Как это работает:</b>\n\n"
    "1️⃣ Передайте номер закупки / ИКЗ или файл контракта\n"
    "2️⃣ Мы проанализируем требования и условия\n"
    "3️⃣ Покажем банки с лучшими предложениями\n\n"
    "Выберите, как передать данные 👇"
)


def start_inline_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📄 Передать номер закупки / ИКЗ", callback_data="intake:number")],
            [InlineKeyboardButton(text="📎 Загрузить файл контракта", callback_data="intake:file")],
            [InlineKeyboardButton(text="👨‍💼 Позвать менеджера", callback_data="intake:manager")],
        ]
    )


async def render_start(message: Message):
    await message.answer(WELCOME_TEXT, parse_mode="HTML")
    await message.answer(HOW_IT_WORKS_TEXT, reply_markup=start_inline_kb(), parse_mode="HTML")


async def _reset_and_start(message: Message, prefix_text: str):
    user_id = message.from_user.id
    USER_REQUEST_CONTEXT.pop(user_id, None)

    # убираем reply-клавиатуру, если она была
    await message.answer(prefix_text, reply_markup=ReplyKeyboardRemove())
    await render_start(message)


@router.message(CommandStart())
async def cmd_start(message: Message):
    await _reset_and_start(message, "🔄 Начинаем новую заявку")


@router.message(F.text == "Направить еще одну заявку")
async def start_new_request(message: Message):
    await _reset_and_start(message, "🆕 Начинаем новую заявку")


@router.message(F.text.in_({"/help", "Помощь"}))
async def help_cmd(message: Message):
    await message.answer(
        "Вы можете передать номер закупки / ИКЗ или загрузить файл контракта.\n"
        "Если нужна помощь — нажмите «Позвать менеджера».",
    )

@router.callback_query(F.data == "intake:manager")
async def intake_manager(cb):
    """
    Ручной вызов менеджера.
    Полный стоп автоматического сценария.
    """

    user_id = cb.from_user.id

    # если контекста ещё нет — создаём пустой
    ctx = USER_REQUEST_CONTEXT.get(user_id)
    if not ctx:
        # ⚠️ job_dir может быть ещё не создан — это нормально
        ctx = USER_REQUEST_CONTEXT[user_id] = type("TmpCtx", (), {})()

    # 🔥 СТОП-ФЛАГ
    ctx.await_phone = True

    # на всякий случай — отключаем режимы ввода
    if hasattr(ctx, "intake_mode"):
        ctx.intake_mode = None
    if hasattr(ctx, "upload_mode"):
        ctx.upload_mode = False

    await cb.message.answer(
        "👨‍💼 <b>Подключаем менеджера</b>\n\n"
        "Пожалуйста, напишите номер телефона для связи 📞",
        parse_mode="HTML",
    )

    # 🔔 уведомляем менеджеров
    await manager_alert(
        reason="Ручной вызов менеджера",
        message=cb.message,
    )

    await cb.answer()

@router.message(F.text == "Позвать менеджера")
async def reply_call_manager(message: Message):
    """
    Вызов менеджера из reply-клавиатуры (главное меню)
    """

    user_id = message.from_user.id
    ctx = USER_REQUEST_CONTEXT.get(user_id)

    if not ctx:
        ctx = USER_REQUEST_CONTEXT[user_id] = type("TmpCtx", (), {})()

    # 🔥 стоп всей автоматики
    ctx.await_phone = True

    # на всякий случай сбрасываем режимы
    if hasattr(ctx, "intake_mode"):
        ctx.intake_mode = None
    if hasattr(ctx, "upload_mode"):
        ctx.upload_mode = False

    await message.answer(
        "👨‍💼 <b>Подключаем менеджера</b>\n\n"
        "Пожалуйста, напишите номер телефона для связи 📞",
        parse_mode="HTML",
    )

    await manager_alert(
        reason="Ручной вызов менеджера (reply-кнопка)",
        message=message,
    )
