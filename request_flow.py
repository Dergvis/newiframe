import asyncio
import json
import logging
import os
import sys
import uuid
from pathlib import Path
import contextlib

from aiogram import Dispatcher, F
from aiogram.types import CallbackQuery, Message

from flows.context import USER_REQUEST_CONTEXT
from flows.manager_flow import manager_alert



# =====================
# НАСТРОЙКИ
# =====================

NOTICE_PARSER_SCRIPT = Path(os.getenv("NOTICE_PARSER_SCRIPT","/home/app/tg-bot/contract_parser/extract_notice.py")).resolve()

CALCULATOR_SCRIPT = Path("/home/app/tg-bot/contract_parser/calculator.py")
CALCULATOR_TIMEOUT_SEC = 60

BASE_DIR = Path(os.getenv("BASE_DATA_DIR", "/data/users")).resolve()

PARSER_SCRIPT = Path(
    os.getenv("PARSER_SCRIPT", "/home/app/tg-bot/contract_parser/extract_nmck.py")
).resolve()

DUAL_RUNNER_SCRIPT = Path(
    os.getenv("DUAL_RUNNER_SCRIPT", "/home/app/tg-bot/contract_parser/dual_runner.py")
).resolve()

PARSER_TIMEOUT_SEC = int(os.getenv("PARSER_TIMEOUT_SEC", "180"))
DUAL_TIMEOUT_SEC = int(os.getenv("DUAL_TIMEOUT_SEC", "600"))

LONG_WAIT_SEC = 60

SEARCH_GIF = os.getenv(
    "SEARCH_GIF",
    "https://media4.giphy.com/media/heIX5HfWgEYlW/giphy.gif"
)

ANALYZE_GIF = os.getenv(
    "ANALYZE_GIF",
    "https://media.giphy.com/media/l46Cy1rHbQ92uuLXa/giphy.gif"
)


# =====================
# ВСПОМОГАТЕЛЬНОЕ
# =====================

async def send_gif(message: Message, gif: str):
    if not gif:
        return
    try:
        await message.answer_animation(gif)
    except Exception:
        logging.exception("[REQUEST_FLOW][GIF_ERROR] gif=%s", gif)


def new_request_dir(user_id: int, username: str | None) -> Path:
    job_id = uuid.uuid4().hex[:16]
    job_hash = uuid.uuid4().hex[:16]

    base = (
        BASE_DIR
        / str(user_id)
        / "jobs"
        / (username or f"user_{user_id}")
        / str(user_id)
        / job_id
        / job_hash
    )

    for sub in ("contracts", "artifacts", "logs"):
        (base / sub).mkdir(parents=True, exist_ok=True)

    logging.warning(
        "[REQUEST_FLOW][JOB_CREATED] user_id=%s job_dir=%s",
        user_id,
        base,
    )

    return base


async def run_cmd(job_dir: Path, cmd: list[str], timeout: int, tag: str) -> bool:
    (job_dir / f"{tag}_cmd.txt").write_text(" ".join(cmd), encoding="utf-8")
    logging.warning("[REQUEST_FLOW][RUN_CMD] tag=%s cmd=%s", tag, " ".join(cmd))

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )

    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        with contextlib.suppress(Exception):
            proc.kill()
        (job_dir / f"{tag}_stderr.txt").write_text(
            f"TIMEOUT after {timeout} sec",
            encoding="utf-8",
        )
        logging.warning("[REQUEST_FLOW][TIMEOUT] tag=%s timeout=%s", tag, timeout)
        return False

    (job_dir / f"{tag}_stdout.txt").write_text(stdout.decode("utf-8", "ignore"), encoding="utf-8")
    (job_dir / f"{tag}_stderr.txt").write_text(stderr.decode("utf-8", "ignore"), encoding="utf-8")

    logging.warning(
        "[REQUEST_FLOW][CMD_DONE] tag=%s returncode=%s",
        tag,
        proc.returncode,
    )

    return proc.returncode == 0


