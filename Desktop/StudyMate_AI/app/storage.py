from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from app.config import settings


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(settings.app_db_path, timeout=30)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                state_json TEXT NOT NULL,
                email_status TEXT NOT NULL DEFAULT 'not_sent',
                email_message_id TEXT,
                recipient TEXT,
                email_subject TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT,
                event_type TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def create_request(
    request_id: str,
    thread_id: str,
    topic: str,
    state: dict[str, Any],
    recipient: str | None,
    email_subject: str,
) -> None:
    stamp = now_iso()
    with connect() as conn:
        conn.execute(
            """INSERT INTO requests
               (id, thread_id, topic, status, created_at, updated_at, state_json,
                email_status, recipient, email_subject)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'not_sent', ?, ?)""",
            (
                request_id,
                thread_id,
                topic,
                state.get("status", "pending_approval"),
                stamp,
                stamp,
                _dump(state),
                recipient,
                email_subject,
            ),
        )
        conn.commit()
    add_event(request_id, "generation_completed", {"status": state.get("status")})


def update_request_state(
    request_id: str,
    state: dict[str, Any],
    status: str | None = None,
) -> None:
    with connect() as conn:
        row = conn.execute("SELECT status FROM requests WHERE id = ?", (request_id,)).fetchone()
        if row is None:
            raise KeyError(f"Unknown request_id: {request_id}")
        next_status = status or state.get("status") or row["status"]
        conn.execute(
            "UPDATE requests SET state_json = ?, status = ?, updated_at = ? WHERE id = ?",
            (_dump(state), next_status, now_iso(), request_id),
        )
        conn.commit()


def update_email_status(
    request_id: str,
    email_status: str,
    message_id: str | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            """UPDATE requests SET email_status = ?, email_message_id = ?, updated_at = ?
               WHERE id = ?""",
            (email_status, message_id, now_iso(), request_id),
        )
        conn.commit()
    add_event(request_id, f"email_{email_status}", {"message_id": message_id})


def get_request(request_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["state"] = json.loads(result.pop("state_json"))
    return result


def list_requests(status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM requests WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM requests ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["state"] = json.loads(item.pop("state_json"))
        result.append(item)
    return result


def add_event(request_id: str | None, event_type: str, details: dict[str, Any]) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO events (request_id, event_type, details_json, created_at) VALUES (?, ?, ?, ?)",
            (request_id, event_type, _dump(details), now_iso()),
        )
        conn.commit()


def list_events(request_id: str, limit: int = 100) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE request_id = ? ORDER BY id DESC LIMIT ?",
            (request_id, limit),
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["details"] = json.loads(item.pop("details_json"))
        result.append(item)
    return result
