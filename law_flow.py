import json
import sys
import logging
from pathlib import Path

from aiogram import Router, F
from aiogram.types import CallbackQuery

from flows.context import USER_REQUEST_CONTEXT
from flows.manager_flow import manager_alert
from flows.request_flow import (
    run_cmd,
    load_calc,
    continue_after_calc,
    CALCULATOR_SCRIPT,
    CALCULATOR_TIMEOUT_SEC,
)

router = Router()

logging.warning("🔥 law_flow LOADED")


@router.callback_query(F.data.startswith("law:"))
async def law_selected(cb: CallbackQuery):
    user_id = cb.from_user.id
    ctx = USER_REQUEST_CONTEXT.get(user_id)

    # ============================================================
    # 🛡 ЗАЩИТА
    # ============================================================
    if not ctx or not getattr(ctx, "await_law_choice", False):
        await cb.answer("Закон уже выбран", show_alert=False)
        return

    job_dir_raw = getattr(ctx, "job_dir", None)
    if not job_dir_raw:
        await cb.answer()
        await manager_alert(
            reason="ctx.job_dir отсутствует при выборе закона",
            message=cb.message,
        )
        return

    job_dir = Path(job_dir_raw)
    ctx.await_law_choice = False  # 🔒 снимаем флаг сразу

    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)

    # ============================================================
    # 🧠 НОРМАЛИЗАЦИЯ ЗАКОНА
    # ============================================================
    raw_law_code = cb.data.split(":", 1)[1].strip().lower()

    LAW_MAP = {
        "44": "44",
        "44-фз": "44",
        "44фз": "44",
        "223": "223",
        "223-фз": "223",
        "223фз": "223",
        "commercial": "Коммерческий",
        "коммерческий": "Коммерческий",
        "ком": "Коммерческий",
    }

    law_code = LAW_MAP.get(raw_law_code)
    if not law_code:
        await cb.message.answer("❌ Не удалось определить тип закона.")
        return

    logging.warning("[LAW_FLOW] law_selected=%s job_dir=%s", law_code, job_dir)

    # ============================================================
    # 🗂 СОХРАНЯЕМ АРТЕФАКТ (НЕ ОБЯЗАТЕЛЬНО ДЛЯ ФЛОУ, НО ПОЛЕЗНО)
    # ============================================================
    try:
        art_dir = job_dir / "artifacts"
        art_dir.mkdir(parents=True, exist_ok=True)
        (art_dir / "contract_type.json").write_text(
            json.dumps({"contract_type": law_code}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        logging.exception("[LAW_FLOW][ARTIFACT_WRITE_ERROR]")

    # ============================================================
    # ✍️ ДОПИСЫВАЕМ ЗАКОН В calculator_input.json
    # ============================================================
    calc_input_path = job_dir / "CalculateData" / "calculator_input.json"
    if not calc_input_path.exists():
        await cb.message.answer("❌ calculator_input.json не найден")
        await manager_alert(
            reason="calculator_input.json отсутствует при выборе закона",
            message=cb.message,
        )
        return

    try:
        calc_input = json.loads(calc_input_path.read_text(encoding="utf-8"))

        # 🔑 ВАЖНО: дописываем ВСЕ КЛЮЧИ, которые калькулятор умеет читать
        calc_input["тип_закона"] = law_code
        calc_input["contract_type"] = law_code
        calc_input["law"] = law_code

        calc_input_path.write_text(
            json.dumps(calc_input, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        logging.exception("[LAW_FLOW][CALC_INPUT_UPDATE_ERROR]")
        await cb.message.answer("❌ Ошибка обновления данных калькулятора")
        return

    # ============================================================
    # 🔁 ПЕРЕЗАПУСК КАЛЬКУЛЯТОРА (ТОТ ЖЕ, ЧТО В request_flow)
    # ============================================================
    ok = await run_cmd(
        job_dir,
        [
            sys.executable,
            str(CALCULATOR_SCRIPT),
            "--job-dir",
            str(job_dir),
        ],
        CALCULATOR_TIMEOUT_SEC,
        "calculator_after_law",
    )

    if not ok:
        await cb.message.answer("❌ Ошибка перерасчёта")
        await manager_alert(
            reason="Ошибка calculator после выбора закона",
            message=cb.message,
        )
        return

    # ============================================================
    # 🔑 ЕДИНЫЙ ДАЛЬНЕЙШИЙ ПУТЬ (summary → banks_flow)
    # ============================================================
    calc = load_calc(job_dir)
    if not calc:
        await cb.message.answer("❌ Результат расчёта не найден")
        await manager_alert(
            reason="calculator_result.json отсутствует после выбора закона",
            message=cb.message,
        )
        return

    # ⚠️ ВАЖНО:
    # здесь НИКАКОЙ кастомной логики
    # идём тем же путём, что и auto-flow
    await continue_after_calc(cb.message, job_dir)
