from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from database import connection

MAX_TITLE_LEN = 80
MAX_DESC_LEN = 280
MAX_TAGS = 5

_GEN_COLS = ("id, org_id, user_id, use_case, preset_ref, preset_title, reference_key, character_key, voice_mode, "
             "voice_ref, source_key, script, prompt, model, aspect_ratio, duration, video_id, status, media_urls, "
             "error, created_at")
_PRESET_COLS = ("id, org_id, user_id, creator_name, official, title, description, tags, aspect_ratio, video_url, "
                "reference_key, character_key, prompt, script, views, likes, recreates, created_at")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shorts_uploads (
                id         SERIAL PRIMARY KEY,
                org_id     INTEGER NOT NULL,
                user_id    INTEGER NOT NULL,
                kind       TEXT NOT NULL,                 -- 'reference' | 'character' | 'voice' | 'source'
                key        TEXT NOT NULL,
                filename   TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_shorts_uploads_org ON shorts_uploads(org_id, kind, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_shorts_uploads_key ON shorts_uploads(key)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shorts_generations (
                id            SERIAL PRIMARY KEY,
                org_id        INTEGER NOT NULL,
                user_id       INTEGER NOT NULL,
                use_case      TEXT NOT NULL DEFAULT 'new',   -- 'new' | 'edit'
                preset_ref    TEXT NOT NULL DEFAULT '',      -- 'o:<slug>' (built-in) | '<id>' (community) | ''
                preset_title  TEXT NOT NULL DEFAULT '',
                reference_key TEXT NOT NULL DEFAULT '',
                character_key TEXT NOT NULL DEFAULT '',
                voice_mode    TEXT NOT NULL DEFAULT 'auto',  -- auto | preset | upload
                voice_ref     TEXT NOT NULL DEFAULT '',      -- TTS voice id or uploaded audio key
                source_key    TEXT NOT NULL DEFAULT '',      -- the person's own video (use_case='edit')
                script        TEXT NOT NULL DEFAULT '',
                prompt        TEXT NOT NULL DEFAULT '',      -- final prompt sent to the model
                model         TEXT NOT NULL DEFAULT '',
                aspect_ratio  TEXT NOT NULL DEFAULT '9:16',
                duration      INTEGER NOT NULL DEFAULT 0,
                video_id      TEXT,
                status        TEXT NOT NULL DEFAULT 'pending',   -- pending | completed | failed
                media_urls    TEXT NOT NULL DEFAULT '[]',
                error         TEXT,
                created_at    TEXT NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_shorts_generations_org ON shorts_generations(org_id, id DESC)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shorts_presets (
                id            SERIAL PRIMARY KEY,
                org_id        INTEGER NOT NULL,
                user_id       INTEGER NOT NULL,
                creator_name  TEXT NOT NULL DEFAULT '',
                official      BOOLEAN NOT NULL DEFAULT FALSE,   -- published by a platform admin
                title         TEXT NOT NULL,
                description   TEXT NOT NULL DEFAULT '',
                tags          TEXT NOT NULL DEFAULT '[]',
                aspect_ratio  TEXT NOT NULL DEFAULT '9:16',
                video_url     TEXT NOT NULL DEFAULT '',
                reference_key TEXT NOT NULL DEFAULT '',
                character_key TEXT NOT NULL DEFAULT '',
                prompt        TEXT NOT NULL DEFAULT '',
                script        TEXT NOT NULL DEFAULT '',
                views         INTEGER NOT NULL DEFAULT 0,
                likes         INTEGER NOT NULL DEFAULT 0,
                recreates     INTEGER NOT NULL DEFAULT 0,
                created_at    TEXT NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_shorts_presets_shelf ON shorts_presets(official, id DESC)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shorts_preset_likes (
                preset_id  INTEGER NOT NULL,
                user_id    INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (preset_id, user_id)
            )""")


def add_upload(*, org_id: int, user_id: int, kind: str, key: str, filename: str) -> dict:
    with connection() as conn:
        row = conn.execute(
            "INSERT INTO shorts_uploads (org_id, user_id, kind, key, filename, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id, kind, key, filename, created_at",
            (org_id, user_id, kind, key, filename[:120], _now())).fetchone()
        return dict(row)


def list_uploads(org_id: int, kind: str, limit: int = 40) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT id, kind, key, filename, created_at FROM shorts_uploads WHERE org_id = %s AND kind = %s "
            "ORDER BY id DESC LIMIT %s", (org_id, kind, limit)).fetchall()
    return [dict(r) for r in rows]


def org_owns_key(org_id: int, key: str) -> bool:
    with connection() as conn:
        row = conn.execute("SELECT 1 FROM shorts_uploads WHERE org_id = %s AND key = %s LIMIT 1",
                           (org_id, key)).fetchone()
    return row is not None


def preset_shares_key(key: str) -> bool:
    with connection() as conn:
        row = conn.execute("SELECT 1 FROM shorts_presets WHERE reference_key = %s OR character_key = %s LIMIT 1",
                           (key, key)).fetchone()
    return row is not None


def _gen_out(row: dict) -> dict:
    d = dict(row)
    d["media_urls"] = json.loads(d.get("media_urls") or "[]")
    return d


def create_generation(*, org_id: int, user_id: int, use_case: str, preset_ref: str, preset_title: str,
                      reference_key: str, character_key: str, voice_mode: str, voice_ref: str, source_key: str,
                      script: str, model: str, aspect_ratio: str, duration: int) -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO shorts_generations (org_id, user_id, use_case, preset_ref, preset_title, reference_key,
                    character_key, voice_mode, voice_ref, source_key, script, model, aspect_ratio, duration, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_GEN_COLS}""",
            (org_id, user_id, use_case, preset_ref, preset_title, reference_key, character_key, voice_mode,
             voice_ref, source_key, script, model, aspect_ratio, duration, _now())).fetchone()
        return _gen_out(row)


def update_generation(gen_id: int, *, status: Optional[str] = None, video_id: Optional[str] = None,
                      media_urls: Optional[list[str]] = None, error: Optional[str] = None,
                      prompt: Optional[str] = None, voice_ref: Optional[str] = None) -> None:
    sets, args = [], []
    for col, val in (("status", status), ("video_id", video_id), ("error", error), ("prompt", prompt),
                     ("voice_ref", voice_ref)):
        if val is not None:
            sets.append(f"{col} = %s"); args.append(val)
    if media_urls is not None:
        sets.append("media_urls = %s"); args.append(json.dumps(media_urls))
    if not sets:
        return
    with connection() as conn:
        conn.execute(f"UPDATE shorts_generations SET {', '.join(sets)} WHERE id = %s", (*args, gen_id))


def list_generations(org_id: int, limit: int = 40, offset: int = 0) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            f"SELECT {_GEN_COLS} FROM shorts_generations WHERE org_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
            (org_id, limit, offset)).fetchall()
    return [_gen_out(r) for r in rows]


def get_generation(org_id: int, gen_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_GEN_COLS} FROM shorts_generations WHERE id = %s AND org_id = %s",
                           (gen_id, org_id)).fetchone()
    return _gen_out(row) if row else None


def delete_generation(org_id: int, gen_id: int) -> bool:
    with connection() as conn:
        cur = conn.execute("DELETE FROM shorts_generations WHERE id = %s AND org_id = %s", (gen_id, org_id))
        return cur.rowcount > 0


def _preset_out(row: dict) -> dict:
    d = dict(row)
    d["tags"] = json.loads(d.get("tags") or "[]")
    return d


def create_preset(*, org_id: int, user_id: int, creator_name: str, official: bool, title: str, description: str,
                  tags: list[str], aspect_ratio: str, video_url: str, reference_key: str, character_key: str,
                  prompt: str, script: str) -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO shorts_presets (org_id, user_id, creator_name, official, title, description, tags,
                    aspect_ratio, video_url, reference_key, character_key, prompt, script, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_PRESET_COLS}""",
            (org_id, user_id, creator_name, official, title, description, json.dumps(tags), aspect_ratio, video_url,
             reference_key, character_key, prompt, script, _now())).fetchone()
        return _preset_out(row)


def list_presets(*, official: bool, limit: int = 60, offset: int = 0, user_id: Optional[int] = None) -> list[dict]:
    with connection() as conn:
        if user_id is not None:
            rows = conn.execute(
                f"SELECT {_PRESET_COLS} FROM shorts_presets WHERE user_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
                (user_id, limit, offset)).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {_PRESET_COLS} FROM shorts_presets WHERE official = %s "
                "ORDER BY (likes + recreates * 3 + views / 20) DESC, id DESC LIMIT %s OFFSET %s",
                (official, limit, offset)).fetchall()
    return [_preset_out(r) for r in rows]


def get_preset(preset_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_PRESET_COLS} FROM shorts_presets WHERE id = %s", (preset_id,)).fetchone()
    return _preset_out(row) if row else None


def delete_preset(preset_id: int) -> None:
    with connection() as conn:
        conn.execute("DELETE FROM shorts_preset_likes WHERE preset_id = %s", (preset_id,))
        conn.execute("DELETE FROM shorts_presets WHERE id = %s", (preset_id,))


def bump(preset_id: int, column: str) -> None:
    if column not in ("views", "recreates"):
        raise ValueError(column)
    with connection() as conn:
        conn.execute(f"UPDATE shorts_presets SET {column} = {column} + 1 WHERE id = %s", (preset_id,))


def liked_ids(user_id: int, preset_ids: list[int]) -> set[int]:
    if not preset_ids:
        return set()
    with connection() as conn:
        rows = conn.execute("SELECT preset_id FROM shorts_preset_likes WHERE user_id = %s AND preset_id = ANY(%s)",
                            (user_id, preset_ids)).fetchall()
    return {r["preset_id"] for r in rows}


def toggle_like(preset_id: int, user_id: int) -> Optional[tuple[bool, int]]:
    with connection() as conn:
        if not conn.execute("SELECT 1 FROM shorts_presets WHERE id = %s", (preset_id,)).fetchone():
            return None
        cur = conn.execute("DELETE FROM shorts_preset_likes WHERE preset_id = %s AND user_id = %s",
                           (preset_id, user_id))
        liked = cur.rowcount == 0
        if liked:
            conn.execute("INSERT INTO shorts_preset_likes (preset_id, user_id, created_at) VALUES (%s, %s, %s)",
                         (preset_id, user_id, _now()))
        row = conn.execute(
            "UPDATE shorts_presets SET likes = (SELECT COUNT(*) FROM shorts_preset_likes WHERE preset_id = %s) "
            "WHERE id = %s RETURNING likes", (preset_id, preset_id)).fetchone()
        return liked, int(row["likes"])
