"""共享测试夹具：临时 SQLite 库 + 受控票务数据。"""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.db.connection import connect, immediate_transaction, initialize_database
from src.timeutils import to_iso, utc_now


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "booking-test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    monkeypatch.setenv("ORDER_PENDING_TTL_MINUTES", "15")
    monkeypatch.setenv("MAX_QTY_PER_TIER", "3")
    monkeypatch.setenv("SEED_ON_START", "false")
    initialize_database(path, seed=False)
    return path


@pytest.fixture()
def catalog_data(db_path):
    """一个未来场次：标准票 2 张、VIP 票 5 张、稀缺票 1 张。"""

    start_at = to_iso(utc_now() + timedelta(days=3))
    with connect(db_path) as conn:
        with immediate_transaction(conn):
            event_id = conn.execute(
                """
                INSERT INTO events (title, category, city, venue, summary, notice, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                ("测试音乐会", "演出", "上海", "测试剧场", "简介", "须知", "on_sale"),
            ).lastrowid
            showtime_id = conn.execute(
                "INSERT INTO showtimes (event_id, start_at, venue) VALUES (?, ?, ?)",
                (event_id, start_at, "测试剧场"),
            ).lastrowid
            tiers = {}
            for name, price, stock, limit in (
                ("标准票", 10000, 2, 3),
                ("VIP 票", 20000, 5, 3),
                ("稀缺票", 30000, 1, 3),
            ):
                tiers[name] = conn.execute(
                    """
                    INSERT INTO ticket_tiers
                        (showtime_id, name, price_cents, stock_total, stock_sold, per_order_limit)
                    VALUES (?, ?, ?, ?, 0, ?)
                    """,
                    (showtime_id, name, price, stock, limit),
                ).lastrowid
    return {
        "event_id": event_id,
        "showtime_id": showtime_id,
        "standard": tiers["标准票"],
        "vip": tiers["VIP 票"],
        "scarce": tiers["稀缺票"],
        "start_at": start_at,
    }
