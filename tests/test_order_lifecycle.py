"""订单生命周期测试：取消、过期、重复支付、支付失败回滚、查询。"""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.db.connection import connect
from src.errors import NotFoundError, OrderStateError, ValidationError
from src.formatting import ORDER_NO_PATTERN
from src.services import booking
from src.timeutils import to_iso, utc_now


def _stock_sold(db_path, tier_id: int) -> int:
    with connect(db_path) as conn:
        return conn.execute(
            "SELECT stock_sold FROM ticket_tiers WHERE id = ?", (tier_id,)
        ).fetchone()["stock_sold"]


def _create(db_path, tier_id, quantity=1, key="lifecycle-key"):
    return booking.create_order(
        [(tier_id, quantity)],
        buyer_name="测试用户",
        buyer_phone="13812345678",
        idempotency_key=key,
        db_path=db_path,
    )


def test_order_no_format(db_path, catalog_data):
    order = _create(db_path, catalog_data["vip"])
    assert ORDER_NO_PATTERN.fullmatch(order.order_no)
    assert order.order_no.startswith("TB")
    assert order.status == "pending"


def test_cancel_releases_stock_once(db_path, catalog_data):
    tier_id = catalog_data["vip"]
    order = _create(db_path, tier_id, quantity=2)
    assert _stock_sold(db_path, tier_id) == 2

    cancelled = booking.cancel_order(order.order_no, db_path=db_path)
    assert cancelled.status == "cancelled"
    assert _stock_sold(db_path, tier_id) == 0

    again = booking.cancel_order(order.order_no, db_path=db_path)
    assert again.status == "cancelled"
    assert _stock_sold(db_path, tier_id) == 0

    with pytest.raises(OrderStateError):
        booking.pay_order(order.order_no, db_path=db_path)


def test_expired_order_releases_stock_on_read(db_path, catalog_data):
    tier_id = catalog_data["vip"]
    order = _create(db_path, tier_id, quantity=2)

    past = to_iso(utc_now() - timedelta(minutes=1))
    with connect(db_path) as conn:
        conn.execute("UPDATE orders SET expires_at = ? WHERE order_no = ?", (past, order.order_no))

    expired = booking.get_order(order.order_no, db_path=db_path)
    assert expired.status == "expired"
    assert _stock_sold(db_path, tier_id) == 0

    # 再次读取不应重复释放或把库存减成负数
    again = booking.get_order(order.order_no, db_path=db_path)
    assert again.status == "expired"
    assert _stock_sold(db_path, tier_id) == 0

    with pytest.raises(OrderStateError):
        booking.pay_order(order.order_no, db_path=db_path)


def test_repeated_payment_succeeds_only_once(db_path, catalog_data):
    tier_id = catalog_data["vip"]
    order = _create(db_path, tier_id, quantity=2)

    first = booking.pay_order(order.order_no, success=True, db_path=db_path)
    assert first.changed is True
    assert first.order.status == "paid"
    assert first.order.paid_at is not None
    assert _stock_sold(db_path, tier_id) == 2

    second = booking.pay_order(order.order_no, success=True, db_path=db_path)
    assert second.changed is False
    assert second.order.status == "paid"
    assert second.order.paid_at == first.order.paid_at
    assert _stock_sold(db_path, tier_id) == 2

    with pytest.raises(OrderStateError):
        booking.cancel_order(order.order_no, db_path=db_path)


def test_payment_failure_releases_stock(db_path, catalog_data):
    tier_id = catalog_data["vip"]
    order = _create(db_path, tier_id, quantity=2)

    result = booking.pay_order(order.order_no, success=False, db_path=db_path)
    assert result.changed is True
    assert result.order.status == "failed"
    assert result.order.paid_at is None
    assert _stock_sold(db_path, tier_id) == 0

    with pytest.raises(OrderStateError):
        booking.pay_order(order.order_no, success=True, db_path=db_path)


def test_find_order_requires_matching_phone(db_path, catalog_data):
    order = _create(db_path, catalog_data["vip"])

    found = booking.find_order(order.order_no, "13812345678", db_path=db_path)
    assert found is not None
    assert found.order_no == order.order_no

    assert booking.find_order(order.order_no, "13900000000", db_path=db_path) is None

    with pytest.raises(ValidationError):
        booking.find_order("NOT-AN-ORDER", "13812345678", db_path=db_path)
    with pytest.raises(ValidationError):
        booking.find_order(order.order_no, "12345", db_path=db_path)


def test_get_unknown_order_raises_not_found(db_path):
    with pytest.raises(NotFoundError):
        booking.get_order("TB20261214-AAAAAA", db_path=db_path)
