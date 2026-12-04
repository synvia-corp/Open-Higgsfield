from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from database import connection

MAX_PRODUCT_IMAGES = 5
MAX_NAME_LEN = 80
MAX_BRAND_LEN = 60
MAX_DESCRIPTION_LEN = 1000
MAX_LINK_LEN = 500


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ads_products (
                id           SERIAL PRIMARY KEY,
                org_id       INTEGER NOT NULL,
                user_id      INTEGER NOT NULL,
                brand        TEXT NOT NULL DEFAULT '',
                name         TEXT NOT NULL,
                description  TEXT NOT NULL DEFAULT '',
                link         TEXT NOT NULL DEFAULT '',
                image_keys   TEXT NOT NULL DEFAULT '[]',   -- ordered durable R2 keys, primary first
                created_at   TEXT NOT NULL,
                archived_at  TEXT
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ads_products_org ON ads_products(org_id) "
                     "WHERE archived_at IS NULL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ads_avatars (
                id           SERIAL PRIMARY KEY,
                org_id       INTEGER NOT NULL,
                user_id      INTEGER NOT NULL,
                name         TEXT NOT NULL,
                image_key    TEXT NOT NULL,                 -- the avatar's single reference photo
                source       TEXT NOT NULL DEFAULT 'upload', -- 'upload' | 'generated'
                prompt       TEXT NOT NULL DEFAULT '',       -- generated avatars: the text prompt
                pinned       BOOLEAN NOT NULL DEFAULT FALSE,
                created_at   TEXT NOT NULL,
                archived_at  TEXT
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ads_avatars_org ON ads_avatars(org_id) "
                     "WHERE archived_at IS NULL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ads_generations (
                id           SERIAL PRIMARY KEY,
                org_id       INTEGER NOT NULL,
                user_id      INTEGER NOT NULL,
                style_id     TEXT NOT NULL DEFAULT '',
                kind         TEXT NOT NULL,                  -- 'image' | 'video'
                brief        TEXT NOT NULL DEFAULT '',       -- what the person typed
                prompt       TEXT NOT NULL DEFAULT '',       -- the final prompt sent to the model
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
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ads_generations_org ON ads_generations(org_id, id DESC)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ads_user_styles (
                id          SERIAL PRIMARY KEY,
                org_id      INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                label       TEXT NOT NULL,
                kind        TEXT NOT NULL,               -- 'image' | 'video'
                blurb       TEXT NOT NULL DEFAULT '',
                direction   TEXT NOT NULL,               -- the style text handed to the prompt writer
                created_at  TEXT NOT NULL,
                archived_at TEXT
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ads_user_styles_org ON ads_user_styles(org_id) WHERE archived_at IS NULL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ads_prompt_cache (
                key         TEXT PRIMARY KEY,        -- sha256 of every input that shapes the written prompt
                prompt      TEXT NOT NULL,
                model       TEXT NOT NULL DEFAULT '',
                created_at  TEXT NOT NULL
            )""")


def _product_out(row: dict) -> dict:
    d = dict(row)
    d["image_keys"] = json.loads(d.get("image_keys") or "[]")
    return d


def create_product(*, org_id: int, user_id: int, brand: str, name: str, description: str,
                   link: str, image_keys: list[str]) -> dict:
    with connection() as conn:
        row = conn.execute(
            """INSERT INTO ads_products (org_id, user_id, brand, name, description, link, image_keys, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id, org_id, user_id, brand, name, description, link, image_keys, created_at""",
            (org_id, user_id, brand, name, description, link, json.dumps(image_keys), _now())).fetchone()
        return _product_out(row)


def list_products(org_id: int) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            """SELECT id, org_id, user_id, brand, name, description, link, image_keys, created_at
               FROM ads_products WHERE org_id = %s AND archived_at IS NULL ORDER BY id DESC""",
            (org_id,)).fetchall()
    return [_product_out(r) for r in rows]


def get_product(org_id: int, product_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(
            """SELECT id, org_id, user_id, brand, name, description, link, image_keys, created_at
               FROM ads_products WHERE id = %s AND org_id = %s AND archived_at IS NULL""",
            (product_id, org_id)).fetchone()
    return _product_out(row) if row else None


def delete_product(org_id: int, product_id: int, *, user_id: int, is_admin: bool) -> bool:
    with connection() as conn:
        row = conn.execute(
            "SELECT user_id FROM ads_products WHERE id = %s AND org_id = %s AND archived_at IS NULL",
            (product_id, org_id)).fetchone()
        if not row or (row["user_id"] != user_id and not is_admin):
            return False
        conn.execute("UPDATE ads_products SET archived_at = %s WHERE id = %s", (_now(), product_id))
    return True


_AVATAR_COLS = "id, org_id, user_id, name, image_key, source, prompt, pinned, created_at"


def create_avatar(*, org_id: int, user_id: int, name: str, image_key: str, source: str,
                  prompt: str = "") -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO ads_avatars (org_id, user_id, name, image_key, source, prompt, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {_AVATAR_COLS}""",
            (org_id, user_id, name, image_key, source, prompt, _now())).fetchone()
        return dict(row)


def list_avatars(org_id: int) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            f"SELECT {_AVATAR_COLS} FROM ads_avatars WHERE org_id = %s AND archived_at IS NULL "
            "ORDER BY pinned DESC, id DESC", (org_id,)).fetchall()
    return [dict(r) for r in rows]


def get_avatar(org_id: int, avatar_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(
            f"SELECT {_AVATAR_COLS} FROM ads_avatars WHERE id = %s AND org_id = %s AND archived_at IS NULL",
            (avatar_id, org_id)).fetchone()
    return dict(row) if row else None


def set_avatar_pinned(org_id: int, avatar_id: int, pinned: bool) -> bool:
    with connection() as conn:
        cur = conn.execute("UPDATE ads_avatars SET pinned = %s WHERE id = %s AND org_id = %s AND archived_at IS NULL",
                           (pinned, avatar_id, org_id))
        return cur.rowcount > 0


def delete_avatar(org_id: int, avatar_id: int, *, user_id: int, is_admin: bool) -> bool:
    with connection() as conn:
        row = conn.execute(
            "SELECT user_id FROM ads_avatars WHERE id = %s AND org_id = %s AND archived_at IS NULL",
            (avatar_id, org_id)).fetchone()
        if not row or (row["user_id"] != user_id and not is_admin):
            return False
        conn.execute("UPDATE ads_avatars SET archived_at = %s WHERE id = %s", (_now(), avatar_id))
    return True


_GEN_COLS = ("id, org_id, user_id, style_id, kind, brief, prompt, model, product_id, avatar_id, aspect_ratio, "
             "video_id, status, media_urls, error, created_at")


def _gen_out(row: dict) -> dict:
    d = dict(row)
    d["media_urls"] = json.loads(d.get("media_urls") or "[]")
    return d


def create_generation(*, org_id: int, user_id: int, style_id: str, kind: str, brief: str, prompt: str,
                      model: str, product_id: Optional[int], avatar_id: Optional[int],
                      aspect_ratio: str) -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO ads_generations (org_id, user_id, style_id, kind, brief, prompt, model, product_id,
                                             avatar_id, aspect_ratio, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_GEN_COLS}""",
            (org_id, user_id, style_id, kind, brief, prompt, model, product_id, avatar_id, aspect_ratio,
             _now())).fetchone()
        return _gen_out(row)


def update_generation(gen_id: int, *, status: Optional[str] = None, video_id: Optional[str] = None,
                      media_urls: Optional[list[str]] = None, error: Optional[str] = None,
                      prompt: Optional[str] = None) -> None:
    sets, args = [], []
    if prompt is not None:
        sets.append("prompt = %s"); args.append(prompt)
    if status is not None:
        sets.append("status = %s"); args.append(status)
    if video_id is not None:
        sets.append("video_id = %s"); args.append(video_id)
    if media_urls is not None:
        sets.append("media_urls = %s"); args.append(json.dumps(media_urls))
    if error is not None:
        sets.append("error = %s"); args.append(error)
    if not sets:
        return
    with connection() as conn:
        conn.execute(f"UPDATE ads_generations SET {', '.join(sets)} WHERE id = %s", (*args, gen_id))


def list_generations(org_id: int, limit: int = 30, offset: int = 0) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            f"SELECT {_GEN_COLS} FROM ads_generations WHERE org_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
            (org_id, limit, offset)).fetchall()
    return [_gen_out(r) for r in rows]


def get_generation(org_id: int, gen_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_GEN_COLS} FROM ads_generations WHERE id = %s AND org_id = %s",
                           (gen_id, org_id)).fetchone()
    return _gen_out(row) if row else None


def get_cached_prompt(key: str) -> Optional[str]:
    with connection() as conn:
        row = conn.execute("SELECT prompt FROM ads_prompt_cache WHERE key = %s", (key,)).fetchone()
    return row["prompt"] if row else None


def put_cached_prompt(key: str, prompt: str, model: str) -> None:
    with connection() as conn:
        conn.execute("INSERT INTO ads_prompt_cache (key, prompt, model, created_at) VALUES (%s, %s, %s, %s) "
                     "ON CONFLICT (key) DO NOTHING", (key, prompt, model, _now()))


MAX_USER_STYLES = 50
MAX_STYLE_LABEL_LEN = 40
MIN_STYLE_DIRECTION_LEN = 20
MAX_STYLE_DIRECTION_LEN = 2500
_STYLE_COLS = "id, org_id, user_id, label, kind, blurb, direction, created_at"


def list_user_styles(org_id: int) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(f"SELECT {_STYLE_COLS} FROM ads_user_styles WHERE org_id = %s AND archived_at IS NULL "
                            "ORDER BY id DESC", (org_id,)).fetchall()
    return [dict(r) for r in rows]


def get_user_style(org_id: int, style_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_STYLE_COLS} FROM ads_user_styles WHERE id = %s AND org_id = %s AND archived_at IS NULL",
                           (style_id, org_id)).fetchone()
    return dict(row) if row else None


def create_user_style(*, org_id: int, user_id: int, label: str, kind: str, blurb: str, direction: str) -> dict:
    with connection() as conn:
        row = conn.execute(
            f"""INSERT INTO ads_user_styles (org_id, user_id, label, kind, blurb, direction, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {_STYLE_COLS}""",
            (org_id, user_id, label, kind, blurb, direction, _now())).fetchone()
        return dict(row)


def update_user_style(org_id: int, style_id: int, *, user_id: int, is_admin: bool, label: str, kind: str,
                      blurb: str, direction: str) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute("SELECT user_id FROM ads_user_styles WHERE id = %s AND org_id = %s AND archived_at IS NULL",
                           (style_id, org_id)).fetchone()
        if not row or (row["user_id"] != user_id and not is_admin):
            return None
        out = conn.execute(f"UPDATE ads_user_styles SET label = %s, kind = %s, blurb = %s, direction = %s WHERE id = %s "
                           f"RETURNING {_STYLE_COLS}", (label, kind, blurb, direction, style_id)).fetchone()
        return dict(out)


def delete_user_style(org_id: int, style_id: int, *, user_id: int, is_admin: bool) -> bool:
    with connection() as conn:
        row = conn.execute("SELECT user_id FROM ads_user_styles WHERE id = %s AND org_id = %s AND archived_at IS NULL",
                           (style_id, org_id)).fetchone()
        if not row or (row["user_id"] != user_id and not is_admin):
            return False
        conn.execute("UPDATE ads_user_styles SET archived_at = %s WHERE id = %s", (_now(), style_id))
    return True
