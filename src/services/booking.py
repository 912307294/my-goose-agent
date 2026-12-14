"""下单、取消、模拟支付、超时过期等核心业务。

事务约定：
- 所有写操作使用 BEGIN IMMEDIATE，先拿写锁。
- 下单按 tier_id 升序逐个条件扣减库存，任一失败整单 ROLLBACK。
- 支付/取消/过期使用状态 CAS（WHERE status = 'pending'），保证只成功一次。
"""

from __future__ import annotations

import secrets
import sqlite3
import string
from collections.abc import Iterable, Mapping

from src.config import get_settings
from src.db.connection import connect, immediate_transaction
from src.errors import (
    BookingError,
    NotFoundError,
    OrderStateError,
    PurchaseLimitError,
    SoldOutError,
    ValidationError,
)
from src.formatting import ORDER_NO_PATTERN, PHONE_PATTERN, normalize_phone
from src.models import (
    ORDER_STATUS_CANCELLED,
    ORDER_STATUS_EXPIRED,
    ORDER_STATUS_FAILED,
    ORDER_STATUS_PAID,
    ORDER_STATUS_PENDING,
    Order,
    PaymentResult,
    TierContext,
)
from src.repositories import events as events_repo
from src.repositories import orders as orders_repo
from src.timeutils import add_minutes, parse_iso, shanghai_date_stamp, to_iso, utc_now

ORDER_NO_ALPHABET = string.ascii_uppercase + string.digits
MAX_NAME_LENGTH = 40


def _normalize_items(items: Iterable[tuple[int, int] | Mapping[str, int]]) -> dict[int, int]:
    merged: dict[int, int] = {}
    for item in items:
        if isinstance(item, Mapping):
            tier_id, quantity = item.get("tier_id"), item.get("quantity")
        else:
            tier_id, quantity = item
        try:
            tier_id_int = int(tier_id)  # type: ignore[arg-type]
            quantity_int = int(quantity)  # type: ignore[arg-type]
        except (TypeError, ValueError) as exc:
            raise ValidationError("票档或数量不合法") from exc
        if tier_id_int <= 0 or quantity_int <= 0:
            raise ValidationError("票档或数量不合法")
        merged[tier_id_int] = merged.get(tier_id_int, 0) + quantity_int
    if not merged:
        raise ValidationError("请至少选择一个票档")
    return merged


def _validate_purchase(
    context: TierContext,
    quantity: int,
    max_qty_per_tier: int,
    now_iso: str,
) -> None:
    if context.event.status == "upcoming":
        raise OrderStateError("该条目即将开售，暂不可下单")
    if context.event.status == "ended":
        raise OrderStateError("该条目已结束，无法购票")
    if context.showtime.start_at <= now_iso:
        raise OrderStateError("所选场次已开始或已结束")
    if context.tier.sold_out:
        raise SoldOutError(f"「{context.tier.name}」已售罄")
    limit = min(context.tier.remaining, context.tier.per_order_limit, max_qty_per_tier)
    if quantity > limit:
        if context.tier.remaining < quantity:
            raise SoldOutError(f"「{context.tier.name}」仅剩 {context.tier.remaining} 张")
        raise PurchaseLimitError(f"「{context.tier.name}」单笔最多购买 {limit} 张，请调整数量")


def _generate_order_no(conn: sqlite3.Connection, moment) -> str:
    date_part = shanghai_date_stamp(moment)
    for _ in range(20):
        suffix = "".join(secrets.choice(ORDER_NO_ALPHABET) for _ in range(6))
        candidate = f"TB{date_part}-{suffix}"
        if not orders_repo.order_no_exists(conn, candidate):
            return candidate
    raise BookingError("订单号生成失败，请稍后重试")


def _release_items(conn: sqlite3.Connection, order: Order) -> None:
    totals: dict[int, int] = {}
    for item in order.items:
        totals[item.tier_id] = totals.get(item.tier_id, 0) + item.quantity
    for tier_id in sorted(totals):
        orders_repo.release_stock(conn, tier_id, totals[tier_id])


