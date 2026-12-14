"""订单、库存扣减/释放与状态流转 SQL。"""

from __future__ import annotations

import sqlite3

from src.models import Order, OrderItem, TierContext
from src.timeutils import to_iso, utc_now

_ORDER_FIELDS = """
    id, order_no, idempotency_key, buyer_name, buyer_phone, status, total_cents,
    created_at, updated_at, paid_at, expires_at
"""


def get_order_by_no(conn: sqlite3.Connection, order_no: str) -> sqlite3.Row | None:
    return conn.execute(
        f"SELECT {_ORDER_FIELDS} FROM orders WHERE order_no = ?",
        (order_no,),
    ).fetchone()


def get_order_by_key(conn: sqlite3.Connection, idempotency_key: str) -> sqlite3.Row | None:
    return conn.execute(
        f"SELECT {_ORDER_FIELDS} FROM orders WHERE idempotency_key = ?",
        (idempotency_key,),
    ).fetchone()


def get_items(conn: sqlite3.Connection, order_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, order_id, tier_id, quantity, unit_price_cents, subtotal_cents,
               event_title, showtime_start_at, tier_name, venue
        FROM order_items
        WHERE order_id = ?
        ORDER BY tier_id ASC, id ASC
        """,
        (order_id,),
    ).fetchall()


def insert_order(
    conn: sqlite3.Connection,
    *,
    order_no: str,
    idempotency_key: str,
    buyer_name: str,
    buyer_phone: str,
    total_cents: int,
    expires_at: str,
    now: str | None = None,
) -> int:
    stamp = now or to_iso(utc_now())
    cursor = conn.execute(
        """
        INSERT INTO orders
            (order_no, idempotency_key, buyer_name, buyer_phone, status,
             total_cents, created_at, updated_at, paid_at, expires_at)
        VALUES (?, ?, ?, ?, 'pending', ?, ?, ?, NULL, ?)
        """,
        (order_no, idempotency_key, buyer_name, buyer_phone, total_cents, stamp, stamp, expires_at),
    )
    return int(cursor.lastrowid)


def insert_item(
    conn: sqlite3.Connection,
    *,
    order_id: int,
    context: TierContext,
    quantity: int,
    unit_price_cents: int,
    subtotal_cents: int,
) -> None:
    conn.execute(
        """
        INSERT INTO order_items
            (order_id, tier_id, quantity, unit_price_cents, subtotal_cents,
             event_title, showtime_start_at, tier_name, venue)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            order_id,
            context.tier.id,
            quantity,
            unit_price_cents,
            subtotal_cents,
            context.event.title,
            context.showtime.start_at,
            context.tier.name,
            context.showtime.venue,
        ),
    )


def reserve_stock(conn: sqlite3.Connection, tier_id: int, quantity: int) -> bool:
    """条件 UPDATE 占库存；库存不足时 rowcount 为 0。"""

    cursor = conn.execute(
        """
        UPDATE ticket_tiers
        SET stock_sold = stock_sold + ?
        WHERE id = ? AND stock_sold + ? <= stock_total
        """,
        (quantity, tier_id, quantity),
    )
    return cursor.rowcount == 1


def release_stock(conn: sqlite3.Connection, tier_id: int, quantity: int) -> None:
    conn.execute(
        """
        UPDATE ticket_tiers
        SET stock_sold = MAX(stock_sold - ?, 0)
        WHERE id = ?
        """,
        (quantity, tier_id),
    )


def cas_transition(
    conn: sqlite3.Connection,
    *,
    order_no: str,
    expected_status: str,
    target_status: str,
    updated_at: str | None = None,
    paid_at: str | None = None,
) -> bool:
    """状态 CAS：只有当前状态符合预期才会更新，返回是否更新成功。"""

    stamp = updated_at or to_iso(utc_now())
    if paid_at is not None:
        cursor = conn.execute(
            """
            UPDATE orders
            SET status = ?, updated_at = ?, paid_at = ?
            WHERE order_no = ? AND status = ?
            """,
            (target_status, stamp, paid_at, order_no, expected_status),
        )
    else:
        cursor = conn.execute(
            """
            UPDATE orders
            SET status = ?, updated_at = ?
            WHERE order_no = ? AND status = ?
            """,
            (target_status, stamp, order_no, expected_status),
        )
    return cursor.rowcount == 1


def list_expired_pending(conn: sqlite3.Connection, now_iso: str) -> list[sqlite3.Row]:
    return conn.execute(
        f"""
        SELECT {_ORDER_FIELDS} FROM orders
        WHERE status = 'pending' AND expires_at < ?
        ORDER BY id ASC
        """,
        (now_iso,),
    ).fetchall()


def order_no_exists(conn: sqlite3.Connection, order_no: str) -> bool:
    row = conn.execute("SELECT 1 FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    return row is not None


def _row_to_item(row: sqlite3.Row) -> OrderItem:
    return OrderItem(
        id=row["id"],
        order_id=row["order_id"],
        tier_id=row["tier_id"],
        quantity=row["quantity"],
        unit_price_cents=row["unit_price_cents"],
        subtotal_cents=row["subtotal_cents"],
        event_title=row["event_title"],
        showtime_start_at=row["showtime_start_at"],
        tier_name=row["tier_name"],
        venue=row["venue"],
    )


def _row_to_order(row: sqlite3.Row, items: list[sqlite3.Row]) -> Order:
    return Order(
        id=row["id"],
        order_no=row["order_no"],
        idempotency_key=row["idempotency_key"],
        buyer_name=row["buyer_name"],
        buyer_phone=row["buyer_phone"],
        status=row["status"],
        total_cents=row["total_cents"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        paid_at=row["paid_at"],
        expires_at=row["expires_at"],
        items=tuple(_row_to_item(item) for item in items),
    )


def load_order(conn: sqlite3.Connection, order_no: str) -> Order | None:
    row = get_order_by_no(conn, order_no)
    if row is None:
        return None
    return _row_to_order(row, get_items(conn, row["id"]))


def load_order_by_key(conn: sqlite3.Connection, idempotency_key: str) -> Order | None:
    row = get_order_by_key(conn, idempotency_key)
    if row is None:
        return None
    return _row_to_order(row, get_items(conn, row["id"]))
