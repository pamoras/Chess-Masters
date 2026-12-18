"""Koneksi SQLite + migrasi skema. File DB: data/chessmaster.db (dibuat otomatis)."""
from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

from core.constants import BASE_DIR

log = logging.getLogger(__name__)

DEFAULT_PATH = BASE_DIR / "data" / "chessmaster.db"
SCHEMA_VERSION = 1

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS games (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    mode          TEXT NOT NULL,                        -- ai | local | practice
    white_name    TEXT NOT NULL,
    black_name    TEXT NOT NULL,
    player_name   TEXT,                                 -- nama pemain manusia (mode AI) / Player 1
    human_color   TEXT,                                 -- white | black | NULL
    ai_difficulty TEXT,
    result        TEXT NOT NULL DEFAULT '*',            -- 1-0 | 0-1 | 1/2-1/2 | *
    termination   TEXT NOT NULL DEFAULT 'in_progress',  -- checkmate | resignation | stalemate | ... | in_progress
    start_fen     TEXT NOT NULL,
    start_time    TEXT NOT NULL,
    end_time      TEXT,
    updated_time  TEXT NOT NULL,
    move_count    INTEGER NOT NULL DEFAULT 0,
    moves_uci     TEXT NOT NULL DEFAULT '',
    moves_san     TEXT NOT NULL DEFAULT '',
    pgn           TEXT NOT NULL DEFAULT '',
    final_fen     TEXT NOT NULL,
    white_secs    REAL NOT NULL DEFAULT 0,
    black_secs    REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_games_start ON games (start_time DESC);
CREATE INDEX IF NOT EXISTS idx_games_mode ON games (mode);
"""


class Database:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else Path(DEFAULT_PATH)
        self.conn = self._open()

    def _open(self) -> sqlite3.Connection:
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            return self._connect()
        except sqlite3.DatabaseError as exc:
            if str(self.path) == ":memory:":
                raise
            backup = self.path.with_name(f"{self.path.name}.corrupt-{int(time.time())}")
            log.error("Database rusak (%s). Dipindahkan ke %s dan dibuat baru.", exc, backup.name)
            self.path.replace(backup)
            return self._connect()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            self._migrate(conn)
            conn.execute("SELECT count(*) FROM games").fetchone()    # memastikan file benar-benar valid
        except sqlite3.DatabaseError:
            conn.close()
            raise
        return conn

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            conn.executescript(SCHEMA_V1)
        # migrasi berikutnya: if version < 2: ... (ubah skema), lalu naikkan user_version
        if version < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()

    @property
    def version(self) -> int:
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass
