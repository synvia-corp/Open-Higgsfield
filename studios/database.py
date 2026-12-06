"""The studios' database, on SQLite. Their queries are written for Postgres; the few differences are translated here."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

import library

_lock = threading.RLock()


class _Result:
    def __init__(self, rows: list, rowcount: int):
        self._rows, self.rowcount = rows, rowcount

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows


class _Connection:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def execute(self, sql: str, params=()) -> _Result:
        params = list(params)
        if "= ANY(%s)" in sql:   # one list parameter -> a JSON array
            at = sql[:sql.index("= ANY(%s)")].count("%s")
            params[at] = json.dumps(list(params[at]))
            sql = sql.replace("= ANY(%s)", "IN (SELECT value FROM json_each(%s))")
        sql = re.sub(r"\b(BIG)?SERIAL PRIMARY KEY\b", "INTEGER PRIMARY KEY AUTOINCREMENT", sql)
        sql = re.sub(r"%%|%s", lambda m: "%" if m.group() == "%%" else "?", sql)
        added = "ADD COLUMN IF NOT EXISTS" in sql
        if added:
            sql = sql.replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN")
        try:
            cursor = self._conn.execute(sql, params)
        except sqlite3.OperationalError as exc:
            if added and "duplicate column" in str(exc):
                return _Result([], 0)
            raise
        rows = [dict(r) for r in cursor.fetchall()] if cursor.description else []
        return _Result(rows, cursor.rowcount if cursor.rowcount >= 0 else len(rows))


@contextmanager
def connection() -> Iterator[_Connection]:
    """One transaction per block."""
    with _lock:
        conn = sqlite3.connect(library.data_dir() / "studios.db")
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield _Connection(conn)
        finally:
            conn.close()
