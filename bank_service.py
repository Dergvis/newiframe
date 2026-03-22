import json
from pathlib import Path
from typing import Dict, Any, List

from config import (
    AVAILABLE_BANKS,
    BANK_LOGS_ROOT,
    REQUEST_STATUS_ROOT,
)
from data_store import (
    read_json,
    write_json_atomic,
    ensure_dir,
    append_log,
)
from client_service import get_request, update_request


# =========================================================
# 🔹 СПИСОК ДОСТУПНЫХ БАНКОВ
# =========================================================

def list_available_banks() -> List[Dict[str, str]]:
    return AVAILABLE_BANKS


# =========================================================
# 🔹 ФОРМИРОВАНИЕ PAYLOAD
# =========================================================

def build_bank_payload(request_id: str) -> Dict[str, Any]:
    """
    Формирует JSON для отправки в банк.
    """
    request_data = get_request(request_id)

    if not request_data:
        raise Exception("Request not found")

    payload = {
        "request_id": request_id,
        "amount": request_data.get("amount"),
        "days": request_data.get("days"),
        "law": request_data.get("law"),
        "guarantee_type": request_data.get("guarantee_type"),
    }

    return payload


# =========================================================
# 🔹 ОТПРАВКА В БАНК
# =========================================================

def send_request_to_bank(request_id: str, bank_code: str) -> Dict[str, Any]:
    """
    Отправляет заявку в банк.
    Пока — заглушка.
    """

    payload = build_bank_payload(request_id)

    # Логируем отправку
    _log_bank_event(
        request_id=request_id,
        bank_code=bank_code,
        event_type="send_attempt",
        payload=payload,
    )

    try:
        # =====================================================
        # 🔥 ЗДЕСЬ БУДЕТ РЕАЛЬНЫЙ API ЗАПРОС
        # =====================================================

        fake_response = {
            "status": "received",
            "bank_request_id": f"{bank_code.upper()}-{request_id[:8]}",
        }

        # =====================================================

        # Сохраняем ответ
        _save_bank_response(
            request_id=request_id,
            bank_code=bank_code,
            response=fake_response,
        )

        # Обновляем статус заявки
        update_request(
            request_id,
            {
                "status": "sent_to_bank",
                "last_bank": bank_code,
            },
        )

        return {"success": True}

    except Exception as e:
        _log_bank_event(
            request_id=request_id,
            bank_code=bank_code,
            event_type="error",
            payload={"error": str(e)},
        )

        update_request(
            request_id,
            {
                "status": "error",
            },
        )

        return {"success": False, "error": str(e)}


# =========================================================
# 🔹 СОХРАНЕНИЕ ОТВЕТА БАНКА
# =========================================================

def _save_bank_response(
    request_id: str,
    bank_code: str,
    response: Dict[str, Any],
):
    """
    Сохраняет ответ банка в system/bank_logs.
    """

    bank_dir = BANK_LOGS_ROOT / request_id
    ensure_dir(bank_dir)

    write_json_atomic(
        bank_dir / f"{bank_code}_response.json",
        response,
    )


# =========================================================
# 🔹 ПОЛУЧЕНИЕ СТАТУСА БАНКА
# =========================================================

def get_bank_status(request_id: str, bank_code: str) -> Dict[str, Any]:
    """
    Возвращает сохранённый статус банка.
    """

    response_path = BANK_LOGS_ROOT / request_id / f"{bank_code}_response.json"

    if not response_path.is_file():
        return {
            "status": "not_sent",
            "details": None,
        }

    response = read_json(response_path)

    return {
        "status": response.get("status"),
        "details": response,
    }


# =========================================================
# 🔹 ЛОГИРОВАНИЕ СОБЫТИЙ
# =========================================================

def _log_bank_event(
    request_id: str,
    bank_code: str,
    event_type: str,
    payload: Dict[str, Any],
):
    """
    Пишет JSONL лог.
    """

    log_path = BANK_LOGS_ROOT / request_id / f"{bank_code}.log"

    append_log(
        log_path,
        {
            "request_id": request_id,
            "bank": bank_code,
            "event": event_type,
            "payload": payload,
        },
    )
