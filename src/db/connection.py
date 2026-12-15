"""SQLite 连接与事务工具。

- WAL + busy_timeout：允许并发的读与串行写。
- 写事务统一使用 BEGIN IMMEDIATE，提前拿写锁，避免升级锁失败。
- services 的每个用例自己开启事务，不依赖隐式提交。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from src.config import get_settings

BUSY_TIMEOUT_MS = 5000


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is None:
        return get_settings().db_path
    return Path(db_path)


@contextmanager
def connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """打开连接（自动提交模式），退出时关闭。"""

    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        yield conn
    finally:
        conn.close()


@contextmanager
def immediate_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE ... COMMIT / ROLLBACK。"""

    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def initialize_database(db_path: str | Path | None = None, seed: bool = True) -> None:
    """建表（幂等），可选写入种子数据。"""

    from src.db.schema import SCHEMA_SQL

    with connect(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

    if seed:
        from src.db.seed import seed_database

        seed_database(db_path)
