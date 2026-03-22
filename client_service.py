from pathlib import Path
from typing import List, Dict, Any, Optional
import uuid

from config import USERS_ROOT
from data_store import read_json, merge_json, write_json_atomic


# =========================================================
# 1️⃣ СПИСОК КЛИЕНТОВ
# =========================================================

def get_all_clients() -> List[Dict[str, Any]]:
    clients = []

    if not USERS_ROOT.exists():
        return clients

    for tg_dir in USERS_ROOT.iterdir():
        if not tg_dir.is_dir() or not tg_dir.name.isdigit():
            continue

        jobs_dir = tg_dir / "jobs"
        if not jobs_dir.is_dir():
            continue

        for username_dir in jobs_dir.iterdir():
            if not username_dir.is_dir():
                continue

            companies = list(username_dir.glob("Clientdocs_*"))
            short_name = "—"

            for company_dir in companies:
                polia_path = company_dir / "Polia for API.json"

                if polia_path.is_file():
                    data = read_json(polia_path) or {}

                    client_block = data.get("client") or {}
                    profile = client_block.get("profile") or {}
                    ul = profile.get("ul") or {}
                    org = ul.get("org") or {}

                    short_name = org.get("short_name") or "—"
                    break

            clients.append({
                "telegram_id": tg_dir.name,
                "username": username_dir.name,
                "companies_count": len(companies),
                "short_name": short_name,
            })

    return sorted(clients, key=lambda x: (x["telegram_id"], x["username"]))


# =========================================================
# 2️⃣ ОДИН КЛИЕНТ
# =========================================================

def get_client(tg_id: str, username: str) -> Optional[Dict[str, Any]]:
    base_path = USERS_ROOT / tg_id / "jobs" / username

    if not base_path.is_dir():
        return None

    company_dirs = [
        p for p in base_path.glob("Clientdocs_*")
        if p.is_dir()
    ]

    companies: List[Dict[str, Any]] = []

    for company_dir in sorted(company_dirs, key=lambda p: p.name):
        company_id = company_dir.name
        short_name = "—"

        polia_path = company_dir / "Polia for API.json"
        if polia_path.is_file():
            data = read_json(polia_path) or {}

            client_block = data.get("client") or {}
            profile = client_block.get("profile") or {}
            ul = profile.get("ul") or {}
            org = ul.get("org") or {}

            short_name = org.get("short_name") or "—"

        companies.append({
            "company_id": company_id,
            "short_name": short_name,
        })

    return {
        "telegram_id": tg_id,
        "username": username,
        "companies": companies,
        "companies_count": len(companies),
    }


# =========================================================
# 3️⃣ КОМПАНИЯ
# =========================================================

def get_company(tg_id: str, username: str, company_id: str) -> Optional[Dict[str, Any]]:
    company_path = USERS_ROOT / tg_id / "jobs" / username / company_id

    if not company_path.is_dir():
        return None

    profile = read_json(company_path / "profile.json") or {}
    legal_address = read_json(company_path / "legal_address.json") or {}

    return {
        "tg_id": tg_id,
        "username": username,
        "company_id": company_id,
        "profile": profile,
        "legal_address": legal_address,
        "path": str(company_path),
    }


# =========================================================
# 3.1️⃣ ОБНОВЛЕНИЕ АНКЕТЫ
# =========================================================

def update_company_profile(
    tg_id: str,
    username: str,
    company_id: str,
    data: Dict[str, Any],
):
    company_path = USERS_ROOT / tg_id / "jobs" / username / company_id
    profile_path = company_path / "profile.json"

    merge_json(profile_path, data)


# =========================================================
# 4️⃣ СПИСОК ЗАЯВОК
# =========================================================

def list_company_requests(
    tg_id: str,
    username: str,
    company_id: str,
) -> List[Dict[str, Any]]:

    company_path = USERS_ROOT / tg_id / "jobs" / username / company_id
    requests_dir = company_path / "requests"

    if not requests_dir.exists():
        return []

    results = []

    for req_file in requests_dir.glob("*.json"):
        data = read_json(req_file) or {}

        results.append({
            "request_id": req_file.stem,
            "data": data,
        })

    return sorted(results, key=lambda x: x["request_id"])