def load_calc(job_dir: Path) -> dict | None:
    p = job_dir / "artifacts" / "calculator_result.json"
    if not p.exists():
        logging.warning("[REQUEST_FLOW][CALC_NOT_FOUND] path=%s", p)
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        logging.exception("[REQUEST_FLOW][CALC_PARSE_ERROR]")
        return None


def extract_guarantees_from_calc(calc: dict) -> list[dict]:
    groups = calc.get("data", {}).get("groups") or calc.get("groups") or []
    result = []

    for g in groups:
        title = g.get("title") or g.get("kind") or "Гарантия"
        inp = g.get("input") or {}
        result.append({
            "title": title,
            "amount": inp.get("amount"),
            "days": inp.get("days"),
        })

    return result


def guarantees_phrase(n: int) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return "банковскую гарантию, которую"
    elif 2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14):
        return "банковские гарантии, которые"
    else:
        return "банковских гарантий, которые"

def fmt_money(v):
    if v is None:
        return "—"
    try:
        return f"{float(v):,.0f}".replace(",", " ") + " ₽"
    except Exception:
        return str(v)


# ============================================================
# 🔑 ЕДИНАЯ ТОЧКА ПОКАЗА РЕЗУЛЬТАТА (ИМЕННО ЕЁ МЫ ПЕРЕИСПОЛЬЗУЕМ)
# ============================================================

async def continue_after_calc(message: Message, job_dir: Path):
    calc = load_calc(job_dir)
    if not calc:
        ctx = USER_REQUEST_CONTEXT.setdefault(
            message.from_user.id, type("Ctx", (), {})()
        )
        ctx.await_phone = True

        await message.answer(
            "⚠️ Не удалось получить результат расчёта.\n\n"
            "Пожалуйста, оставьте номер телефона — менеджер подключится и поможет 📞"
        )
        await manager_alert(
            reason="calculator_result.json отсутствует или не читается",
            message=message,
        )
        return

    guarantees = extract_guarantees_from_calc(calc)
    if not guarantees:
        ctx = USER_REQUEST_CONTEXT.setdefault(
            message.from_user.id, type("Ctx", (), {})()
        )
        ctx.await_phone = True

        await message.answer(
            "⚠️ Калькулятор не смог подобрать подходящие предложения.\n\n"
            "Пожалуйста, оставьте номер телефона — менеджер поможет 📞"
        )
        await manager_alert(
            reason="Калькулятор не вернул ни одной гарантии",
            message=message,
        )
        return

    count = len(guarantees)
    phrase = guarantees_phrase(count)

    lines = [
        "🔎 <b>Мы изучили документацию</b>",
        "",
        f"Нашли {count} {phrase} нужно оформить:",
        "",
    ]

    for idx, g in enumerate(guarantees, start=1):
        lines.append(f"{idx}️⃣ 💼 «{g['title']}»")

    lines += [
        "",
        "Далее покажем лучшие предложения банков по каждой гарантии.",
    ]

    await message.answer("\n".join(lines), parse_mode="HTML")

    from flows.banks_flow import show_banks_picker
    await show_banks_picker(message, calc, job_dir)


# =====================
# FLOW
# =====================

