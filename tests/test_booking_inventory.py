"""库存与下单事务测试。"""

from __future__ import annotations

import pytest

from src.db.connection import connect
from src.errors import PurchaseLimitError, SoldOutError
from src.repositories import orders as orders_repo
from src.services import booking


def _stock_sold(db_path, tier_id: int) -> int:
    with connect(db_path) as conn:
        row = conn.execute("SELECT stock_sold FROM ticket_tiers WHERE id = ?", (tier_id,)).fetchone()
    return row["stock_sold"]


def _order_count(db_path) -> int:
    with connect(db_path) as conn:
        return conn.execute("SELECT COUNT(*) AS total FROM orders").fetchone()["total"]


def test_conditional_stock_deduction_never_oversells(db_path, catalog_data):
    tier_id = catalog_data["standard"]  # 库存 2

    first = booking.create_order(
        [(tier_id, 2)],
        buyer_name="张三",
        buyer_phone="13800001111",
        idempotency_key="key-1",
        db_path=db_path,
    )
    assert first.status == "pending"
    assert _stock_sold(db_path, tier_id) == 2

    with pytest.raises(SoldOutError):
        booking.create_order(
            [(tier_id, 1)],
            buyer_name="李四",
            buyer_phone="13900002222",
            idempotency_key="key-2",
            db_path=db_path,
        )
    assert _stock_sold(db_path, tier_id) == 2
    assert _order_count(db_path) == 1


def test_reserve_stock_uses_condition_and_rowcount(db_path, catalog_data):
    tier_id = catalog_data["standard"]
    with connect(db_path) as conn:
        assert orders_repo.reserve_stock(conn, tier_id, 3) is False
        assert orders_repo.reserve_stock(conn, tier_id, 2) is True
        assert orders_repo.reserve_stock(conn, tier_id, 1) is False
        conn.execute("UPDATE ticket_tiers SET stock_sold = 0 WHERE id = ?", (tier_id,))
    assert _stock_sold(db_path, tier_id) == 0


def test_any_tier_insufficient_rolls_back_whole_order(db_path, catalog_data):
    vip = catalog_data["vip"]  # 库存 5
    scarce = catalog_data["scarce"]  # 库存 1

    with pytest.raises(SoldOutError):
        booking.create_order(
            [(vip, 2), (scarce, 2)],
            buyer_name="王五",
            buyer_phone="13700003333",
            idempotency_key="rollback-key",
            db_path=db_path,
        )

    assert _stock_sold(db_path, vip) == 0
    assert _stock_sold(db_path, scarce) == 0
    assert _order_count(db_path) == 0


def test_multi_tier_order_totals_and_snapshots(db_path, catalog_data):
    order = booking.create_order(
        [(catalog_data["standard"], 1), (catalog_data["vip"], 2)],
        buyer_name="赵六",
        buyer_phone="13600004444",
        idempotency_key="multi-key",
        db_path=db_path,
    )
    assert order.total_cents == 10000 + 20000 * 2
    assert len(order.items) == 2
    assert [item.tier_id for item in order.items] == sorted(
        [catalog_data["standard"], catalog_data["vip"]]
    )
    assert {item.event_title for item in order.items} == {"测试音乐会"}
    assert {item.venue for item in order.items} == {"测试剧场"}
    assert _stock_sold(db_path, catalog_data["standard"]) == 1
    assert _stock_sold(db_path, catalog_data["vip"]) == 2


def test_purchase_limit_rejects_over_limit(db_path, catalog_data):
    with pytest.raises(PurchaseLimitError):
        booking.create_order(
            [(catalog_data["vip"], 4)],
            buyer_name="孙七",
            buyer_phone="13500005555",
            idempotency_key="limit-key",
            db_path=db_path,
        )
    assert _stock_sold(db_path, catalog_data["vip"]) == 0


def test_idempotency_key_creates_only_one_order(db_path, catalog_data):
    tier_id = catalog_data["vip"]
    first = booking.create_order(
        [(tier_id, 2)],
        buyer_name="周八",
        buyer_phone="13400006666",
        idempotency_key="same-key",
        db_path=db_path,
    )
    second = booking.create_order(
        [(tier_id, 2)],
        buyer_name="周八",
        buyer_phone="13400006666",
        idempotency_key="same-key",
        db_path=db_path,
    )
    assert first.order_no == second.order_no
    assert _order_count(db_path) == 1
    assert _stock_sold(db_path, tier_id) == 2