def get_tier_context(tier_id: int, *, db_path: str | None = None) -> TierContext:
    with connect(db_path) as conn:
        context = events_repo.get_tier_context(conn, tier_id)
    if context is None:
        raise NotFoundError("票档不存在或已下架")
    return context


def max_purchasable(context: TierContext, *, db_path: str | None = None) -> int:
    settings = get_settings()
    return max(0, min(context.tier.remaining, context.tier.per_order_limit, settings.max_qty_per_tier))


def create_order(
    items: Iterable[tuple[int, int] | Mapping[str, int]],
    *,
    buyer_name: str,
    buyer_phone: str,
    idempotency_key: str,
    db_path: str | None = None,
) -> Order:
    normalized = _normalize_items(items)
    name = (buyer_name or "").strip()
    phone = normalize_phone(buyer_phone)
    key = (idempotency_key or "").strip()

    if not name:
        raise ValidationError("请填写取票人姓名")
    if len(name) > MAX_NAME_LENGTH:
        raise ValidationError(f"姓名不能超过 {MAX_NAME_LENGTH} 个字符")
    if not PHONE_PATTERN.fullmatch(phone):
        raise ValidationError("请输入 11 位有效手机号（以 1 开头）")
    if not key:
        raise ValidationError("缺少幂等键，请刷新页面后重试")
    if len(key) > 128:
        raise ValidationError("幂等键不合法")

    settings = get_settings()
    now = utc_now()
    now_iso = to_iso(now)
    expires_at = to_iso(add_minutes(now, settings.order_pending_ttl_minutes))

    try:
        with connect(db_path) as conn:
            with immediate_transaction(conn):
                existing = orders_repo.load_order_by_key(conn, key)
                if existing is not None:
                    return existing

                contexts = events_repo.get_tier_contexts(conn, list(normalized))
                if len(contexts) != len(normalized):
                    raise NotFoundError("票档不存在或已下架")

                total_cents = 0
                for context in contexts:  # 已按 tier_id 升序
                    quantity = normalized[context.tier.id]
                    _validate_purchase(context, quantity, settings.max_qty_per_tier, now_iso)
                    if not orders_repo.reserve_stock(conn, context.tier.id, quantity):
                        raise SoldOutError(f"「{context.tier.name}」库存不足，请调整数量后重试")
                    total_cents += context.tier.price_cents * quantity

                order_no = _generate_order_no(conn, now)
                order_id = orders_repo.insert_order(
                    conn,
                    order_no=order_no,
                    idempotency_key=key,
                    buyer_name=name,
                    buyer_phone=phone,
                    total_cents=total_cents,
                    expires_at=expires_at,
                    now=now_iso,
                )
                for context in contexts:
                    quantity = normalized[context.tier.id]
                    orders_repo.insert_item(
                        conn,
                        order_id=order_id,
                        context=context,
                        quantity=quantity,
                        unit_price_cents=context.tier.price_cents,
                        subtotal_cents=context.tier.price_cents * quantity,
                    )

                order = orders_repo.load_order(conn, order_no)
                if order is None:
                    raise BookingError("订单创建失败，请稍后重试")
                return order
    except sqlite3.IntegrityError:
        # 并发同幂等键：唯一约束兜底，返回已创建的订单。
        with connect(db_path) as conn:
            existing = orders_repo.load_order_by_key(conn, key)
        if existing is not None:
            return existing
        raise


def expire_pending_orders(*, db_path: str | None = None) -> int:
    """把已超时的 pending 订单批量置为 expired，并释放其库存。"""

    now_iso = to_iso(utc_now())
    expired = 0
    with connect(db_path) as conn:
        with immediate_transaction(conn):
            rows = orders_repo.list_expired_pending(conn, now_iso)
            for row in rows:
                if not orders_repo.cas_transition(
                    conn,
                    order_no=row["order_no"],
                    expected_status=ORDER_STATUS_PENDING,
                    target_status=ORDER_STATUS_EXPIRED,
                    updated_at=now_iso,
                ):
                    continue
                order = orders_repo.load_order(conn, row["order_no"])
                if order is not None:
                    _release_items(conn, order)
                expired += 1
    return expired


