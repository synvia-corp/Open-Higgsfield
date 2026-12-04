from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from database import connection

_COLS = ("id, org_id, user_id, batch_id, style_id, kind, brief, prompt, model, product_id, avatar_id, "
         "aspect_ratio, video_id, status, media_urls, error, created_at")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS marketing_generations (
                id           SERIAL PRIMARY KEY,
                org_id       INTEGER NOT NULL,
                user_id      INTEGER NOT NULL,
                batch_id     TEXT NOT NULL DEFAULT '',
                style_id     TEXT NOT NULL DEFAULT '',
                kind         TEXT NOT NULL,                  -- 'image' | 'video'
                brief        TEXT NOT NULL DEFAULT '',
                prompt       TEXT NOT NULL DEFAULT '',       -- final prompt sent to the model
                model        TEXT NOT NULL DEFAULT '',
                product_id   INTEGER,
                avatar_id    INTEGER,
                aspect_ratio TEXT NOT NULL DEFAULT '',
                video_id     TEXT,                           -- async video job id (kind='video')
                status       TEXT NOT NULL DEFAULT 'pending',-- pending | completed | failed
                media_urls   TEXT NOT NULL DEFAULT '[]',
                error        TEXT,
                created_at   TEXT NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_marketing_generations_org "
                     "ON marketing_generations(org_id, id DESC)")


def _out(row: dict) -> dict:
    d = dict(row)
    d["media_urls"] = json.loads(d.get("media_urls") or "[]")
    return d


def create_generation(*, org_id: int, user_id: int, batch_id: str, style_id: str, kind: str, brief: str,
                      model: str, product_id: Optional[int], avatar_id: Optional[int],
                      aspect_ratio: str) -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO marketing_generations (org_id, user_id, batch_id, style_id, kind, brief, model,
                                                   product_id, avatar_id, aspect_ratio, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_COLS}""",
            (org_id, user_id, batch_id, style_id, kind, brief, model, product_id, avatar_id, aspect_ratio,
             _now())).fetchone()
        return _out(row)


def update_generation(gen_id: int, *, status: Optional[str] = None, video_id: Optional[str] = None,
                      media_urls: Optional[list[str]] = None, error: Optional[str] = None,
                      prompt: Optional[str] = None) -> None:
    sets, args = [], []
    if status is not None:
        sets.append("status = %s"); args.append(status)
    if video_id is not None:
        sets.append("video_id = %s"); args.append(video_id)
    if media_urls is not None:
        sets.append("media_urls = %s"); args.append(json.dumps(media_urls))
    if error is not None:
        sets.append("error = %s"); args.append(error)
    if prompt is not None:
        sets.append("prompt = %s"); args.append(prompt)
    if not sets:
        return
    with connection() as conn:
        conn.execute(f"UPDATE marketing_generations SET {', '.join(sets)} WHERE id = %s", (*args, gen_id))


def list_generations(org_id: int, limit: int = 40, offset: int = 0) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLS} FROM marketing_generations WHERE org_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
            (org_id, limit, offset)).fetchall()
    return [_out(r) for r in rows]


def get_generation(org_id: int, gen_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_COLS} FROM marketing_generations WHERE id = %s AND org_id = %s",
                           (gen_id, org_id)).fetchone()
    return _out(row) if row else None


def delete_generation(org_id: int, gen_id: int) -> bool:
    with connection() as conn:
        cur = conn.execute("DELETE FROM marketing_generations WHERE id = %s AND org_id = %s", (gen_id, org_id))
        return cur.rowcount > 0
