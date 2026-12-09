"""Your library, kept on this computer: a SQLite index plus the files themselves."""

from __future__ import annotations

import contextvars
import json
import mimetypes
import os
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

import hosted

DATA = Path(os.environ.get("DATA_DIR") or Path(__file__).parent / "data").resolve()
FILES = DATA / "files"
FILE_NAME = re.compile(r"^[0-9a-f]{32}\.[a-z0-9]{2,5}$")
EXTENSIONS = {
    "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif", "image/avif": "avif",
    "image/heic": "heic", "image/heif": "heif", "video/mp4": "mp4", "video/webm": "webm", "video/quicktime": "mov",
    "audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "audio/mp4": "m4a", "audio/aac": "aac",
    "audio/ogg": "ogg", "audio/flac": "flac", "audio/webm": "weba",
}
TYPES = {ext: kind for kind, ext in EXTENSIONS.items()}

_lock = threading.Lock()

# Hosted for several people (see hosted.py): whose library this request works with, and what to set up for a new one
tenant: contextvars.ContextVar[str] = contextvars.ContextVar("library_tenant", default="")
tenant_hooks: list[Callable[[], None]] = []
_known_tenants: set[str] = set()


def data_dir() -> Path:
    """Where the current library's databases are: the data folder itself, or a visitor's own folder when hosted."""
    if not hosted.HOSTED:
        return DATA
    return DATA / "tenants" / (tenant.get() or hosted.NO_KEY)


def ensure_tenant(name: str) -> None:
    """Create a visitor's library the first time this process sees them."""
    if not hosted.HOSTED or name in _known_tenants:
        return
    token = tenant.set(name)
    try:
        data_dir().mkdir(parents=True, exist_ok=True)
        _create_tables()
        for hook in tenant_hooks:
            hook()
    finally:
        tenant.reset(token)
    _known_tenants.add(name)


def used_bytes() -> int:
    """What the current library's files take up."""
    names: set[str] = set()
    with _db() as conn:
        for row in conn.execute("SELECT media FROM creations"):
            names.update(str(u).rsplit("/", 1)[-1] for u in json.loads(row["media"] or "[]"))
        names.update(r["file"] for r in conn.execute("SELECT file FROM uploads"))
        names.update(r["sample"] for r in conn.execute("SELECT sample FROM voices"))
    total = 0
    for name in names:
        path = file_path(name)
        total += path.stat().st_size if path else 0
    return total


class LibraryError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@contextmanager
def _db() -> Iterator[sqlite3.Connection]:
    with _lock:
        conn = sqlite3.connect(data_dir() / "library.db")
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()


def init() -> None:
    FILES.mkdir(parents=True, exist_ok=True)
    if not hosted.HOSTED:
        _create_tables()


