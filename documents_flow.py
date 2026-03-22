diff --git a/documents_flow.py b/documents_flow.py
index 21138a912503038b66a0067db918138277787a3c..205f2d432e9fd8406f534f36f42b081aed9b1bb1 100644
--- a/documents_flow.py
+++ b/documents_flow.py
@@ -1,248 +1,227 @@
-# flows/documents_flow.py
-import json
-import logging
-from pathlib import Path
-from typing import Any, List
-from datetime import date, datetime
-
-from aiogram import Router
-from aiogram.types import (
-    Message,
-    InlineKeyboardMarkup,
-    InlineKeyboardButton,
-    ReplyKeyboardRemove,
-)
-
-router = Router()
-log = logging.getLogger(__name__)
-
-
-# =====================
-# UTILS
-# =====================
-
-def _read_json(path: Path) -> Any:
-    try:
-        return json.loads(path.read_text(encoding="utf-8"))
-    except Exception:
-        log.exception("Failed to read JSON: %s", path)
-        return None
-
-
-def _normalize(text: str) -> str:
-    return text.strip().lower()
-
-
-def _parse_date(value: str | None) -> date | None:
-    if not value:
-        return None
-    try:
-        return datetime.strptime(value, "%Y-%m-%d").date()
-    except Exception:
-        return None
-
-
-# =====================
-# UI
-# =====================
-
-def documents_actions_keyboard(
-    *,
-    show_upload: bool,
-    show_submit: bool = True,
-) -> InlineKeyboardMarkup:
-    rows: list[list[InlineKeyboardButton]] = []
-
-    if show_upload:
-        rows.append([
-            InlineKeyboardButton(
-                text="📎 Загрузить документы",
-                callback_data="doc:upload",
-            )
-        ])
-
-    if show_submit:
-        rows.append([
-            InlineKeyboardButton(
-                text="✅ Отправить заявку",
-                callback_data="doc:submit",
-            )
-        ])
-
-    return InlineKeyboardMarkup(inline_keyboard=rows)
-
-
-# =====================
-# REQUIRED DOCUMENTS
-# =====================
-
-def _extract_required_docs(job_dir: Path) -> List[dict]:
-    p = job_dir / "DocCalc" / "documents_required.json"
-    if not p.exists():
-        p2 = job_dir / "artifacts" / "documents_required.json"
-        if not p2.exists():
-            log.warning("documents_required.json not found in %s", job_dir)
-            return []
-        p = p2
-
-    data = _read_json(p)
-    if not isinstance(data, dict):
-        return []
-
-    out: list[dict] = []
-
-    for g in data.get("groups", []):
-        if not isinstance(g, dict):
-            continue
-
-        for d in g.get("required_documents", []):
-            if isinstance(d, dict):
-                name = (d.get("name") or d.get("title") or "").strip()
-                if name:
-                    out.append({"name": name})
-            elif isinstance(d, str):
-                name = d.strip()
-                if name:
-                    out.append({"name": name})
-
-    uniq, seen = [], set()
-    for d in out:
-        key = _normalize(d["name"])
-        if key in seen:
-            continue
-        seen.add(key)
-        uniq.append(d)
-
-    return uniq
-
-
-# =====================
-# MERGE LOGIC
-# =====================
-
-def _merge_required_with_sroki(
-    required_docs: list[dict],
-    sroki_rows: list[dict],
-) -> list[dict]:
-
-    today = date.today()
-    index = {}
-
-    for row in sroki_rows:
-        name = (
-            row.get("Вид документа/Сумма")
-            or row.get("Вид документа")
-            or row.get("Документ")
-            or row.get("Наименование")
-        )
-        if name:
-            index[_normalize(name)] = row
-
-    result = []
-
-    for doc in required_docs:
-        key = _normalize(doc["name"])
-        row = index.get(key)
-
-        status = "missing"
-        expires_at = None
-
-        if row:
-            has_doc = _normalize(str(row.get("Есть ли документ", ""))) == "есть"
-            expires_at = _parse_date(row.get("Срок действия"))
-
-            if has_doc:
-                if expires_at and expires_at < today:
-                    status = "expired"
-                else:
-                    status = "ok"
-
-        result.append({
-            "name": doc["name"],
-            "status": status,
-            "expires_at": expires_at.isoformat() if expires_at else None,
-        })
-
-    return result
-
-
-# =====================
-# PUBLIC FLOW
-# =====================
-
-async def show_documents_flow(
-    message: Message,
-    job_dir: Path,
-    company_dir: Path | None,
-    selected_bank_ids: list[str],
-    *,
-    silent: bool = False,   # 🔥 КЛЮЧЕВОЙ ФЛАГ
-):
-    required_docs = _extract_required_docs(job_dir)
-    if not required_docs:
-        await message.answer("❌ Не удалось определить список документов.")
-        return
-
-    # ===== ТИХИЙ РЕЖИМ =====
-    if silent:
-        await message.answer(
-            "📎 Документ принят и добавлен к заявке.",
-            reply_markup=ReplyKeyboardRemove(),
-        )
-        return
-
-    # ===== НОВАЯ КОМПАНИЯ =====
-    if company_dir is None:
-        lines = ["📄 <b>Документы для новой компании:</b>", ""]
-        for d in required_docs:
-            lines.append(f"⬆️ {d['name']}")
-
-        await message.answer(
-            "\n".join(lines),
-            parse_mode="HTML",
-            reply_markup=documents_actions_keyboard(show_upload=True),
-        )
-        return
-
-    # ===== НЕТ SrokiDocov =====
-    sroki_path = company_dir / "SrokiDocov.json"
-    if not sroki_path.exists():
-        lines = ["📄 <b>Документы:</b>", ""]
-        for d in required_docs:
-            lines.append(f"⬆️ {d['name']}")
-
-        await message.answer(
-            "\n".join(lines),
-            parse_mode="HTML",
-            reply_markup=documents_actions_keyboard(show_upload=True),
-        )
-        return
-
-    sroki = _read_json(sroki_path)
-    if not isinstance(sroki, list):
-        await message.answer("❌ Некорректный формат SrokiDocov.json")
-        return
-
-    merged = _merge_required_with_sroki(required_docs, sroki)
-    need_upload = [d for d in merged if d["status"] in ("missing", "expired")]
-
-    # ===== ВСЁ ЕСТЬ =====
-    if not need_upload:
-        await message.answer(
-            "✅ <b>По этой компании все необходимые документы уже есть и актуальны.</b>\n\n"
-            "Можно отправлять заявку.",
-            parse_mode="HTML",
-            reply_markup=documents_actions_keyboard(show_upload=False),
-        )
-        return
-
-    # ===== НУЖНО ЗАГРУЗИТЬ =====
-    lines = ["📄 <b>Документы для загрузки:</b>", ""]
-    for d in need_upload:
-        lines.append(f"⬆️ {d['name']}")
-
-    await message.answer(
-        "\n".join(lines),
-        parse_mode="HTML",
-        reply_markup=documents_actions_keyboard(show_upload=True),
-    )
+# flows/documents_flow.py
+import json
+import logging
+from datetime import date, datetime
+from pathlib import Path
+from typing import Any
+
+from aiogram import Router
+from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, ReplyKeyboardRemove
+
+router = Router()
+log = logging.getLogger(__name__)
+
+
+STATUS_OK = "ok"
+STATUS_MISSING = "missing"
+STATUS_EXPIRED = "expired"
+
+
+# =====================
+# UTILS
+# =====================
+
+def _read_json(path: Path) -> Any:
+    try:
+        return json.loads(path.read_text(encoding="utf-8"))
+    except Exception:
+        log.exception("Failed to read JSON: %s", path)
+        return None
+
+
+def _normalize(text: str) -> str:
+    return text.strip().lower()
+
+
+def _parse_date(value: str | None) -> date | None:
+    if not value:
+        return None
+    try:
+        return datetime.strptime(value, "%Y-%m-%d").date()
+    except Exception:
+        return None
+
+
+def _uniq_docs_by_name(docs: list[dict[str, str]]) -> list[dict[str, str]]:
+    uniq: list[dict[str, str]] = []
+    seen: set[str] = set()
+    for item in docs:
+        key = _normalize(item["name"])
+        if key in seen:
+            continue
+        seen.add(key)
+        uniq.append(item)
+    return uniq
+
+
+def _build_docs_lines(title: str, docs: list[dict[str, Any]]) -> str:
+    lines = [title, ""]
+    for d in docs:
+        suffix = ""
+        if d.get("status") == STATUS_EXPIRED:
+            suffix = " (истёк срок)"
+        lines.append(f"⬆️ {d['name']}{suffix}")
+    return "\n".join(lines)
+
+
+# =====================
+# UI
+# =====================
+
+def documents_actions_keyboard(*, show_upload: bool, show_submit: bool = True) -> InlineKeyboardMarkup:
+    rows: list[list[InlineKeyboardButton]] = []
+
+    if show_upload:
+        rows.append([InlineKeyboardButton(text="📎 Загрузить документы", callback_data="doc:upload")])
+
+    if show_submit:
+        rows.append([InlineKeyboardButton(text="✅ Отправить заявку", callback_data="doc:submit")])
+
+    return InlineKeyboardMarkup(inline_keyboard=rows)
+
+
+# =====================
+# REQUIRED DOCUMENTS
+# =====================
+
+def _extract_required_docs(job_dir: Path) -> list[dict[str, str]]:
+    sources = [
+        job_dir / "DocCalc" / "documents_required.json",
+        job_dir / "artifacts" / "documents_required.json",
+    ]
+
+    src = next((p for p in sources if p.exists()), None)
+    if not src:
+        log.warning("documents_required.json not found in %s", job_dir)
+        return []
+
+    data = _read_json(src)
+    if not isinstance(data, dict):
+        return []
+
+    docs: list[dict[str, str]] = []
+    for group in data.get("groups", []):
+        if not isinstance(group, dict):
+            continue
+
+        for raw in group.get("required_documents", []):
+            if isinstance(raw, dict):
+                name = (raw.get("name") or raw.get("title") or "").strip()
+            elif isinstance(raw, str):
+                name = raw.strip()
+            else:
+                name = ""
+
+            if name:
+                docs.append({"name": name})
+
+    return _uniq_docs_by_name(docs)
+
+
+# =====================
+# MERGE LOGIC
+# =====================
+
+def _merge_required_with_sroki(required_docs: list[dict[str, str]], sroki_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
+    today = date.today()
+
+    index: dict[str, dict[str, Any]] = {}
+    for row in sroki_rows:
+        name = (
+            row.get("Вид документа/Сумма")
+            or row.get("Вид документа")
+            or row.get("Документ")
+            or row.get("Наименование")
+        )
+        if name:
+            index[_normalize(str(name))] = row
+
+    result: list[dict[str, Any]] = []
+    for doc in required_docs:
+        key = _normalize(doc["name"])
+        row = index.get(key)
+
+        status = STATUS_MISSING
+        expires_at: date | None = None
+
+        if row:
+            has_doc = _normalize(str(row.get("Есть ли документ", ""))) == "есть"
+            expires_at = _parse_date(row.get("Срок действия"))
+
+            if has_doc:
+                status = STATUS_EXPIRED if (expires_at and expires_at < today) else STATUS_OK
+
+        result.append(
+            {
+                "name": doc["name"],
+                "status": status,
+                "expires_at": expires_at.isoformat() if expires_at else None,
+            }
+        )
+
+    return result
+
+
+# =====================
+# PUBLIC FLOW
+# =====================
+
+async def show_documents_flow(
+    message: Message,
+    job_dir: Path,
+    company_dir: Path | None,
+    selected_bank_ids: list[str],
+    *,
+    silent: bool = False,
+):
+    # keeping arg for compatibility with existing calls; can be used later for bank-specific doc requirements
+    _ = selected_bank_ids
+
+    required_docs = _extract_required_docs(job_dir)
+    if not required_docs:
+        await message.answer("❌ Не удалось определить список документов.")
+        return
+
+    if silent:
+        await message.answer("📎 Документ принят и добавлен к заявке.", reply_markup=ReplyKeyboardRemove())
+        return
+
+    if company_dir is None:
+        await message.answer(
+            _build_docs_lines("📄 <b>Документы для новой компании:</b>", required_docs),
+            parse_mode="HTML",
+            reply_markup=documents_actions_keyboard(show_upload=True),
+        )
+        return
+
+    sroki_path = company_dir / "SrokiDocov.json"
+    if not sroki_path.exists():
+        await message.answer(
+            _build_docs_lines("📄 <b>Документы:</b>", required_docs),
+            parse_mode="HTML",
+            reply_markup=documents_actions_keyboard(show_upload=True),
+        )
+        return
+
+    sroki = _read_json(sroki_path)
+    if not isinstance(sroki, list):
+        await message.answer("❌ Некорректный формат SrokiDocov.json")
+        return
+
+    merged = _merge_required_with_sroki(required_docs, sroki)
+    need_upload = [d for d in merged if d["status"] in (STATUS_MISSING, STATUS_EXPIRED)]
+
+    if not need_upload:
+        await message.answer(
+            "✅ <b>По этой компании все необходимые документы уже есть и актуальны.</b>\n\n"
+            "Можно отправлять заявку.",
+            parse_mode="HTML",
+            reply_markup=documents_actions_keyboard(show_upload=False),
+        )
+        return
+
+    await message.answer(
+        _build_docs_lines("📄 <b>Документы для загрузки:</b>", need_upload),
+        parse_mode="HTML",
+        reply_markup=documents_actions_keyboard(show_upload=True),
+    )