def get_order(order_no: str, *, db_path: str | None = None) -> Order:
    expire_pending_orders(db_path=db_path)
    with connect(db_path) as conn:
        order = orders_repo.load_order(conn, (order_no or "").strip())
    if order is None:
        raise NotFoundError("订单不存在，请核对订单号")
    return order


def find_order(order_no: str, phone: str, *, db_path: str | None = None) -> Order | None:
    """按订单号 + 手机号查询，号码不匹配视为查无订单。"""

    order_no = (order_no or "").strip().upper()
    normalized_phone = normalize_phone(phone)
    if not ORDER_NO_PATTERN.fullmatch(order_no):
        raise ValidationError("订单号格式不正确，应形如 TB20261214-8F3K2Q")
    if not PHONE_PATTERN.fullmatch(normalized_phone):
        raise ValidationError("手机号格式不正确，请输入 11 位手机号")

    expire_pending_orders(db_path=db_path)
    with connect(db_path) as conn:
        order = orders_repo.load_order(conn, order_no)
    if order is None or order.buyer_phone != normalized_phone:
        return None
    return order


def pay_order(order_no: str, *, success: bool = True, db_path: str | None = None) -> PaymentResult:
    """模拟支付。CAS 保证同一订单只有一次 pending -> paid 成功。"""

    order_no = (order_no or "").strip()
    if not order_no:
        raise ValidationError("缺少订单号")

    expire_pending_orders(db_path=db_path)
    now_iso = to_iso(utc_now())
    target_status = ORDER_STATUS_PAID if success else ORDER_STATUS_FAILED

    with connect(db_path) as conn:
        with immediate_transaction(conn):
            order = orders_repo.load_order(conn, order_no)
            if order is None:
                raise NotFoundError("订单不存在，请核对订单号")
            if order.status == ORDER_STATUS_PAID:
                return PaymentResult(order=order, changed=False)
            if order.status != ORDER_STATUS_PENDING:
                raise OrderStateError(f"订单当前状态为「{order.status_label}」，无法支付")

            updated = orders_repo.cas_transition(
                conn,
                order_no=order_no,
                expected_status=ORDER_STATUS_PENDING,
                target_status=target_status,
                updated_at=now_iso,
                paid_at=now_iso if success else None,
            )
            if not updated:
                latest = orders_repo.load_order(conn, order_no)
                if latest is not None and latest.status == ORDER_STATUS_PAID:
                    return PaymentResult(order=latest, changed=False)
                raise OrderStateError("订单状态已变化，请刷新后重试")

            latest = orders_repo.load_order(conn, order_no)
            if latest is None:
                raise BookingError("订单读取失败，请稍后重试")
            if not success:
                _release_items(conn, latest)
            return PaymentResult(order=latest, changed=True)


def cancel_order(order_no: str, *, db_path: str | None = None) -> Order:
    order_no = (order_no or "").strip()
    if not order_no:
        raise ValidationError("缺少订单号")

    expire_pending_orders(db_path=db_path)
    now_iso = to_iso(utc_now())
    with connect(db_path) as conn:
        with immediate_transaction(conn):
            order = orders_repo.load_order(conn, order_no)
            if order is None:
                raise NotFoundError("订单不存在，请核对订单号")
            if order.status == ORDER_STATUS_CANCELLED:
                return order
            if order.status != ORDER_STATUS_PENDING:
                raise OrderStateError(f"订单当前状态为「{order.status_label}」，无法取消")

            updated = orders_repo.cas_transition(
                conn,
                order_no=order_no,
                expected_status=ORDER_STATUS_PENDING,
                target_status=ORDER_STATUS_CANCELLED,
                updated_at=now_iso,
            )
            if not updated:
                raise OrderStateError("订单状态已变化，请刷新后重试")

            latest = orders_repo.load_order(conn, order_no)
            if latest is None:
                raise BookingError("订单读取失败，请稍后重试")
            _release_items(conn, latest)
            return latest
