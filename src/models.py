"""领域模型（不可变 dataclass），services 与 UI 之间传递只读数据。"""

from __future__ import annotations

from dataclasses import dataclass, field

ORDER_STATUS_PENDING = "pending"
ORDER_STATUS_PAID = "paid"
ORDER_STATUS_FAILED = "failed"
ORDER_STATUS_CANCELLED = "cancelled"
ORDER_STATUS_EXPIRED = "expired"

ORDER_STATUS_LABELS = {
    ORDER_STATUS_PENDING: "待支付",
    ORDER_STATUS_PAID: "已支付",
    ORDER_STATUS_FAILED: "支付失败",
    ORDER_STATUS_CANCELLED: "已取消",
    ORDER_STATUS_EXPIRED: "已过期",
}

EVENT_STATUS_LABELS = {
    "on_sale": "售票中",
    "upcoming": "即将开售",
    "ended": "已结束",
}


@dataclass(frozen=True)
class Event:
    id: int
    title: str
    category: str
    city: str
    venue: str
    summary: str
    notice: str
    status: str

    @property
    def status_label(self) -> str:
        return EVENT_STATUS_LABELS.get(self.status, self.status)


@dataclass(frozen=True)
class TicketTier:
    id: int
    showtime_id: int
    name: str
    price_cents: int
    stock_total: int
    stock_sold: int
    per_order_limit: int

    @property
    def remaining(self) -> int:
        return max(self.stock_total - self.stock_sold, 0)

    @property
    def sold_out(self) -> bool:
        return self.remaining <= 0


@dataclass(frozen=True)
class Showtime:
    id: int
    event_id: int
    start_at: str
    venue: str
    tiers: tuple[TicketTier, ...] = field(default_factory=tuple)

    @property
    def sold_out(self) -> bool:
        return bool(self.tiers) and all(tier.sold_out for tier in self.tiers)

    @property
    def min_price_cents(self) -> int | None:
        prices = [tier.price_cents for tier in self.tiers]
        return min(prices) if prices else None


@dataclass(frozen=True)
class EventCard:
    event: Event
    next_start_at: str | None
    min_price_cents: int | None
    has_future_showtime: bool
    sold_out: bool


@dataclass(frozen=True)
class EventDetail:
    event: Event
    showtimes: tuple[Showtime, ...]
    now_iso: str

    @property
    def future_showtimes(self) -> tuple[Showtime, ...]:
        return tuple(item for item in self.showtimes if item.start_at >= self.now_iso)


@dataclass(frozen=True)
class TierContext:
    """下单/确认页需要的票档上下文（票档 + 场次 + 条目）。"""

    tier: TicketTier
    showtime: Showtime
    event: Event


@dataclass(frozen=True)
class OrderItem:
    id: int
    order_id: int
    tier_id: int
    quantity: int
    unit_price_cents: int
    subtotal_cents: int
    event_title: str
    showtime_start_at: str
    tier_name: str
    venue: str


@dataclass(frozen=True)
class Order:
    id: int
    order_no: str
    idempotency_key: str
    buyer_name: str
    buyer_phone: str
    status: str
    total_cents: int
    created_at: str
    updated_at: str
    paid_at: str | None
    expires_at: str
    items: tuple[OrderItem, ...] = field(default_factory=tuple)

    @property
    def status_label(self) -> str:
        return ORDER_STATUS_LABELS.get(self.status, self.status)

    @property
    def is_pending(self) -> bool:
        return self.status == ORDER_STATUS_PENDING

    @property
    def total_quantity(self) -> int:
        return sum(item.quantity for item in self.items)


@dataclass(frozen=True)
class Quote:
    tier: TicketTier
    event_title: str
    showtime_start_at: str
    venue: str
    quantity: int
    subtotal_cents: int
    max_qty: int


@dataclass(frozen=True)
class PaymentResult:
    order: Order
    changed: bool
