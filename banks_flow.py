import json
import sys
import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path

from aiogram import Router, F
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from ui_views import map_calc_items_to_bank_cards
from ui_keyboards import linear_offers_keyboard

from flows.context import USER_REQUEST_CONTEXT, RequestContext
from flows.company_flow import show_company_picker
from flows.request_flow import fmt_money

logging.warning("🔥 banks_flow LOADED")

router = Router()

# ======================================================
# STATE
# ======================================================

@dataclass
class BanksState:
    job_dir: Path
    banks_by_kind: dict[str, list[dict]] = field(default_factory=dict)
    selected_by_kind: dict[str, set[str]] = field(default_factory=dict)
    kind_titles: dict[str, str] = field(default_factory=dict)
    bank_id_map: dict[str, dict[str, str]] = field(default_factory=dict)

    guarantee_amount: int | None = None
    guarantee_days: int | None = None
    guarantee_type: str | None = None



# job_dir -> state
USER_BANKS_STATE: dict[str, BanksState] = {}

# chat_id -> job_dir  ❗ ЕДИНСТВЕННО ВЕРНЫЙ КЛЮЧ
USER_JOB_DIR: dict[int, Path] = {}


def _get_state(job_dir: Path) -> BanksState:
    key = str(job_dir)
    if key not in USER_BANKS_STATE:
        USER_BANKS_STATE[key] = BanksState(job_dir=job_dir)
    return USER_BANKS_STATE[key]


def _get_job_dir(chat_id: int) -> Path | None:
    return USER_JOB_DIR.get(chat_id)


# ======================================================
# SHOW BANKS
# ======================================================

async def show_banks_picker(message: Message, calc: dict, job_dir: Path):
    chat_id = message.chat.id

    logging.warning(
        "[BANKS_FLOW][SHOW_BANKS_PICKER] chat_id=%s job_dir=%s",
        chat_id,
        job_dir,
    )

    # 🔥 ФИКС
    USER_JOB_DIR[chat_id] = job_dir

    st = _get_state(job_dir)

    groups = calc.get("groups") or calc.get("data", {}).get("groups")
    if not groups:
        await message.answer("❌ Банковские предложения не найдены")
        return

    st.banks_by_kind.clear()
    st.selected_by_kind.clear()
    st.kind_titles.clear()
    st.bank_id_map.clear()

    # 👉 безопасная инициализация (НИЧЕГО не ломает)
    if not hasattr(st, "guarantee_amount"):
        st.guarantee_amount = None
        st.guarantee_days = None
        st.guarantee_type = None

    shown = 0

    for idx, group in enumerate(groups, start=1):
        title = group.get("title") or group.get("kind") or "Гарантия"
        inp = group.get("input") or {}
        amount = inp.get("amount")
        days = inp.get("days")

        # 👉 сохраняем сумму гарантии ОДИН РАЗ
        if st.guarantee_amount is None and amount is not None:
            st.guarantee_amount = amount
            st.guarantee_days = days
            st.guarantee_type = title

        raw_cards = map_calc_items_to_bank_cards([group])
        logging.warning(
            "[BANKS_FLOW][RAW_CARDS] %s",
            json.dumps(raw_cards, ensure_ascii=False, indent=2),
        )
                
        
        if not raw_cards:
            continue

        kind = f"g{idx}"
        st.kind_titles[kind] = title

        cards = []
        id_map = {}

        for i, card in enumerate(raw_cards):
            sid = str(i)
            rid = str(card.get("id"))

            id_map[sid] = {
                "id": rid,
                "name": (
                    card.get("bank")
                    or card.get("title")
                    or card.get("name")
                    or f"bank_{rid}"
                )
            }

            logging.warning(
                "[BANKS_FLOW][BANK_ID_MAP][%s][%s] id=%s name=%s",
                kind,
                sid,
                rid,
                id_map[sid].get("name"),
            )

            c = card.copy()
            c["id"] = sid
            cards.append(c)

        st.banks_by_kind[kind] = cards
        st.selected_by_kind[kind] = set()
        st.bank_id_map[kind] = id_map

        text = (
            f"{idx}️⃣ 💼 <b>«{title}»</b>\n"
            f"— сумма {fmt_money(amount)} • срок {days or '—'} дней"
        )

        kb = linear_offers_keyboard(
            cards=cards,
            selected=set(),
            kind=kind,
            show_controls=True,
        )

        await message.answer(text, reply_markup=kb, parse_mode="HTML")
        shown += 1

    if shown == 0:
        await message.answer("❌ Банковские предложения не найдены")
        return

    await message.answer(
        "Когда выберете банки, нажмите «Дальше»:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➡️ Дальше", callback_data="bank:next")]
            ]
        ),
    )


