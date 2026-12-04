from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from database import connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_sessions (
                id          SERIAL PRIMARY KEY,
                user_id     INTEGER NOT NULL,
                skill_id    TEXT NOT NULL,
                title       TEXT,
                created_at  TEXT NOT NULL,
                archived_at TEXT
            )""")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_agent_sessions_user ON agent_sessions(user_id) "
            "WHERE archived_at IS NULL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_messages (
                id           SERIAL PRIMARY KEY,
                session_id   INTEGER NOT NULL REFERENCES agent_sessions(id),
                role         TEXT NOT NULL,     -- 'user' | 'assistant' | 'tool'
                content      TEXT,               -- text content; NULL for a tool-call-only assistant turn
                tool_calls   TEXT,                -- JSON array — set only on an assistant turn that calls tools
                tool_call_id TEXT,                 -- set only on role='tool' — matches tool_calls[].id
                tool_name    TEXT,                  -- set only on role='tool'
                media        TEXT,                   -- JSON array of {type, url} for the UI to render inline
                created_at   TEXT NOT NULL
            )""")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_agent_messages_session ON agent_messages(session_id, id)")


def create_session(*, user_id: int, skill_id: str, title: Optional[str] = None) -> dict:
    with connection() as conn:
        row = conn.execute(
            """INSERT INTO agent_sessions (user_id, skill_id, title, created_at)
               VALUES (%s, %s, %s, %s)
               RETURNING id, user_id, skill_id, title, created_at""",
            (user_id, skill_id, title, _now())).fetchone()
        return dict(row)


def get_session(session_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(
            "SELECT id, user_id, skill_id, title, created_at FROM agent_sessions "
            "WHERE id = %s AND archived_at IS NULL", (session_id,)).fetchone()
        return dict(row) if row else None


def list_sessions(user_id: int, limit: int = 30) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT id, user_id, skill_id, title, created_at FROM agent_sessions "
            "WHERE user_id = %s AND archived_at IS NULL ORDER BY id DESC LIMIT %s",
            (user_id, limit)).fetchall()
        return [dict(r) for r in rows]


def set_title(session_id: int, title: str) -> None:
    with connection() as conn:
        conn.execute("UPDATE agent_sessions SET title = %s WHERE id = %s", (title, session_id))


def append_message(session_id: int, role: str, content: Optional[str], *,
                    tool_calls: Optional[str] = None, tool_call_id: Optional[str] = None,
                    tool_name: Optional[str] = None, media: Optional[str] = None) -> dict:
    with connection() as conn:
        row = conn.execute(
            """INSERT INTO agent_messages
               (session_id, role, content, tool_calls, tool_call_id, tool_name, media, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id, session_id, role, content, tool_calls, tool_call_id, tool_name, media,
                         created_at""",
            (session_id, role, content, tool_calls, tool_call_id, tool_name, media, _now())).fetchone()
        return dict(row)


def list_messages(session_id: int) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT id, session_id, role, content, tool_calls, tool_call_id, tool_name, media, "
            "created_at FROM agent_messages WHERE session_id = %s ORDER BY id ASC",
            (session_id,)).fetchall()
        return [dict(r) for r in rows]


def messages_for_client(session_id: int) -> list[dict]:
    out = []
    for m in list_messages(session_id):
        media = json.loads(m["media"]) if m.get("media") else []
        if m["role"] == "tool" and not media:
            continue
        out.append({"role": m["role"], "content": m.get("content") or "", "media": media,
                    "tool_name": m.get("tool_name")})
    return out
