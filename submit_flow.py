import json
import logging
import asyncio
import sys
from pathlib import Path
from datetime import datetime

from aiogram import Router, F
from aiogram.types import CallbackQuery

from flows.context import USER_REQUEST_CONTEXT, RequestContext
from ui_keyboards import main_menu as main_menu_kb
from flows.manager_flow import manager_new_application_from_application_json


router = Router()
logging.warning("🔥 submit_flow LOADED")


# =====================
# SCRIPTS PATHS
# =====================

EXTRACT_CONTACTS_SCRIPT = Path(
    "/home/app/tg-bot/contract_parser/extract_contacts_and_customer.py"
).resolve()

AGGREGATE_REQUEST_SCRIPT = Path(
    "/home/app/tg-bot/contract_parser/aggregate_client_request.py"
).resolve()

INN_BALANCE_SCRIPT = Path(
    "/home/app/tg-bot/INN_Balance.py"

).resolve()


# =====================
# HELPERS
# =====================

def _load_nmck_from_calcdata(job_dir: Path) -> dict:
    for subdir in ("CalculateData", "DocCalc", "calcdata"):
        p = job_dir / subdir / "extract_nmck.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                logging.exception("[NMCK] Failed to read %s", p)
                return {}
    return {}


def _get_job_id(job_dir: Path) -> str:
    try:
        return job_dir.parents[1].name
    except Exception:
        return "unknown_job"


def _read_json_safe(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        logging.exception("Failed to read JSON: %s", path)
        return None


def _load_parsed_from_artifacts(job_dir: Path) -> dict:
    artifacts_dir = job_dir / "artifacts"
    if not artifacts_dir.exists():
        return {}

    for fname in (
        "parser_result.json",
        "nmck.json",
        "purchase_info.json",
        "calculator_input.json",
    ):
        p = artifacts_dir / fname
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue

    return {}


def _resolve_purchase_id(*, id_text: str | None, parsed: dict) -> tuple[str | None, str]:
    if id_text:
        return id_text.strip(), "id_text"

    for key in (
        "regNumber",
        "reg_number",
        "purchaseNumber",
        "purchase_id",
        "purchaseId",
        "number",
        "ikz",
        "noticeInfoId",
    ):
        val = parsed.get(key)
        if val:
            return str(val), f"parsed.{key}"

    return None, "none"


def _looks_like_purchase_id(val: str) -> bool:
    val = val.strip()
    return (
        (val.isdigit() and len(val) in (19, 20))
        or "zakupki.gov.ru" in val
        or "noticeInfoId=" in val
    )


async def _run_script(tag: str, cmd: list[str]):
    logging.warning("[%s][RUN] %s", tag, " ".join(cmd))

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        stdout, stderr = await proc.communicate()

        logging.warning("[%s][DONE] returncode=%s", tag, proc.returncode)

        if stdout:
            logging.info("[%s][STDOUT]\n%s", tag, stdout.decode("utf-8", "ignore"))
        if stderr:
            logging.error("[%s][STDERR]\n%s", tag, stderr.decode("utf-8", "ignore"))

        return proc.returncode == 0

    except Exception:
        logging.exception("[%s][EXCEPTION]", tag)
        return False


# =====================
# CORE LOGIC
# =====================

def build_request_bundle(*, job_dir: Path, selected_bank_ids: list[str], company_dir: Path | None) -> dict:
    bundle = {
        "meta": {
            "created_at": datetime.utcnow().isoformat(),
            "job_id": _get_job_id(job_dir),
            "job_dir": str(job_dir),
        },
        "banks": selected_bank_ids,
        "company": None,
        "documents": [],
        "artifacts": {},
    }

    if company_dir:
        profile_path = company_dir / "client_docs" / "files" / "client_profile.json"
        if profile_path.exists():
            bundle["company"] = _read_json_safe(profile_path)
        else:
            bundle["company"] = {"error": "client_profile.json not found"}
    else:
        bundle["company"] = {"new_company": True}

    if company_dir:
        docs_dir = company_dir / "client_docs" / "files"
        if docs_dir.exists():
            bundle["documents"] = [f.name for f in docs_dir.glob("*") if f.is_file()]

    artifacts_dir = job_dir / "artifacts"
    if artifacts_dir.exists():
        for p in artifacts_dir.glob("*.json"):
            bundle["artifacts"][p.name] = str(p)

    doccalc_dir = job_dir / "DocCalc"
    if doccalc_dir.exists():
        bundle["artifacts"]["DocCalc"] = str(doccalc_dir)

    return bundle


def save_request_bundle(*, bundle: dict, company_dir: Path | None, job_dir: Path) -> Path:
    job_id = bundle["meta"]["job_id"]
    target_dir = company_dir if company_dir else job_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    path = target_dir / f"request_{job_id}_bundle.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")

    logging.info("✅ Request bundle saved: %s", path)
    return path


