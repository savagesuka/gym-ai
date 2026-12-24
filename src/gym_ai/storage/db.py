"""SQLite-подключение и схема БД gym-ai (U-1).

Путь к файлу: переменная окружения ``GYM_DB_PATH`` (по умолчанию ``data/app.db``
относительно корня репозитория). Файл добавлен в ``.gitignore``.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ..data_access import repo_root

DEFAULT_DB_PATH = "data/app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (user_id TEXT PRIMARY KEY);

CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS plans (
    plan_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_plans_user ON plans(user_id);

CREATE TABLE IF NOT EXISTS plan_options (
    user_id TEXT PRIMARY KEY,
    plan_ids TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS active_plans (
    user_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plan_states (
    plan_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_plan_states_user ON plan_states(user_id);

CREATE TABLE IF NOT EXISTS workout_logs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    log_id TEXT NOT NULL UNIQUE,
    user_id TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    date TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_workout_logs_user ON workout_logs(user_id);

CREATE TABLE IF NOT EXISTS adaptation_results (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_adaptations_user ON adaptation_results(user_id);

CREATE TABLE IF NOT EXISTS nutrition_plans (
    user_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_user ON chat_messages(user_id);

CREATE TABLE IF NOT EXISTS body_weights (
    user_id TEXT NOT NULL,
    date TEXT NOT NULL,
    weight_kg REAL NOT NULL,
    PRIMARY KEY (user_id, date)
);
"""


def default_db_path() -> Path:
    """Путь к БД из ``GYM_DB_PATH`` или ``data/app.db`` в корне репозитория."""
    raw = (os.getenv("GYM_DB_PATH") or DEFAULT_DB_PATH).strip()
    path = Path(raw)
    if not path.is_absolute():
        path = repo_root() / path
    return path


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Новое соединение с БД (родительская папка создаётся автоматически)."""
    db_path = Path(path) if path is not None else default_db_path()
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    if str(db_path) != ":memory:":
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_db(path: str | Path | None = None) -> Path:
    """Идемпотентно создаёт схему БД и возвращает путь к файлу."""
    db_path = Path(path) if path is not None else default_db_path()
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
    return db_path


@contextmanager
def transaction(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Соединение с commit/rollback для составных операций."""
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