# =========================================================
# 5️⃣ СОЗДАНИЕ ЗАЯВКИ
# =========================================================

def create_request(
    tg_id: str,
    username: str,
    company_id: str,
) -> str:

    request_id = uuid.uuid4().hex

    company_path = USERS_ROOT / tg_id / "jobs" / username / company_id
    requests_dir = company_path / "requests"
    requests_dir.mkdir(parents=True, exist_ok=True)

    request_data = {
        "amount": "",
        "days": "",
        "law": "",
        "guarantee_type": "",
        "status": "draft",
    }

    write_json_atomic(
        requests_dir / f"{request_id}.json",
        request_data,
    )

    return request_id


# =========================================================
# 6️⃣ ОДНА ЗАЯВКА
# =========================================================

def get_request(request_id: str) -> Optional[Dict[str, Any]]:

    for tg_dir in USERS_ROOT.glob("*"):
        if not tg_dir.is_dir():
            continue

        for req_file in tg_dir.glob("**/requests/*.json"):
            if req_file.stem == request_id:
                return read_json(req_file) or {}

    return None


# =========================================================
# 7️⃣ ОБНОВЛЕНИЕ ЗАЯВКИ
# =========================================================

def update_request(request_id: str, data: Dict[str, Any]):

    for tg_dir in USERS_ROOT.glob("*"):
        if not tg_dir.is_dir():
            continue

        for req_file in tg_dir.glob("**/requests/*.json"):
            if req_file.stem == request_id:
                merge_json(req_file, data)
                return


# =========================================================
# 8️⃣ ЧТЕНИЕ Polia
# =========================================================

def get_company_api_json(tg_id: str, username: str, company_id: str):
    polia_path = USERS_ROOT / tg_id / "jobs" / username / company_id / "Polia for API.json"

    if not polia_path.is_file():
        return {}

    return read_json(polia_path) or {}


# =========================================================
# 9️⃣ ERP LAYER
# =========================================================

def _company_dir(tg_id: str, username: str, company_id: str) -> Path:
    return USERS_ROOT / tg_id / "jobs" / username / company_id


def _polia_path(tg_id: str, username: str, company_id: str) -> Path:
    return _company_dir(tg_id, username, company_id) / "Polia for API.json"


def _erp_path(tg_id: str, username: str, company_id: str) -> Path:
    return _company_dir(tg_id, username, company_id) / "erp_data.json"


def deep_merge(base: Any, incoming: Any, *, keep_base_on_null: bool = True) -> Any:

    if incoming is None and keep_base_on_null:
        return base

    if isinstance(base, dict) and isinstance(incoming, dict):
        out = dict(base)
        for k, v in incoming.items():
            if k in out:
                out[k] = deep_merge(out[k], v, keep_base_on_null=keep_base_on_null)
            else:
                if v is None and keep_base_on_null:
                    continue
                out[k] = v
        return out

    if isinstance(base, list) and isinstance(incoming, list):

        def is_primitive_list(x: list) -> bool:
            return all(isinstance(i, (str, int, float, bool)) or i is None for i in x)

        if is_primitive_list(base) and is_primitive_list(incoming):
            seen = set()
            out = []
            for item in base + incoming:
                if item is None:
                    continue
                if item in seen:
                    continue
                seen.add(item)
                out.append(item)
            return out

        return incoming

    return incoming


def sync_erp_with_polia(tg_id: str, username: str, company_id: str) -> Dict[str, Any]:

    polia = read_json(_polia_path(tg_id, username, company_id)) or {}
    erp_p = _erp_path(tg_id, username, company_id)

    if not erp_p.is_file():
        write_json_atomic(erp_p, polia)
        return polia

    erp = read_json(erp_p) or {}
    merged = deep_merge(erp, polia, keep_base_on_null=True)
    write_json_atomic(erp_p, merged)
    return merged


def get_company_erp_json(tg_id: str, username: str, company_id: str) -> Dict[str, Any]:
    """
    Гарантированный sync при каждом открытии компании.
    """
    return sync_erp_with_polia(tg_id, username, company_id)
