# flows/manager_flow.py

import logging
import re
from pathlib import Path

from aiogram import Router, F
from aiogram.types import Message

from flows.context import USER_REQUEST_CONTEXT, RequestContext

router = Router()
log = logging.getLogger(__name__)

# =====================
# НАСТРОЙКИ
# =====================

# ❗ Прямые Telegram ID менеджеров
MANAGER_CHAT_IDS = [
    980271339,
    198622128,
]

# =====================
# HELPERS
# =====================

def try_parse_phone(raw: str) -> str | None:
    if not raw:
        return None

    digits = re.sub(r"[^\d]", "", raw)

    if len(digits) == 11 and digits.startswith("8"):
        return "+7" + digits[1:]

    if len(digits) == 11 and digits.startswith("7"):
        return "+" + digits

    if len(digits) == 10:
        return "+7" + digits

    return None


# =====================
# CORE: ALERT MANAGER
# =====================

async def manager_alert(reason: str, message: Message):
    user = message.from_user
    ctx: RequestContext | None = USER_REQUEST_CONTEXT.get(user.id)

    job_dir = getattr(ctx, "job_dir", None)

    text = (
        "⚠️ <b>Вызов менеджера</b>\n\n"
        f"<b>Причина:</b> {reason}\n\n"
        f"<b>Пользователь:</b> @{user.username or '—'}\n"
        f"<b>TG ID:</b> {user.id}\n"
        f"<b>Заявка:</b> {job_dir if job_dir else 'ещё не создана'}"
    )

    log.warning(
        "[MANAGER_ALERT] user_id=%s reason=%s job_dir=%s",
        user.id,
        reason,
        job_dir,
    )

    for chat_id in MANAGER_CHAT_IDS:
        try:
            await message.bot.send_message(
                chat_id,
                text,
                parse_mode="HTML",
            )
        except Exception:
            log.exception(
                "[MANAGER_ALERT][SEND_ERROR] chat_id=%s",
                chat_id,
            )


# =====================
# PHONE INPUT HANDLER
# =====================

@router.message(F.text)
async def handle_phone_input(message: Message):
    user_id = message.from_user.id
    ctx: RequestContext | None = USER_REQUEST_CONTEXT.get(user_id)

    if not ctx or not ctx.await_phone:
        return

    phone = try_parse_phone(message.text)
    if not phone:
        await message.answer(
            "❌ Не удалось распознать номер телефона.\n"
            "Пожалуйста, отправьте номер в формате +7XXXXXXXXXX"
        )
        return

    ctx.await_phone = False

    log.warning(
        "[PHONE_RECEIVED] user_id=%s phone=%s job_dir=%s",
        user_id,
        phone,
        getattr(ctx, "job_dir", None),
    )

    await message.answer(
        "✅ Спасибо! Менеджер свяжется с вами в ближайшее время."
    )

    await manager_alert(
        reason=f"Получен телефон клиента: {phone}",
        message=message,
    )


import json


def _load_application(job_dir: Path) -> dict | None:
    app_path = job_dir / "DocCalc" / "application.json"
    if not app_path.exists():
        log.error("[APPLICATION] application.json not found: %s", app_path)
        return None

    try:
        return json.loads(app_path.read_text(encoding="utf-8"))
    except Exception:
        log.exception("[APPLICATION] failed to read %s", app_path)
        return None


async def manager_new_application_from_application_json(
    *,
    job_dir: Path,
    message: Message,
):
    app = _load_application(job_dir)
    if not app:
        return

    guarantee = app.get("guarantee", {})
    banks = app.get("selected_banks", [])

    text = (
        "📨 <b>Новая заявка</b>\n\n"
        f"🏦 <b>Банки:</b> {', '.join(banks) if banks else '—'}\n"
        f"📄 <b>Тип гарантии:</b> {guarantee.get('type', '—')}\n"
        f"💰 <b>Сумма:</b> {guarantee.get('amount', '—')}\n"
        f"⏳ <b>Срок:</b> {guarantee.get('days', '—')} дней\n\n"
        f"📁 <b>Заявка:</b>\n{job_dir}"
    )

    log.warning(
        "[MANAGER_NEW_APPLICATION] job_dir=%s banks=%s",
        job_dir,
        banks,
    )

    for chat_id in MANAGER_CHAT_IDS:
        try:
            await message.bot.send_message(
                chat_id,
                text,
                parse_mode="HTML",
            )
        except Exception:
            log.exception(
                "[MANAGER_NEW_APPLICATION][SEND_ERROR] chat_id=%s",
                chat_id,
            )