# ======================================================
# CALLBACKS
# ======================================================

@router.callback_query(F.data.startswith("bank:toggle:"))
async def bank_toggle(cb: CallbackQuery):
    await cb.answer()

    parts = cb.data.split(":")
    if len(parts) != 4:
        return

    _, _, kind, short_id = parts

    chat_id = cb.message.chat.id
    job_dir = _get_job_dir(chat_id)
    if not job_dir:
        return

    st = _get_state(job_dir)

    if kind not in st.banks_by_kind:
        return

    selected = st.selected_by_kind.setdefault(kind, set())

    if short_id in selected:
        selected.remove(short_id)
    else:
        selected.add(short_id)

    kb = linear_offers_keyboard(
        cards=st.banks_by_kind[kind],
        selected=selected,
        kind=kind,
        show_controls=True,
    )

    await cb.message.edit_reply_markup(reply_markup=kb)


@router.callback_query(F.data.startswith("bank:select_all:"))
async def bank_select_all(cb: CallbackQuery):
    await cb.answer()

    _, _, kind = cb.data.split(":", 2)

    chat_id = cb.message.chat.id
    job_dir = _get_job_dir(chat_id)
    if not job_dir:
        return

    st = _get_state(job_dir)

    cards = st.banks_by_kind.get(kind)
    if not cards:
        return

    selected = st.selected_by_kind.setdefault(kind, set())

    if len(selected) == len(cards):
        selected.clear()
    else:
        selected.update(c["id"] for c in cards)

    kb = linear_offers_keyboard(
        cards=cards,
        selected=selected,
        kind=kind,
        show_controls=True,
    )

    await cb.message.edit_reply_markup(reply_markup=kb)


@router.callback_query(F.data == "bank:next")
async def bank_next(cb: CallbackQuery):
    logging.warning("🔥 BANK_NEXT HANDLER FIRED")

    chat_id = cb.message.chat.id
    job_dir = _get_job_dir(chat_id)
    if not job_dir:
        return

    st = _get_state(job_dir)

    chat_id = cb.message.chat.id
    job_dir = _get_job_dir(chat_id)
    if not job_dir:
        return

    st = _get_state(job_dir)

    real_bank_ids = set()
    real_bank_names = set()

    for kind, sids in st.selected_by_kind.items():
        id_map = st.bank_id_map.get(kind, {})
        for sid in sids:
            if sid in id_map:
                real_bank_ids.add(id_map[sid]["id"])
                if id_map[sid].get("name"):
                    real_bank_names.add(id_map[sid]["name"])


    if not real_bank_ids:
        await cb.answer(
            "Выберите хотя бы один банк",
            show_alert=True,
        )
        return

    doccalc_dir = job_dir / "DocCalc"
    doccalc_dir.mkdir(parents=True, exist_ok=True)

    application_path = doccalc_dir / "application.json"

    logging.warning(
        "[BANKS_FLOW][APPLICATION_PAYLOAD] ids=%s names=%s",
        list(real_bank_ids),
        list(real_bank_names),
    )

    application_path.write_text(
        json.dumps(
            {
                "selected_bank_ids": list(real_bank_ids),
                "selected_banks": list(real_bank_names),
                "guarantee": {
                    "type": st.guarantee_type,
                    "amount": st.guarantee_amount,
                    "days": st.guarantee_days,
                },
                "meta": {"chat_id": chat_id},
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )





    USER_REQUEST_CONTEXT[chat_id] = RequestContext(
        job_dir=job_dir,
        selected_bank_ids=list(real_bank_ids),
    )

    await cb.message.edit_reply_markup(reply_markup=None)

    # ---------- documents.py ----------
    cmd = [
        sys.executable,
        "/home/app/tg-bot/contract_parser/documents.py",
        "--job-dir",
        str(job_dir),
    ]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    stdout, stderr = await proc.communicate()

    if proc.returncode != 0:
        logging.error(
            "[DOCS_ERROR] stderr=%s",
            stderr.decode(errors="ignore"),
        )
        await cb.message.answer("❌ Ошибка формирования документов")
        return

    await show_company_picker(
        message=cb.message,
        job_dir=job_dir,
        selected_bank_ids=list(real_bank_ids),
    )