def register_request_flow(dp: Dispatcher):

    @dp.callback_query(F.data == "intake:number")
    async def intake_by_number(cb: CallbackQuery):
        ctx = USER_REQUEST_CONTEXT.setdefault(cb.from_user.id, type("Ctx", (), {})())
        ctx.intake_mode = "number"
        await cb.message.answer("Введите номер закупки или ИКЗ одним сообщением 👇")
        await cb.answer()


    @dp.message(
        F.text &
        F.from_user.func(lambda u: getattr(
            USER_REQUEST_CONTEXT.get(u.id), "intake_mode", None
        ) == "number")
    )
    async def handle_id_text(message: Message):
        ctx = USER_REQUEST_CONTEXT.get(message.from_user.id)
        if not ctx:
            return
        ctx.intake_mode = None
        await run_full_flow(message, id_text=message.text.strip())


    @dp.callback_query(F.data == "intake:file")
    async def intake_by_file(cb: CallbackQuery):
        ctx = USER_REQUEST_CONTEXT.setdefault(cb.from_user.id, type("Ctx", (), {})())
        ctx.intake_mode = "file"
        await cb.message.answer("Загрузите файл контракта (PDF / DOC / DOCX) 👇")
        await cb.answer()


    @dp.message(
        F.document &
        ~F.from_user.func(lambda u: getattr(
            USER_REQUEST_CONTEXT.get(u.id), "upload_mode", False
        ))
    )
    async def handle_contract_file(message: Message):
        ctx = USER_REQUEST_CONTEXT.get(message.from_user.id)
        if not ctx or getattr(ctx, "intake_mode", None) != "file":
            return

        job_dir = new_request_dir(message.from_user.id, message.from_user.username)
        save_path = job_dir / "contracts" / message.document.file_name
        await message.bot.download(message.document, destination=save_path)

        ctx.intake_mode = None
        await run_full_flow(message, id_text=None, job_dir=job_dir)


    async def run_full_flow(
        message: Message,
        *,
        id_text: str | None,
        job_dir: Path | None = None,
    ):
        if job_dir is None:
            job_dir = new_request_dir(message.from_user.id, message.from_user.username)

        await message.answer(
            "🔎 Мы начали искать информацию по вашему тендеру в сети интернет и скоро вернёмся…"
        )
        await send_gif(message, SEARCH_GIF)

        cmd = [sys.executable, str(PARSER_SCRIPT), "--job-dir", str(job_dir)]
        if id_text:
            cmd += ["--id", id_text]

        ok = await run_cmd(job_dir, cmd, PARSER_TIMEOUT_SEC, "parser")
        if not ok:
            await manager_alert(reason="Ошибка парсера", message=message)
            return


        # =========================
        # 🔔 ИЗВЕЩЕНИЕ (print form)
        # =========================
        if id_text:
            ok = await run_cmd(
                job_dir,
                [
                    sys.executable,
                    str(NOTICE_PARSER_SCRIPT),
                    "--ikz", id_text,
                    "--job-dir", str(job_dir),
                ],

                PARSER_TIMEOUT_SEC,
                "notice",
            )

            if not ok:
                await manager_alert(reason="Ошибка extract_notice", message=message)
                return


        ok = await run_cmd(
            job_dir,
            [
                sys.executable,
                str(DUAL_RUNNER_SCRIPT),
                "--base-dir", str(job_dir),
                "--contracts-dir", str(job_dir / "contracts"),
            ],
            DUAL_TIMEOUT_SEC,
            "dual",
        )
        if not ok:
            await manager_alert(reason="Ошибка dual_runner", message=message)
            return


        # 🔑 ВАЖНО: запускаем calculator ВСЕГДА
        ok = await run_cmd(
            job_dir,
            [
                sys.executable,
                str(CALCULATOR_SCRIPT),
                "--job-dir", str(job_dir),
            ],
            CALCULATOR_TIMEOUT_SEC,
            "calculator",
        )
        if not ok:
            await manager_alert(reason="Ошибка calculator", message=message)
            return


        calc = load_calc(job_dir)
        if not calc:
            await manager_alert(reason="calculator_result.json не найден", message=message)
            return

        action = calc.get("action") or (calc.get("data") or {}).get("action")


        if action == "ask_contract_type":
            ctx = USER_REQUEST_CONTEXT.setdefault(
                message.from_user.id, type("Ctx", (), {})()
            )
            ctx.await_law_choice = True
            ctx.job_dir = job_dir

            from ui_keyboards import law_choice_keyboard
            await message.answer(
                "Уточните, в рамках какого закона нужна гарантия:",
                reply_markup=law_choice_keyboard(),
            )
            return

        await continue_after_calc(message, job_dir)
