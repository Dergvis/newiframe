#!/usr/bin/env python3
"""
client_card_builder.py

Собирает "карточку клиента" по папке заявки (job_dir).

Использование из консоли:
    python client_card_builder.py --job-dir /path/to/job_dir --output card.json

Если --output не задан, выводит JSON в stdout.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def _safe_read_json(path: Path) -> Optional[Any]:
    """
    Безопасно читает JSON из файла. Если файла нет или ошибка парсинга —
    возвращает None.
    """
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _read_trace(job_dir: Path) -> List[Dict[str, Any]]:
    """
    Читает <job_dir>/logs/trace.jsonl как список событий.
    Каждая строка — отдельный JSON-объект.
    """
    trace_path = job_dir / "logs" / "trace.jsonl"
    events: List[Dict[str, Any]] = []
    if not trace_path.is_file():
        return events

    for line in trace_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
            if isinstance(rec, dict):
                events.append(rec)
        except Exception:
            # плохая строка — пропускаем
            continue
    return events


def _read_documents_required(job_dir: Path) -> Dict[str, Any]:
    """
    Читает <job_dir>/DocCalc/documents_required.json.
    Возвращает {"ok": bool, "groups": [...], "required_unique": [...]} либо {"ok": False, "error": "..."}.
    """
    doccalc_dir = job_dir / "DocCalc"
    f = doccalc_dir / "documents_required.json"
    if not f.is_file():
        return {"ok": False, "error": "documents_required.json not found"}

    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "error": f"read error: {e}"}

    groups = data.get("groups") or []
    # собираем уникальные названия из всех groups[].required_documents
    titles: List[str] = []
    for g in groups:
        required = g.get("required_documents") or []
        for t in required:
            if isinstance(t, str):
                t_norm = " ".join(t.strip().split())
                if t_norm and t_norm not in titles:
                    titles.append(t_norm)

    return {"ok": True, "groups": groups, "required_unique": titles}


def _read_client_docs_index(job_dir: Path) -> List[Dict[str, Any]]:
    """
    Сканирует <job_dir>/client_docs/files и, если есть, подмешивает результаты OCR
    из <job_dir>/client_docs/ocr/<имя_файла>.json.
    """
    client_docs_dir = job_dir / "client_docs"
    files_dir = client_docs_dir / "files"
    ocr_dir = client_docs_dir / "ocr"

    docs: List[Dict[str, Any]] = []
    if not files_dir.is_dir():
        return docs

    for f in sorted(files_dir.glob("**/*")):
        if not f.is_file():
            continue
        rel = f.relative_to(job_dir)
        entry: Dict[str, Any] = {
            "file_name": f.name,
            "saved_name": f.name,
            "relative_path": str(rel),
            "mime_type": None,
            "file_size": f.stat().st_size,
            "uploaded_at": None,
        }

        # Подмешиваем OCR-мета, если есть
        if ocr_dir.is_dir():
            ocr_path = ocr_dir / f"{f.name}.json"
            if ocr_path.is_file():
                try:
                    ocr_data = json.loads(ocr_path.read_text(encoding="utf-8"))
                except Exception:
                    ocr_data = {}
                entry["doc_type_code"] = ocr_data.get("doc_type_code")
                entry["doc_type_title"] = ocr_data.get("doc_type_title")
                entry["doc_type_score"] = ocr_data.get("score")

                # Поля паспорта (берём первую страницу)
                pages = ocr_data.get("pages") or {}
                if isinstance(pages, dict) and pages:
                    keys = list(pages.keys())
                    # аккуратно сортируем, если ключи — цифры/строки-цифры
                    try:
                        keys_sorted = sorted(keys, key=lambda k: int(k))
                    except Exception:
                        keys_sorted = keys
                    pf = pages.get(keys_sorted[0])
                    if isinstance(pf, dict):
                        entry["passport_fields"] = pf

        docs.append(entry)

    return docs




def _infer_ids_from_path(job_dir: Path) -> Dict[str, Any]:
    """
    Пытаемся восстановить client_id/request_id/telegram_id/username из структуры пути:
        <BASE_DIR>/<user_folder>/<tg_id>/<client_id>/<request_id>
    """
    parts = job_dir.resolve().parts
    # Нам нужны последние 4 компонента
    # .../<user_folder>/<tg_id>/<client_id>/<request_id>
    if len(parts) < 4:
        return {
            "user_folder": None,
            "telegram_id": None,
            "client_id": None,
            "request_id": job_dir.name,
        }

    user_folder, tg_id, client_id, request_id = parts[-4], parts[-3], parts[-2], parts[-1]
    telegram_id_int: Optional[int] = None
    try:
        telegram_id_int = int(tg_id)
    except Exception:
        telegram_id_int = None

    return {
        "user_folder": user_folder,
        "telegram_id": telegram_id_int,
        "telegram_id_raw": tg_id,
        "client_id": client_id,
        "request_id": request_id,
    }


def build_client_card(job_dir: Path) -> Dict[str, Any]:
    """
    Основная функция: собирает структуру "карточки клиента" по job_dir.
    Никаких исключений наружу не выбрасывает — максимум заполняет поля None/пустыми.
    """
    job_dir = job_dir.resolve()

    ids = _infer_ids_from_path(job_dir)

    # Блоки данных
    calc_input = _safe_read_json(job_dir / "CalculateData" / "calculator_input.json")
    calc_result = _safe_read_json(job_dir / "artifacts" / "calculator_result.json")
    doccalc_app = _safe_read_json(job_dir / "DocCalc" / "application.json")
    docs_required = _read_documents_required(job_dir)
    client_docs = _read_client_docs_index(job_dir)
    trace_events = _read_trace(job_dir)

    card: Dict[str, Any] = {
        "job_dir": str(job_dir),
        "ids": ids,
        "calculator": {
            "input": calc_input,
            "result": calc_result,
        },
        "doccalc": {
            "application": doccalc_app,
            "documents_required": docs_required,
        },
        "client_documents": client_docs,
        "trace": trace_events,
    }

    # Для удобства: вытаскиваем некоторые ключевые поля в "summary"
    summary: Dict[str, Any] = {}

    # Попробуем вытащить из calculator_result сумму, срок и т.п., если они есть
    if isinstance(calc_result, dict):

        # Вытаскиваем краткую сводку по группам гарантии
        groups = calc_result.get("groups") or []

        guarantees_summary = []
        for g in groups:
            if not isinstance(g, dict):
                continue
            inp = g.get("input") or {}
            best = g.get("best_offer") or {}
            guarantees_summary.append(
                {
                    "kind": g.get("kind"),
                    "amount": inp.get("amount"),
                    "days": inp.get("days"),
                    "contract_type": inp.get("contract_type"),
                    "best_bank": best.get("bank"),
                    "best_commission": best.get("commission"),
                    "best_annual_rate": best.get("annual_rate"),
                }
            )

        if guarantees_summary:
            # Полный список гарантий (обеспечение / обязательства и т.п.)
            summary["guarantees"] = guarantees_summary

            # Если общей суммы/срока ещё нет — берём из первой группы
            if summary.get("amount") is None:
                summary["amount"] = guarantees_summary[0].get("amount")
            if summary.get("days") is None:
                summary["days"] = guarantees_summary[0].get("days")

            # Тип гарантии — объединяем виды из всех групп
            kinds = [g["kind"] for g in guarantees_summary if g.get("kind")]
            if kinds and summary.get("guarantee_type") is None:
                summary["guarantee_type"] = ", ".join(kinds)

        # --- запасной вариант: берём значения с верхнего уровня calc_result,
        #     но только если они ещё НЕ заполнены ---

        # тип гарантии
        if summary.get("guarantee_type") is None:
            summary["guarantee_type"] = (
                calc_result.get("guarantee_type")
                or calc_result.get("type")
                or calc_result.get("тип_гарантии")
            )

        # сумма
        if summary.get("amount") is None:
            summary["amount"] = (
                calc_result.get("amount")
                or calc_result.get("sum")
                or calc_result.get("сумма")
            )

        # срок (дни / дата окончания — в зависимости от того, что есть)
        if summary.get("days") is None:
            summary["days"] = (
                calc_result.get("days")
                or calc_result.get("duration_days")
                or calc_result.get("срок_в_днях")
            )

        # закон
        if summary.get("law") is None:
            summary["law"] = (
                calc_result.get("law")
                or calc_result.get("law_type")
                or calc_result.get("тип_закона")
            )


    # Если в calculator_input.json есть "тип_закона" — берём оттуда
    if isinstance(calc_input, dict):
        law_in = (
            calc_input.get("law")
            or calc_input.get("law_type")
            or calc_input.get("тип_закона")
        )
        if law_in and not summary.get("law"):
            summary["law"] = law_in
    elif isinstance(calc_input, list) and calc_input:
        row0 = calc_input[0]
        if isinstance(row0, dict):
            law_in = (
                row0.get("law")
                or row0.get("law_type")
                or row0.get("тип_закона")
            )
            if law_in and not summary.get("law"):
                summary["law"] = law_in

    # Документы: просто количество загруженных файлов
    summary["client_docs_count"] = len(client_docs)

    card["summary"] = summary

    return card


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Сборка карточки клиента по job_dir")
    parser.add_argument(
        "--job-dir",
        required=True,
        help="Путь к папке заявки (job_dir), например: /data/.../<client_id>/<request_id>",
    )
    parser.add_argument(
        "--output",
        "-o",
        help="Файл для записи карточки в виде JSON. Если не указан — печатаем в stdout.",
    )

    args = parser.parse_args(argv)

    job_dir = Path(args.job_dir)
    if not job_dir.is_dir():
        print(f"Ошибка: job_dir '{job_dir}' не существует или не является директорией", file=sys.stderr)
        return 1

    card = build_client_card(job_dir)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Карточка сохранена в {out_path}")
    else:
        json.dump(card, sys.stdout, ensure_ascii=False, indent=2)
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
