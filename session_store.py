from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass
class SessionStore:
    db_path: Path

    def __post_init__(self) -> None:
        self.db_path = Path(self.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def _init_db(self) -> None:
        with self.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS partners (
                    partner_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    secret TEXT NOT NULL,
                    embed_key TEXT NOT NULL,
                    allowed_origins TEXT NOT NULL,
                    scopes TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    partner_id TEXT NOT NULL,
                    external_user_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    status_json TEXT NOT NULL,
                    context_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS used_nonces (
                    nonce TEXT PRIMARY KEY,
                    used_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pipeline_tasks (
                    task_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS lead_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS file_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    sha256 TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )
            cols = {r["name"] for r in con.execute("PRAGMA table_info(partners)").fetchall()}
            if "embed_key" not in cols:
                con.execute(
                    "ALTER TABLE partners ADD COLUMN embed_key TEXT NOT NULL DEFAULT ''"
                )

    def put_partner(
        self,
        *,
        partner_id: str,
        name: str,
        secret: str,
        embed_key: str,
        allowed_origins: Iterable[str],
        scopes: Iterable[str],
    ) -> None:
        now = _utcnow_iso()
        with self.connect() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO partners(partner_id, name, secret, embed_key, allowed_origins, scopes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    partner_id,
                    name,
                    secret,
                    embed_key,
                    json.dumps(sorted(set(allowed_origins)), ensure_ascii=False),
                    json.dumps(sorted(set(scopes)), ensure_ascii=False),
                    now,
                ),
            )

    def get_partner(self, partner_id: str) -> dict[str, Any] | None:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM partners WHERE partner_id = ?", (partner_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "partner_id": row["partner_id"],
            "name": row["name"],
            "secret": row["secret"],
            "embed_key": row["embed_key"],
            "allowed_origins": json.loads(row["allowed_origins"]),
            "scopes": json.loads(row["scopes"]),
            "created_at": row["created_at"],
        }

    def get_partner_by_embed_key(self, embed_key: str) -> dict[str, Any] | None:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM partners WHERE embed_key = ?",
                (embed_key,),
            ).fetchone()
        if not row:
            return None
        return {
            "partner_id": row["partner_id"],
            "name": row["name"],
            "secret": row["secret"],
            "embed_key": row["embed_key"],
            "allowed_origins": json.loads(row["allowed_origins"]),
            "scopes": json.loads(row["scopes"]),
            "created_at": row["created_at"],
        }

    def put_session(
        self,
        *,
        session_id: str,
        partner_id: str,
        external_user_id: str,
        channel: str,
        stage: str,
        status: dict[str, Any],
        context: dict[str, Any],
    ) -> None:
        now = _utcnow_iso()
        with self.connect() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO sessions(
                    session_id, partner_id, external_user_id, channel, stage,
                    status_json, context_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT created_at FROM sessions WHERE session_id=?), ?), ?)
                """,
                (
                    session_id,
                    partner_id,
                    external_user_id,
                    channel,
                    stage,
                    json.dumps(status, ensure_ascii=False),
                    json.dumps(context, ensure_ascii=False),
                    session_id,
                    now,
                    now,
                ),
            )

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "session_id": row["session_id"],
            "partner_id": row["partner_id"],
            "external_user_id": row["external_user_id"],
            "channel": row["channel"],
            "stage": row["stage"],
            "status": json.loads(row["status_json"]),
            "context": json.loads(row["context_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def put_pipeline_task(
        self,
        *,
        task_id: str,
        session_id: str,
        status: str,
        result: dict[str, Any] | None,
    ) -> None:
        now = _utcnow_iso()
        with self.connect() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO pipeline_tasks(task_id, session_id, status, result_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, COALESCE((SELECT created_at FROM pipeline_tasks WHERE task_id = ?), ?), ?)
                """,
                (task_id, session_id, status, json.dumps(result or {}, ensure_ascii=False), task_id, now, now),
            )

    def get_pipeline_task(self, task_id: str) -> dict[str, Any] | None:
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM pipeline_tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "task_id": row["task_id"],
            "session_id": row["session_id"],
            "status": row["status"],
            "result": json.loads(row["result_json"] or "{}"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def append_lead_event(self, *, session_id: str, event_type: str, payload: dict[str, Any]) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO lead_events(session_id, event_type, payload_json, created_at) VALUES (?, ?, ?, ?)",
                (session_id, event_type, json.dumps(payload, ensure_ascii=False), _utcnow_iso()),
            )

    def append_file_audit(
        self,
        *,
        session_id: str,
        file_name: str,
        file_type: str,
        sha256: str | None,
    ) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO file_audit(session_id, file_name, file_type, sha256, created_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, file_name, file_type, sha256, _utcnow_iso()),
            )

    def use_nonce(self, nonce: str, ttl_minutes: int = 15) -> bool:
        now = datetime.now(timezone.utc)
        exp = now + timedelta(minutes=ttl_minutes)
        with self.connect() as con:
            exists = con.execute("SELECT nonce FROM used_nonces WHERE nonce = ?", (nonce,)).fetchone()
            if exists:
                return False
            con.execute(
                "INSERT INTO used_nonces(nonce, used_at, expires_at) VALUES (?, ?, ?)",
                (nonce, now.isoformat(), exp.isoformat()),
            )
            con.execute("DELETE FROM used_nonces WHERE expires_at < ?", (now.isoformat(),))
        return True


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
