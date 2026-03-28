from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from typing import Any

from session_store import SessionStore


@dataclass
class ServiceLayer:
    store: SessionStore

    def create_session(
        self,
        *,
        partner_id: str,
        external_user_id: str,
        origin: str,
        channel: str = "iframe",
    ) -> dict[str, Any]:
        session_id = secrets.token_urlsafe(18)
        status = {
            "stage": "intake",
            "needs_law": False,
            "pipeline": None,
            "offers_ready": False,
            "selected_banks": [],
            "manager_requested": False,
        }
        context = {
            "origin": origin,
            "intake": None,
            "law": None,
            "offers": [],
            "documents": [],
            "manager": None,
        }
        self.store.put_session(
            session_id=session_id,
            partner_id=partner_id,
            external_user_id=external_user_id,
            channel=channel,
            stage="intake",
            status=status,
            context=context,
        )
        self.store.append_lead_event(session_id=session_id, event_type="session_created", payload={"origin": origin})
        return self._session_event(session_id)

    def intake_id(self, *, session_id: str, purchase_id: str) -> dict[str, Any]:
        ses = self._must_session(session_id)
        ses["context"]["intake"] = {"type": "id", "value": purchase_id}
        ses["stage"] = "pipeline"
        ses["status"]["stage"] = "pipeline"
        self._save_session(ses)
        self.store.append_lead_event(session_id=session_id, event_type="intake_id", payload={"purchase_id": purchase_id})
        return self._session_event(session_id)

    def intake_file(self, *, session_id: str, filename: str, content_base64: str) -> dict[str, Any]:
        ses = self._must_session(session_id)
        digest = hashlib.sha256(base64.b64decode(content_base64.encode("utf-8"))).hexdigest()
        ses["context"]["intake"] = {"type": "file", "filename": filename, "sha256": digest}
        ses["stage"] = "pipeline"
        ses["status"]["stage"] = "pipeline"
        self._save_session(ses)
        self.store.append_file_audit(session_id=session_id, file_name=filename, file_type="contract", sha256=digest)
        self.store.append_lead_event(session_id=session_id, event_type="intake_file", payload={"filename": filename})
        return self._session_event(session_id)

    def start_pipeline(self, *, session_id: str) -> dict[str, Any]:
        ses = self._must_session(session_id)
        task_id = secrets.token_urlsafe(14)
        intake = ses["context"].get("intake") or {}
        needs_law = bool(intake.get("type") == "id" and str(intake.get("value", "")).startswith("223"))
        offers = _mock_offers()

        result = {"needs_law": needs_law, "offers": offers}
        self.store.put_pipeline_task(task_id=task_id, session_id=session_id, status="done", result=result)

        ses["status"]["pipeline"] = {"task_id": task_id, "status": "done"}
        ses["status"]["needs_law"] = needs_law
        ses["status"]["offers_ready"] = not needs_law
        ses["context"]["offers"] = offers
        ses["stage"] = "law" if needs_law else "offers"
        ses["status"]["stage"] = ses["stage"]
        self._save_session(ses)

        self.store.append_lead_event(session_id=session_id, event_type="pipeline_started", payload={"task_id": task_id})
        return {"task_id": task_id, "status": "done", "session_id": session_id}

    def get_task_status(self, *, task_id: str) -> dict[str, Any]:
        task = self.store.get_pipeline_task(task_id)
        if not task:
            raise ValueError("Task not found")
        return task

    def select_law(self, *, session_id: str, law: str) -> dict[str, Any]:
        ses = self._must_session(session_id)
        if law not in {"44", "223", "Коммерческий"}:
            raise ValueError("Unsupported law")
        ses["context"]["law"] = law
        ses["status"]["needs_law"] = False
        ses["status"]["offers_ready"] = True
        ses["stage"] = "offers"
        ses["status"]["stage"] = "offers"
        self._save_session(ses)
        self.store.append_lead_event(session_id=session_id, event_type="law_selected", payload={"law": law})
        return self._session_event(session_id)

    def get_offers(self, *, session_id: str) -> dict[str, Any]:
        ses = self._must_session(session_id)
        return {
            "session_id": session_id,
            "stage": ses["stage"],
            "offers": ses["context"].get("offers") or [],
            "selected_banks": ses["status"].get("selected_banks") or [],
        }

    def select_banks(self, *, session_id: str, bank_ids: list[str]) -> dict[str, Any]:
        ses = self._must_session(session_id)
        ses["status"]["selected_banks"] = sorted(set(bank_ids))
        ses["stage"] = "documents"
        ses["status"]["stage"] = "documents"
        self._save_session(ses)
        self.store.append_lead_event(session_id=session_id, event_type="banks_selected", payload={"bank_ids": bank_ids})
        return self._session_event(session_id)

    def upload_document(self, *, session_id: str, filename: str, content_base64: str) -> dict[str, Any]:
        ses = self._must_session(session_id)
        digest = hashlib.sha256(base64.b64decode(content_base64.encode("utf-8"))).hexdigest()
        docs = ses["context"].setdefault("documents", [])
        docs.append({"filename": filename, "sha256": digest})
        self._save_session(ses)
        self.store.append_file_audit(session_id=session_id, file_name=filename, file_type="document", sha256=digest)
        self.store.append_lead_event(session_id=session_id, event_type="document_uploaded", payload={"filename": filename})
        return self._session_event(session_id)

    def request_manager(self, *, session_id: str, mode: str, payload: dict[str, Any]) -> dict[str, Any]:
        ses = self._must_session(session_id)
        ses["context"]["manager"] = {"mode": mode, "payload": payload}
        ses["status"]["manager_requested"] = True
        ses["stage"] = "manager_contact"
        ses["status"]["stage"] = "manager_contact"
        self._save_session(ses)
        self.store.append_lead_event(session_id=session_id, event_type="manager_requested", payload={"mode": mode})
        return self._session_event(session_id)

    def get_status(self, *, session_id: str) -> dict[str, Any]:
        return self._session_event(session_id)

    def _session_event(self, session_id: str) -> dict[str, Any]:
        ses = self._must_session(session_id)
        return {
            "session_id": ses["session_id"],
            "stage": ses["stage"],
            "status": ses["status"],
            "context": ses["context"],
        }

    def _must_session(self, session_id: str) -> dict[str, Any]:
        ses = self.store.get_session(session_id)
        if not ses:
            raise ValueError("Session not found")
        return ses

    def _save_session(self, ses: dict[str, Any]) -> None:
        self.store.put_session(
            session_id=ses["session_id"],
            partner_id=ses["partner_id"],
            external_user_id=ses["external_user_id"],
            channel=ses["channel"],
            stage=ses["stage"],
            status=ses["status"],
            context=ses["context"],
        )


def _mock_offers() -> list[dict[str, Any]]:
    return [
        {"kind": "g1", "title": "Исполнение контракта", "amount": 5000000, "days": 365, "banks": [
            {"id": "tinkoff", "name": "Т-Банк", "rate": 2.7},
            {"id": "sovcom", "name": "Совкомбанк", "rate": 2.9},
            {"id": "gazprom", "name": "Газпромбанк", "rate": 3.2},
        ]},
    ]
