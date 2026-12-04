from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from database import connection

MAX_NAME_LEN = 80
MAX_PROMPT_LEN = 2000
MAX_SCRIPT_LEN = 20000
MAX_TOPIC_LEN = 300


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS faceless_channels (
                id             SERIAL PRIMARY KEY,
                org_id         INTEGER NOT NULL,
                user_id        INTEGER NOT NULL,
                name           TEXT NOT NULL,
                category       TEXT NOT NULL DEFAULT '',
                prompt         TEXT NOT NULL DEFAULT '',       -- what the person typed on the landing page
                reference_url  TEXT NOT NULL DEFAULT '',       -- optional "Reference" channel/link
                reference_note TEXT NOT NULL DEFAULT '',       -- what we learned from that link (title/description)
                script_text    TEXT NOT NULL DEFAULT '',       -- optional uploaded script (first episode narrates it)
                style_id       TEXT NOT NULL DEFAULT '',
                voice_model    TEXT NOT NULL DEFAULT '',
                voice_id       TEXT NOT NULL DEFAULT '',
                voice_label    TEXT NOT NULL DEFAULT '',
                aspect_ratio   TEXT NOT NULL DEFAULT '16:9',
                duration_secs  INTEGER NOT NULL DEFAULT 30,
                topics         TEXT NOT NULL DEFAULT '[]',     -- suggested episode topics (json list of str)
                created_at     TEXT NOT NULL,
                archived_at    TEXT
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_faceless_channels_org ON faceless_channels(org_id) "
                     "WHERE archived_at IS NULL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS faceless_episodes (
                id            SERIAL PRIMARY KEY,
                channel_id    INTEGER NOT NULL,
                org_id        INTEGER NOT NULL,
                user_id       INTEGER NOT NULL,
                topic         TEXT NOT NULL,
                style_id      TEXT NOT NULL DEFAULT '',
                voice_model   TEXT NOT NULL DEFAULT '',
                voice_id      TEXT NOT NULL DEFAULT '',
                aspect_ratio  TEXT NOT NULL DEFAULT '16:9',
                duration_secs INTEGER NOT NULL DEFAULT 30,
                from_upload   BOOLEAN NOT NULL DEFAULT FALSE,
                status        TEXT NOT NULL DEFAULT 'pending',  -- pending | completed | failed
                stage         TEXT NOT NULL DEFAULT 'queued',   -- queued|script|images|voice|assemble|done
                progress      INTEGER NOT NULL DEFAULT 0,       -- 0-100
                title         TEXT NOT NULL DEFAULT '',
                scenes        TEXT NOT NULL DEFAULT '[]',       -- [{narration, visual}]
                video_key     TEXT,
                poster_key    TEXT,
                video_secs    REAL,
                error         TEXT,
                created_at    TEXT NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_faceless_episodes_channel ON faceless_episodes(channel_id, id DESC)")
        conn.execute("ALTER TABLE faceless_channels ADD COLUMN IF NOT EXISTS resolution TEXT NOT NULL DEFAULT '720p'")
        conn.execute("ALTER TABLE faceless_episodes ADD COLUMN IF NOT EXISTS resolution TEXT NOT NULL DEFAULT '720p'")


_CH_COLS = ("id, org_id, user_id, name, category, prompt, reference_url, reference_note, script_text, style_id, "
            "voice_model, voice_id, voice_label, aspect_ratio, resolution, duration_secs, topics, created_at")


def _channel_out(row: dict) -> dict:
    d = dict(row)
    d["topics"] = json.loads(d.get("topics") or "[]")
    return d


def create_channel(*, org_id: int, user_id: int, name: str, category: str, prompt: str, reference_url: str,
                   reference_note: str, script_text: str, style_id: str, aspect_ratio: str,
                   duration_secs: int, topics: list[str], resolution: str = "720p") -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO faceless_channels (org_id, user_id, name, category, prompt, reference_url,
                    reference_note, script_text, style_id, aspect_ratio, resolution, duration_secs, topics, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_CH_COLS}""",
            (org_id, user_id, name, category, prompt, reference_url, reference_note, script_text, style_id,
             aspect_ratio, resolution, duration_secs, json.dumps(topics), _now())).fetchone()
        return _channel_out(row)


def list_channels(org_id: int) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            f"SELECT {_CH_COLS} FROM faceless_channels WHERE org_id = %s AND archived_at IS NULL ORDER BY id DESC",
            (org_id,)).fetchall()
    return [_channel_out(r) for r in rows]


def get_channel(org_id: int, channel_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(
            f"SELECT {_CH_COLS} FROM faceless_channels WHERE id = %s AND org_id = %s AND archived_at IS NULL",
            (channel_id, org_id)).fetchone()
    return _channel_out(row) if row else None


_CH_UPDATABLE = {"name": str, "style_id": str, "voice_model": str, "voice_id": str, "voice_label": str,
                 "aspect_ratio": str, "resolution": str, "duration_secs": int, "topics": list}


def update_channel(org_id: int, channel_id: int, **fields) -> Optional[dict]:
    sets, args = [], []
    for k, v in fields.items():
        if k not in _CH_UPDATABLE or v is None:
            continue
        sets.append(f"{k} = %s")
        args.append(json.dumps(v) if k == "topics" else v)
    if not sets:
        return get_channel(org_id, channel_id)
    with connection() as conn:
        row = conn.execute(
            f"UPDATE faceless_channels SET {', '.join(sets)} WHERE id = %s AND org_id = %s AND archived_at IS NULL "
            f"RETURNING {_CH_COLS}", (*args, channel_id, org_id)).fetchone()
    return _channel_out(row) if row else None


def delete_channel(org_id: int, channel_id: int, *, user_id: int, is_admin: bool) -> bool:
    with connection() as conn:
        row = conn.execute(
            "SELECT user_id FROM faceless_channels WHERE id = %s AND org_id = %s AND archived_at IS NULL",
            (channel_id, org_id)).fetchone()
        if not row or (row["user_id"] != user_id and not is_admin):
            return False
        conn.execute("UPDATE faceless_channels SET archived_at = %s WHERE id = %s", (_now(), channel_id))
    return True


_EP_COLS = ("id, channel_id, org_id, user_id, topic, style_id, voice_model, voice_id, aspect_ratio, resolution, duration_secs, "
            "from_upload, status, stage, progress, title, scenes, video_key, poster_key, video_secs, error, created_at")


def _episode_out(row: dict) -> dict:
    d = dict(row)
    d["scenes"] = json.loads(d.get("scenes") or "[]")
    return d


def create_episode(*, channel_id: int, org_id: int, user_id: int, topic: str, style_id: str, voice_model: str,
                   voice_id: str, aspect_ratio: str, duration_secs: int, from_upload: bool,
                   resolution: str = "720p") -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO faceless_episodes (channel_id, org_id, user_id, topic, style_id, voice_model, voice_id,
                    aspect_ratio, resolution, duration_secs, from_upload, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_EP_COLS}""",
            (channel_id, org_id, user_id, topic, style_id, voice_model, voice_id, aspect_ratio, resolution, duration_secs,
             from_upload, _now())).fetchone()
        return _episode_out(row)


