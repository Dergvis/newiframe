from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

@dataclass
class RequestContext:
    # 🔑 базовое
    job_dir: Path

    # 🏦 выбранные банки
    selected_bank_ids: list[str] = field(default_factory=list)

    # 📁 Clientdocs (единый источник истины)
    company_dir: Optional[Path] = None

    # 📎 режим загрузки файлов
    upload_mode: bool = False

    # 📞 ожидание телефона
    await_phone: bool = False


# chat_id -> RequestContext
USER_REQUEST_CONTEXT: dict[int, RequestContext] = {}
