import json
import shutil
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, Optional


# =========================================================
# 🔹 БАЗОВЫЕ ЧТЕНИЕ / ЗАПИСЬ
# =========================================================

def read_json(path: Path) -> Dict[str, Any]:
    """
    Безопасное чтение JSON.
    Если файла нет — возвращает пустой dict.
    """
    if not path.is_file():
        return {}

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        # Можно позже добавить логирование
        return {}


def write_json_atomic(path: Path, data: Dict[str, Any]) -> None:
    """
    Атомарная запись JSON:
    1) пишем во временный файл
    2) заменяем оригинал
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    tmp_path = path.with_suffix(".tmp")

    tmp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    tmp_path.replace(path)


# =========================================================
# 🔹 BACKUP ПЕРЕД ЗАПИСЬЮ
# =========================================================

def backup_json(path: Path) -> Optional[Path]:
    """
    Создаёт резервную копию JSON перед изменением.
    """
    if not path.is_file():
        return None

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_path = path.with_name(f"{path.stem}_{timestamp}.bak")

    shutil.copy2(path, backup_path)

    return backup_path


# =========================================================
# 🔹 ОБНОВЛЕНИЕ JSON С BACKUP
# =========================================================

def update_json(path: Path, new_data: Dict[str, Any]) -> None:
    """
    Обновляет JSON:
    - делает backup
    - пишет атомарно
    """
    backup_json(path)
    write_json_atomic(path, new_data)


# =========================================================
# 🔹 ЧАСТИЧНОЕ ОБНОВЛЕНИЕ (MERGE)
# =========================================================

def merge_json(path: Path, updates: Dict[str, Any]) -> Dict[str, Any]:
    """
    Обновляет только переданные поля.
    Остальные сохраняет.
    """
    current = read_json(path)

    current.update(updates)

    update_json(path, current)

    return current


# =========================================================
# 🔹 СПИСОК ПАПОК
# =========================================================

def list_dirs(path: Path):
    if not path.is_dir():
        return []

    return [p for p in path.iterdir() if p.is_dir()]


# =========================================================
# 🔹 СПИСОК ФАЙЛОВ
# =========================================================

def list_files(path: Path):
    if not path.is_dir():
        return []

    return [p for p in path.iterdir() if p.is_file()]


# =========================================================
# 🔹 ПРОВЕРКА СУЩЕСТВОВАНИЯ
# =========================================================

def ensure_dir(path: Path):
    path.mkdir(parents=True, exist_ok=True)


# =========================================================
# 🔹 ЛОГИРОВАНИЕ ДЕЙСТВИЙ (ПРОСТОЙ АУДИТ)
# =========================================================

def append_log(log_path: Path, record: Dict[str, Any]) -> None:
    """
    Добавляет запись в JSONL лог.
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)

    record["_ts"] = datetime.utcnow().isoformat()

    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