_EP_UPDATABLE = {"status", "stage", "progress", "title", "scenes", "video_key", "poster_key", "video_secs", "error"}


def update_episode(ep_id: int, **fields) -> None:
    sets, args = [], []
    for k, v in fields.items():
        if k not in _EP_UPDATABLE:
            continue
        sets.append(f"{k} = %s")
        args.append(json.dumps(v) if k == "scenes" else v)
    if not sets:
        return
    with connection() as conn:
        conn.execute(f"UPDATE faceless_episodes SET {', '.join(sets)} WHERE id = %s", (*args, ep_id))


def list_episodes(org_id: int, channel_id: int, limit: int = 50) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            f"SELECT {_EP_COLS} FROM faceless_episodes WHERE org_id = %s AND channel_id = %s "
            f"ORDER BY id DESC LIMIT %s", (org_id, channel_id, limit)).fetchall()
    return [_episode_out(r) for r in rows]


def get_episode(org_id: int, ep_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_EP_COLS} FROM faceless_episodes WHERE id = %s AND org_id = %s",
                           (ep_id, org_id)).fetchone()
    return _episode_out(row) if row else None


def count_episodes_by_channel(org_id: int) -> dict[int, int]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT channel_id, COUNT(*) AS n FROM faceless_episodes WHERE org_id = %s GROUP BY channel_id",
            (org_id,)).fetchall()
    return {r["channel_id"]: r["n"] for r in rows}


def latest_poster_by_channel(org_id: int) -> dict[int, str]:
    with connection() as conn:
        rows = conn.execute(
            """SELECT channel_id, poster_key, MAX(id) FROM faceless_episodes
               WHERE org_id = %s AND poster_key IS NOT NULL GROUP BY channel_id""",
            (org_id,)).fetchall()
    return {r["channel_id"]: r["poster_key"] for r in rows}


def count_pending(org_id: int) -> int:
    with connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM faceless_episodes WHERE org_id = %s AND status = 'pending'",
                           (org_id,)).fetchone()
    return int(row["n"])


def owns_key(org_id: int, key: str) -> bool:
    with connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM faceless_episodes WHERE org_id = %s AND (video_key = %s OR poster_key = %s) LIMIT 1",
            (org_id, key, key)).fetchone()
    return row is not None
