import json
import logging
import zipfile
import shutil
import subprocess


from pathlib import Path

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from flows.context import USER_REQUEST_CONTEXT, RequestContext
from flows.documents_flow import show_documents_flow


router = Router()
log = logging.getLogger(__name__)


# =====================
# HELPERS
# =====================

def _ensure_dirs(company_dir: Path) -> Path:
    """
    Clientdocs_x/client_docs/files
    """
    files_dir = company_dir / "client_docs" / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    return files_dir


def _load_sroki(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        log.exception("[UPLOAD][SROKI][READ_ERROR] path=%s", path)
        return []


def _save_sroki(path: Path, rows: list[dict]):
    path.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _touch_unknown_doc(sroki: list[dict]):
    """
    Добавляем запись о загруженном документе без определения типа
    """
    sroki.append({
        "Вид документа/Сумма": "unknown",
        "Есть ли документ": "есть",
        "Срок действия": None,
    })


def _get_client_id(job_dir: Path) -> str:
    """
    job_dir = .../<client_id>/<job_hash>
    """
    try:
        return job_dir.parents[0].name
    except Exception:
        return "unknown_client"



# =====================
# CALLBACK: START UPLOAD
# =====================

@router.callback_query(F.data == "doc:upload")
async def start_upload(cb: CallbackQuery):
    user_id = cb.from_user.id
    ctx: RequestContext | None = USER_REQUEST_CONTEXT.get(user_id)

    log.warning(
        "[UPLOAD][START] user_id=%s ctx_exists=%s job_dir=%s",
        user_id,
        bool(ctx),
        getattr(ctx, "job_dir", None),
    )



    # 🔒 АВАРИЙНЫЙ СТОП: ждём телефон
    if ctx and getattr(ctx, "await_phone", False):
        await cb.message.answer(
            "📞 <b>Сначала оставьте номер телефона</b>\n\n"
            "Менеджер уже подключён и свяжется с вами.",
            parse_mode="HTML",
        )
        await cb.answer()
        return



    if not ctx or not ctx.job_dir:
        await cb.message.answer("❌ Контекст заявки утерян. Начните заново.")
        await cb.answer()
        return

    # ---------- COMPANY ----------
    company_dir = getattr(ctx, "company_dir", None)

    if company_dir and company_dir.exists():
        log.warning(
            "[UPLOAD][COMPANY_REUSE] user_id=%s company_dir=%s",
            user_id,
            company_dir,
        )

        # 🔒 ВАЖНО: больше НИЧЕГО не создаём
        ctx.upload_mode = True
        await cb.message.answer(
            "📎 <b>Загрузка документов</b>\n\n"
            "Вы можете продолжить загрузку файлов.",
            parse_mode="HTML",
        )
        await cb.answer()
        return

    else:
        base = ctx.job_dir.parents[2]

        idx = 1
        while True:
            candidate = base / f"Clientdocs_{idx}"
            if not candidate.exists():
                break
            idx += 1

        # папка для документов
        (candidate / "client_docs" / "files").mkdir(parents=True, exist_ok=True)

        # 🔥 НОВЫЙ КОРРЕКТНЫЙ ШАБЛОН client_profile.json
        client_profile_template = {
            "full_name": "",
            "short_name": "",
            "legal_form": "",
            "okopf": "",
            "ogrn": "",
            "kpp": "",
            "okpo": "",
            "okato": "",
            "okved_main": "",
            "oktmo": "",
            "INN": ""
        }

        (candidate / "client_profile.json").write_text(
            json.dumps(client_profile_template, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # файл сроков документов
        (candidate / "SrokiDocov.json").write_text("[]", encoding="utf-8")

        # связь компании с заявкой
        client_id = _get_client_id(ctx.job_dir)
        (candidate / "client_id.txt").write_text(client_id, encoding="utf-8")

        (candidate / "telegram_user_id.txt").write_text(
            str(user_id),
            encoding="utf-8",
        )


        ctx.company_dir = candidate
                
        # 🔐 фиксируем связь заявки и Clientdocs на диске
        (ctx.job_dir / "clientdocs_path.txt").write_text(
            str(candidate),
            encoding="utf-8",
        )
                
        

        log.warning(
            "[UPLOAD][COMPANY_CREATED] user_id=%s company_dir=%s client_id=%s",
            user_id,
            candidate,
            client_id,
        )


    # ---------- 🔥 ВКЛЮЧАЕМ UPLOAD MODE ----------
    ctx.upload_mode = True

    log.warning(
        "[UPLOAD][MODE_ON] user_id=%s company_dir=%s",
        user_id,
        ctx.company_dir,
    )

    await cb.message.answer(
        "📎 <b>Загрузка документов</b>\n\n"
        "Пришлите документы одним или несколькими файлами.\n"
        "PDF, DOC, DOCX, JPG, PNG.\n\n"
        "Я напишу после каждого загруженного файла.",
        parse_mode="HTML",
    )
    await cb.answer()


# =====================
# MESSAGE: FILE UPLOAD
# =====================

@router.message(
    (F.document | F.photo) &
    F.from_user.func(
        lambda u: getattr(
            USER_REQUEST_CONTEXT.get(u.id), "upload_mode", False
        )
    )
)
async def handle_file_upload(message: Message):
    user_id = message.from_user.id
    ctx: RequestContext = USER_REQUEST_CONTEXT.get(user_id)

    log.warning(
        "[UPLOAD][INCOMING] msg_id=%s user_id=%s upload_mode=%s",
        message.message_id,
        user_id,
        getattr(ctx, "upload_mode", None),
    )

    # 🔒 АВАРИЙНЫЙ СТОП: ждём телефон
    if getattr(ctx, "await_phone", False):
        await message.answer(
            "📞 <b>Пожалуйста, сначала оставьте номер телефона</b>\n\n"
            "Менеджер уже подключён и поможет вам.",
            parse_mode="HTML",
        )
        return



    company_dir = getattr(ctx, "company_dir", None)
    
    # 🔄 попытка восстановления Clientdocs из job_dir
    if not company_dir and ctx and ctx.job_dir:
        path_file = ctx.job_dir / "clientdocs_path.txt"
        if path_file.exists():
            try:
                company_dir = Path(path_file.read_text().strip())
                if company_dir.exists():
                    ctx.company_dir = company_dir
                    log.warning(
                        "[UPLOAD][COMPANY_RESTORED] user_id=%s company_dir=%s",
                        user_id,
                        company_dir,
                    )
            except Exception:
                log.exception("[UPLOAD][COMPANY_RESTORE_FAILED]")

    
    if not company_dir:
        log.error(
            "[UPLOAD][ERROR] msg_id=%s reason=no_company_dir ctx=%s",
            message.message_id,
            ctx,
        )
        await message.answer("❌ Компания для загрузки не определена.")
        return

    files_dir = _ensure_dirs(company_dir)

    # ---------- SAVE FILE ----------
    if message.document:
        doc = message.document
        filename = doc.file_name or f"document_{doc.file_id}"
        target = files_dir / filename

        log.warning(
            "[UPLOAD][SAVE_DOC] msg_id=%s filename=%s target=%s",
            message.message_id,
            filename,
            target,
        )

        await message.bot.download(doc, destination=target)

    elif message.photo:
        photo = message.photo[-1]
        filename = f"photo_{photo.file_id}.jpg"
        target = files_dir / filename

        log.warning(
            "[UPLOAD][SAVE_PHOTO] msg_id=%s filename=%s target=%s",
            message.message_id,
            filename,
            target,
        )

        await message.bot.download(photo, destination=target)

    else:
        log.warning(
            "[UPLOAD][SKIP] msg_id=%s reason=unknown_type",
            message.message_id,
        )
        return


    # ---------- EXTRACT ARCHIVE (ZIP / RAR) ----------
    suffix = target.suffix.lower()

    # === ZIP ===
    if suffix == ".zip":
        extract_dir = files_dir / target.stem
        extract_dir.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(target, "r") as zf:
                for name in zf.namelist():
                    if ".." in name or name.startswith("/"):
                        raise ValueError("Unsafe zip content")

                zf.extractall(extract_dir)

            log.warning(
                "[UPLOAD][UNZIP] extracted zip %s to %s",
                target,
                extract_dir,
            )

            target.unlink(missing_ok=True)

        except Exception:
            log.exception("[UPLOAD][UNZIP_ERROR] failed to extract %s", target)


    # === RAR ===
    if suffix == ".rar":
        extract_dir = files_dir / target.stem
        extract_dir.mkdir(parents=True, exist_ok=True)

        try:
            import subprocess

            subprocess.run(
                ["unrar", "x", "-o+", str(target), str(extract_dir)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            log.warning(
                "[UPLOAD][UNRAR] extracted rar %s to %s",
                target,
                extract_dir,
            )

            target.unlink(missing_ok=True)

        except Exception:
            log.exception("[UPLOAD][UNRAR_ERROR] failed to extract %s", target)



    log.warning(
        "[UPLOAD][SAVED] msg_id=%s path=%s exists=%s",
        message.message_id,
        target,
        target.exists(),
    )

    # ---------- UPDATE SrokiDocov.json ----------
    sroki_path = company_dir / "SrokiDocov.json"
    sroki = _load_sroki(sroki_path)

    _touch_unknown_doc(sroki)
    _save_sroki(sroki_path, sroki)

    log.warning(
        "[UPLOAD][SROKI_UPDATED] msg_id=%s entries=%s",
        message.message_id,
        len(sroki),
    )

    # ---------- CONTINUE FLOW (БЕЗ КЛАВИАТУРЫ) ----------
    await show_documents_flow(
        message=message,
        job_dir=ctx.job_dir,
        company_dir=company_dir,
        selected_bank_ids=list(ctx.selected_bank_ids),
        silent=True,   # 🔥 КЛЮЧ
    )