# =====================
# CALLBACK
# =====================
@router.callback_query(F.data == "doc:submit")
async def submit_request(cb: CallbackQuery):
    user_id = cb.from_user.id
    await cb.answer("⏳ Отправляем заявку…")

    ctx: RequestContext | None = USER_REQUEST_CONTEXT.get(user_id)
    if not ctx or not ctx.job_dir:
        await cb.message.answer("❌ Контекст заявки утерян.")
        return

    if getattr(ctx, "is_submitting", False):
        return

    if not ctx.selected_bank_ids:
        await cb.message.answer("❌ Не выбраны банки.")
        return

    ctx.is_submitting = True
    job_dir = ctx.job_dir

    await cb.message.answer(
        "✅ <b>Заявка принята</b>\n\n"
        "Мы уже заводим заявку в банки.\n"
        "Скоро вернемся к вам",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )

    # 1️⃣ extract contacts
    parsed = {
        **_load_parsed_from_artifacts(job_dir),
        **_load_nmck_from_calcdata(job_dir),
    }

    purchase_id, _ = _resolve_purchase_id(
        id_text=getattr(ctx, "id_text", None),
        parsed=parsed,
    )

    if purchase_id and _looks_like_purchase_id(purchase_id):
        await _run_script(
            "EXTRACT_CONTACTS",
            [
                sys.executable,
                str(EXTRACT_CONTACTS_SCRIPT),
                "--purchase-id",
                purchase_id,
                "--job-dir",
                str(job_dir),
                "--headless",
            ],
        )

    # 1.5️⃣ INN + Checko (НОВОЕ, АККУРАТНО)
    company_dir = getattr(ctx, "company_dir", None)
    if company_dir:
        profile_path = company_dir / "client_docs" / "files" / "client_profile.json"
        if not profile_path.exists():
            await _run_script(
                "INN_BALANCE",
                [
                    sys.executable,
                    str(INN_BALANCE_SCRIPT),
                    "--client-dir",
                    str(company_dir),
                ],
            )

    # 2️⃣ aggregate
    await _run_script(
        "AGGREGATE_REQUEST",
        [
            sys.executable,
            str(AGGREGATE_REQUEST_SCRIPT),
            "--job-dir",
            str(job_dir),
        ],
    )

    # 3️⃣ bundle
    bundle = build_request_bundle(
        job_dir=job_dir,
        selected_bank_ids=list(ctx.selected_bank_ids),
        company_dir=company_dir,
    )

    bundle_path = save_request_bundle(
        bundle=bundle,
        company_dir=company_dir,
        job_dir=job_dir,
    )

    # 🔔 УВЕДОМЛЯЕМ МЕНЕДЖЕРОВ О НОВОЙ ЗАЯВКЕ
    await manager_new_application_from_application_json(
        job_dir=job_dir,
        message=cb.message,
    )

    USER_REQUEST_CONTEXT.pop(user_id, None)

