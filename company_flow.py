import json
import logging
from pathlib import Path
from dataclasses import dataclass, field

from aiogram import Router, F
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from flows.context import USER_REQUEST_CONTEXT
from flows.documents_flow import show_documents_flow

router = Router()
logging.warning("🔥 company_flow LOADED")


# =====================
# UI STATE (ТОЛЬКО СПИСОК КОМПАНИЙ)
# =====================

@dataclass
class CompanyState:
    companies: list[Path] = field(default_factory=list)


USER_COMPANY_STATE: dict[int, CompanyState] = {}


def _get_state(user_id: int) -> CompanyState:
    if user_id not in USER_COMPANY_STATE:
        USER_COMPANY_STATE[user_id] = CompanyState()
    return USER_COMPANY_STATE[user_id]


# =====================
# HELPERS
# =====================

def _resolve_clientdocs_base(job_dir: Path) -> Path:
    """
    job_dir =
    /data/users/<tg_id>/jobs/<username>/<tg_id>/<request>/<hash>

    Clientdocs лежат в:
    /data/users/<tg_id>/jobs/<username>/
    """
    return job_dir.parents[2]


def _find_companies(job_dir: Path) -> list[Path]:
    base = _resolve_clientdocs_base(job_dir)
    companies: list[Path] = []

    for p in base.glob("Clientdocs_*"):
        if not p.is_dir():
            continue

        erp_path = p / "erp_data.json"
        if not erp_path.exists():
            continue

        try:
            data = json.loads(erp_path.read_text(encoding="utf-8"))
        except Exception:
            logging.exception("Failed to read erp_data.json: %s", erp_path)
            continue

        short_name = (
            data
            .get("client", {})
            .get("profile", {})
            .get("ul", {})
            .get("org", {})
            .get("short_name")
        )

        if short_name:
            companies.append(p)

    logging.info("Found %d companies via erp_data.json in %s", len(companies), base)
    return sorted(companies)

def _company_title(company_dir: Path) -> str:
    erp_path = company_dir / "erp_data.json"

    try:
        data = json.loads(erp_path.read_text(encoding="utf-8"))
        return (
            data
            .get("client", {})
            .get("profile", {})
            .get("ul", {})
            .get("org", {})
            .get("short_name", company_dir.name)
        )
    except Exception:
        logging.exception("Failed to read erp_data.json")
        return company_dir.name




def _build_companies_keyboard(companies: list[Path]) -> InlineKeyboardMarkup:
    rows = []

    for c in companies:
        rows.append([
            InlineKeyboardButton(
                text=_company_title(c),
                callback_data=f"company:select:{c.name}",
            )
        ])

    rows.append([
        InlineKeyboardButton(
            text="➕ Гарантия для новой компании",
            callback_data="company:new",
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


# =====================
# PUBLIC API
# =====================

async def show_company_picker(
    message: Message,
    job_dir: Path,
    selected_bank_ids: list[str],
):
    """
    Вызывается из banks_flow после нажатия «Дальше»
    """

    if not job_dir:
        await message.answer("❌ Внутренняя ошибка. Нет job_dir.")
        return

    st = _get_state(message.from_user.id)
    st.companies = _find_companies(job_dir)

    # ❌ КОМПАНИЙ НЕТ → СРАЗУ ДОКУМЕНТЫ (НОВАЯ КОМПАНИЯ)
    if not st.companies:
        await show_documents_flow(
            message=message,
            job_dir=job_dir,
            company_dir=None,
            selected_bank_ids=selected_bank_ids,
        )
        return

    # ✅ КОМПАНИИ ЕСТЬ → ВЫБОР
    await message.answer(
        "🏢 Выберите компанию:",
        reply_markup=_build_companies_keyboard(st.companies),
    )


# =====================
# CALLBACKS
# =====================

@router.callback_query(F.data == "company:new")
async def company_new(cb: CallbackQuery):
    await cb.answer()

    ctx = USER_REQUEST_CONTEXT.get(cb.from_user.id)
    if not ctx or not ctx.job_dir:
        await cb.message.answer("❌ Контекст заявки утерян. Начните заново.")
        return

    # ✅ ПРОСТО ПОКАЗЫВАЕМ ВЕСЬ СПИСОК ДОКУМЕНТОВ
    await show_documents_flow(
        message=cb.message,
        job_dir=ctx.job_dir,
        company_dir=None,
        selected_bank_ids=list(ctx.selected_bank_ids),
    )

@router.callback_query(F.data.startswith("company:select:"))
async def company_select(cb: CallbackQuery):
    await cb.answer()

    user_id = cb.from_user.id
    company_name = cb.data.split(":", 2)[2]

    ctx = USER_REQUEST_CONTEXT.get(user_id)
    if not ctx or not ctx.job_dir:
        await cb.message.answer("❌ Контекст заявки утерян. Начните заново.")
        return

    base = _resolve_clientdocs_base(ctx.job_dir)
    company_dir = base / company_name

    if not company_dir.exists():
        await cb.message.answer("❌ Папка компании не найдена")
        return

    ctx.company_dir = company_dir

    logging.warning(
        "[COMPANY_SELECTED] user_id=%s company=%s dir=%s",
        user_id,
        company_name,
        company_dir,
    )

    await show_documents_flow(
        message=cb.message,
        job_dir=ctx.job_dir,
        company_dir=company_dir,
        selected_bank_ids=list(ctx.selected_bank_ids),
    )