def _create_tables() -> None:
    with _db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS creations (
                id TEXT PRIMARY KEY, ts TEXT NOT NULL, provider TEXT NOT NULL, mode TEXT NOT NULL, model TEXT NOT NULL,
                status INTEGER NOT NULL, running INTEGER NOT NULL DEFAULT 0, prompt TEXT NOT NULL DEFAULT '', error TEXT,
                params TEXT, tool TEXT NOT NULL DEFAULT '', job_id TEXT, media TEXT NOT NULL DEFAULT '[]');
            CREATE INDEX IF NOT EXISTS creations_job ON creations (job_id);
            CREATE TABLE IF NOT EXISTS uploads (
                id INTEGER PRIMARY KEY AUTOINCREMENT, file TEXT NOT NULL, media_type TEXT NOT NULL, filename TEXT,
                created_at TEXT NOT NULL, in_drive INTEGER NOT NULL DEFAULT 0, folder_id TEXT);
            CREATE TABLE IF NOT EXISTS folders (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, parent_id TEXT, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS voices (
                id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, name TEXT NOT NULL, voice TEXT NOT NULL,
                model TEXT NOT NULL, sample TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS workflows (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, steps TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        """)
        # an image request that was still open when the app stopped cannot be picked up again
        conn.execute("UPDATE creations SET running = 0, status = 500, error = 'Interrupted: the app was restarted.' "
                     "WHERE running = 1")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── files ────────────────────────────────────────────────────────────────────────────────
def save_file(content: bytes, content_type: str, fallback_ext: str = "bin") -> str:
    """Store the bytes under a new random name; returns the URL this app serves them at."""
    ext = EXTENSIONS.get(content_type.split(";")[0].strip().lower(), fallback_ext)
    if hosted.HOSTED and used_bytes() + len(content) > hosted.QUOTA_BYTES:
        raise LibraryError(413, f"Your storage is full ({hosted.QUOTA_BYTES // 2**20} MB). Delete some creations or "
                                "uploads to make room.")
    name = f"{uuid.uuid4().hex}.{ext}"
    partial = FILES / (name + ".part")
    partial.write_bytes(content)
    partial.replace(FILES / name)
    return f"/files/{name}"


def file_path(url_or_name: str) -> Optional[Path]:
    name = url_or_name.rsplit("/", 1)[-1]
    if not FILE_NAME.match(name):
        return None
    path = FILES / name
    return path if path.is_file() else None


def content_type_of(path: Path) -> str:
    ext = path.suffix.lstrip(".")
    return TYPES.get(ext) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


# ── creations ────────────────────────────────────────────────────────────────────────────
def add_creation(*, provider: str, mode: str, body: dict, params: Optional[dict], tool: str, running: bool = False,
                 job_id: Optional[str] = None, status: int = 200, error: Optional[str] = None) -> str:
    creation_id = "local_" + uuid.uuid4().hex
    with _db() as conn:
        conn.execute(
            "INSERT INTO creations (id, ts, provider, mode, model, status, running, prompt, error, params, tool, job_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (creation_id, now(), provider, mode, str(body.get("model") or ""), status, int(running),
             str(body.get("prompt") or ""), error, json.dumps(params) if params else None, tool, job_id))
    return creation_id


def finish_creation(creation_id: str, media: Optional[list[str]] = None, error: Optional[str] = None,
                    status: int = 500) -> None:
    with _db() as conn:
        if error:
            conn.execute("UPDATE creations SET running = 0, status = ?, error = ? WHERE id = ?",
                         (status, error, creation_id))
        else:
            conn.execute("UPDATE creations SET running = 0, status = 200, error = NULL, media = ? WHERE id = ?",
                         (json.dumps(media or []), creation_id))


def set_params(creation_id: str, params: dict) -> None:
    with _db() as conn:
        conn.execute("UPDATE creations SET params = ? WHERE id = ?", (json.dumps(params), creation_id))


def _creation(row: sqlite3.Row) -> dict:
    return {**dict(row), "media": json.loads(row["media"]), "params": json.loads(row["params"]) if row["params"] else None}


def creation_by_job(provider: str, job_id: str) -> Optional[dict]:
    with _db() as conn:
        row = conn.execute("SELECT * FROM creations WHERE provider = ? AND job_id = ?", (provider, job_id)).fetchone()
    return _creation(row) if row else None


def creation_by_id(ref: str) -> Optional[dict]:
    """A creation by its own id or by its job id."""
    with _db() as conn:
        row = conn.execute("SELECT * FROM creations WHERE id = ? OR job_id = ? LIMIT 1", (ref, ref)).fetchone()
    return _creation(row) if row else None


def pending_jobs() -> list[dict]:
    with _db() as conn:
        rows = conn.execute("SELECT * FROM creations WHERE job_id IS NOT NULL AND status < 400 AND media = '[]'").fetchall()
    return [_creation(r) for r in rows]


def running_ids() -> list[str]:
    with _db() as conn:
        return [r["id"] for r in conn.execute("SELECT id FROM creations WHERE running = 1")]


def list_creations(*, limit: int, offset: int, tool: str = "", kind: str = "", query: str = "",
                   modes: tuple = ("images", "video")) -> list[dict]:
    """Pictures and videos by default; audio has its own lists (`modes`)."""
    where, args = [f"mode IN ({','.join('?' * len(modes))})"], list(modes)
    if tool:
        where.append("tool = ?")
        args.append(tool)
    if kind:
        where.append("mode = ?")
        args.append("images" if kind == "image" else kind)
    for word in query.split():
        where.append("(prompt || ' ' || model) LIKE ? ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM creations WHERE {' AND '.join(where)} ORDER BY ts DESC LIMIT ? OFFSET ?",
                            (*args, limit, offset)).fetchall()
    return [_creation(r) for r in rows]


def count_creations(modes: tuple, query: str = "") -> int:
    where, args = [f"mode IN ({','.join('?' * len(modes))})", "running = 0", "status < 400"], list(modes)
    for word in query.split():
        where.append("(prompt || ' ' || model) LIKE ? ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM creations WHERE {' AND '.join(where)}", args).fetchone()[0]


def finished_creations(modes: tuple, *, limit: int, offset: int, query: str = "") -> list[dict]:
    where, args = [f"mode IN ({','.join('?' * len(modes))})", "running = 0", "status < 400"], list(modes)
    for word in query.split():
        where.append("(prompt || ' ' || model) LIKE ? ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM creations WHERE {' AND '.join(where)} ORDER BY ts DESC LIMIT ? OFFSET ?",
                            (*args, limit, offset)).fetchall()
    return [_creation(r) for r in rows]


def _like(word: str) -> str:
    return "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


# ── uploads and folders (My Drive) ───────────────────────────────────────────────────────
def add_upload(url: str, media_type: str, filename: Optional[str], in_drive: bool, folder_id: Optional[str]) -> None:
    with _db() as conn:
        if folder_id:
            _folder(conn, folder_id)
        conn.execute("INSERT INTO uploads (file, media_type, filename, created_at, in_drive, folder_id) VALUES (?,?,?,?,?,?)",
                     (url.rsplit("/", 1)[-1], media_type, filename, now(), int(in_drive), folder_id or None))


def list_uploads(*, limit: int, offset: int, drive: bool = False, folder: str = "", query: str = "") -> list[dict]:
    where, args = ["1 = 1"], []
    if drive or folder:
        where.append("in_drive = 1")
    if folder == "root":
        where.append("folder_id IS NULL")
    elif folder:
        where.append("folder_id = ?")
        args.append(folder)
    for word in query.split():
        where.append("filename LIKE ? ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM uploads WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ? OFFSET ?",
                            (*args, limit, offset)).fetchall()
    return [{"id": r["id"], "url": f"/files/{r['file']}", "media_type": r["media_type"], "filename": r["filename"],
             "ts": r["created_at"], "in_drive": bool(r["in_drive"]), "folder_id": r["folder_id"], "expires_at": None}
            for r in rows]


def move_upload(upload_id: int, folder_id: Optional[str]) -> None:
    with _db() as conn:
        if folder_id:
            _folder(conn, folder_id)
        if not conn.execute("UPDATE uploads SET folder_id = ?, in_drive = 1 WHERE id = ?", (folder_id, upload_id)).rowcount:
            raise LibraryError(404, "upload not found")


def delete_upload(upload_id: int) -> None:
    with _db() as conn:
        row = conn.execute("SELECT file FROM uploads WHERE id = ?", (upload_id,)).fetchone()
        if not row:
            raise LibraryError(404, "upload not found")
        conn.execute("DELETE FROM uploads WHERE id = ?", (upload_id,))
    path = file_path(row["file"])
    if path:
        path.unlink()


def _folder(conn: sqlite3.Connection, folder_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if not row:
        raise LibraryError(404, "That folder no longer exists.")
    return row


def list_folders() -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT f.id, f.name, f.parent_id, f.created_at, COUNT(u.id) AS uploads FROM folders f "
            "LEFT JOIN uploads u ON u.folder_id = f.id GROUP BY f.id ORDER BY lower(f.name), f.id").fetchall()
    return [dict(r) for r in rows]


def _clean_name(name: Any) -> str:
    cleaned = name.strip() if isinstance(name, str) else ""
    if not cleaned or not cleaned.isprintable() or len(cleaned) > 100:
        raise LibraryError(400, "Enter a folder name of up to 100 characters.")
    return cleaned


def create_folder(name: Any, parent_id: Optional[str]) -> dict:
    folder = {"id": uuid.uuid4().hex, "name": _clean_name(name), "parent_id": parent_id or None, "created_at": now()}
    with _db() as conn:
        if parent_id:
            _folder(conn, parent_id)
        conn.execute("INSERT INTO folders (id, name, parent_id, created_at) VALUES (:id, :name, :parent_id, :created_at)",
                     folder)
    return {**folder, "uploads": 0}


def update_folder(folder_id: str, changes: dict) -> dict:
    with _db() as conn:
        folder = dict(_folder(conn, folder_id))
        if changes.get("name") is not None:
            folder["name"] = _clean_name(changes["name"])
        if "parent_id" in changes:
            parent = changes["parent_id"] or None
            step = parent
            while step:   # a folder cannot go inside itself or inside one of its own folders
                if step == folder_id:
                    raise LibraryError(400, "A folder cannot be moved into itself.")
                step = _folder(conn, step)["parent_id"]
            folder["parent_id"] = parent
        conn.execute("UPDATE folders SET name = :name, parent_id = :parent_id WHERE id = :id", folder)
    return folder


def delete_folder(folder_id: str) -> None:
    """Removes the folder; what was inside moves up to its parent."""
    with _db() as conn:
        parent = _folder(conn, folder_id)["parent_id"]
        conn.execute("UPDATE folders SET parent_id = ? WHERE parent_id = ?", (parent, folder_id))
        conn.execute("UPDATE uploads SET folder_id = ? WHERE folder_id = ?", (parent, folder_id))
        conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))


# ── cloned voices ────────────────────────────────────────────────────────────────────────
def add_voice(provider: str, name: str, voice: str, model: str, sample_url: str) -> int:
    with _db() as conn:
        return conn.execute("INSERT INTO voices (provider, name, voice, model, sample, created_at) VALUES (?,?,?,?,?,?)",
                            (provider, name, voice, model, sample_url.rsplit("/", 1)[-1], now())).lastrowid


def list_voices(provider: str) -> list[dict]:
    with _db() as conn:
        rows = conn.execute("SELECT * FROM voices WHERE provider = ? ORDER BY id DESC", (provider,)).fetchall()
    return [{**dict(r), "sample_url": f"/files/{r['sample']}"} for r in rows]


def delete_voice(voice_id: int) -> None:
    """Forgets the voice here and removes the recording."""
    with _db() as conn:
        row = conn.execute("SELECT sample FROM voices WHERE id = ?", (voice_id,)).fetchone()
        if not row:
            raise LibraryError(404, "voice not found")
        conn.execute("DELETE FROM voices WHERE id = ?", (voice_id,))
    path = file_path(row["sample"])
    if path:
        path.unlink()


# ── workflows: a saved chain of generation steps ──────────────
MAX_WORKFLOWS, MAX_STEPS = 200, 20


def list_workflows() -> list[dict]:
    with _db() as conn:
        rows = conn.execute("SELECT * FROM workflows ORDER BY updated_at DESC").fetchall()
    return [{"id": r["id"], "name": r["name"], "steps": json.loads(r["steps"]), "updated_at": r["updated_at"]} for r in rows]


def save_workflow(workflow_id: Optional[int], name: str, steps: object) -> int:
    name = str(name or "").strip()[:80]
    if not name:
        raise LibraryError(400, "Give the workflow a name.")
    if not isinstance(steps, list) or len(steps) > MAX_STEPS or not all(isinstance(s, dict) for s in steps):
        raise LibraryError(400, f"A workflow has up to {MAX_STEPS} steps.")
    text = json.dumps(steps)
    if len(text) > 200_000:
        raise LibraryError(400, "That workflow is too large.")
    with _db() as conn:
        if workflow_id:
            done = conn.execute("UPDATE workflows SET name = ?, steps = ?, updated_at = ? WHERE id = ?",
                                (name, text, now(), workflow_id))
            if not done.rowcount:
                raise LibraryError(404, "That workflow is not in your library.")
            return workflow_id
        if conn.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] >= MAX_WORKFLOWS:
            raise LibraryError(400, f"You can keep up to {MAX_WORKFLOWS} workflows: delete one first.")
        return conn.execute("INSERT INTO workflows (name, steps, created_at, updated_at) VALUES (?,?,?,?)",
                            (name, text, now(), now())).lastrowid


def delete_workflow(workflow_id: int) -> None:
    with _db() as conn:
        conn.execute("DELETE FROM workflows WHERE id = ?", (workflow_id,))
