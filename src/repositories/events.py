"""票务条目与场次查询。"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from src.models import Event, EventCard, EventDetail, Showtime, TicketTier, TierContext
from src.timeutils import to_iso, utc_now

SORT_OPTIONS = {
    "soonest": "最近场次",
    "price_asc": "价格从低到高",
    "price_desc": "价格从高到低",
    "title": "标题",
}


def _row_to_event(row: sqlite3.Row) -> Event:
    return Event(
        id=row["id"],
        title=row["title"],
        category=row["category"],
        city=row["city"],
        venue=row["venue"],
        summary=row["summary"],
        notice=row["notice"],
        status=row["status"],
    )


def _row_to_tier(row: sqlite3.Row) -> TicketTier:
    return TicketTier(
        id=row["id"],
        showtime_id=row["showtime_id"],
        name=row["name"],
        price_cents=row["price_cents"],
        stock_total=row["stock_total"],
        stock_sold=row["stock_sold"],
        per_order_limit=row["per_order_limit"],
    )


def list_events(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    category: str | None = None,
    city: str | None = None,
    sort: str = "soonest",
    now: datetime | None = None,
) -> list[EventCard]:
    conditions: list[str] = []
    params: list[object] = []
    keyword = keyword.strip()
    if keyword:
        conditions.append("(title LIKE ? OR venue LIKE ? OR city LIKE ? OR summary LIKE ?)")
        like = f"%{keyword}%"
        params.extend([like, like, like, like])
    if category:
        conditions.append("category = ?")
        params.append(category)
    if city:
        conditions.append("city = ?")
        params.append(city)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    event_rows = conn.execute(
        f"SELECT * FROM events {where} ORDER BY id ASC",
        params,
    ).fetchall()
    if not event_rows:
        return []

    event_ids = [row["id"] for row in event_rows]
    placeholders = ",".join("?" for _ in event_ids)
    rows = conn.execute(
        f"""
        SELECT s.id AS showtime_id, s.event_id, s.start_at,
               t.id AS tier_id, t.name AS tier_name, t.price_cents,
               t.stock_total, t.stock_sold, t.per_order_limit
        FROM showtimes s
        LEFT JOIN ticket_tiers t ON t.showtime_id = s.id
        WHERE s.event_id IN ({placeholders})
        ORDER BY s.start_at ASC, t.id ASC
        """,
        event_ids,
    ).fetchall()

    showtimes: dict[int, dict[int, dict[str, object]]] = {event_id: {} for event_id in event_ids}
    for row in rows:
        bucket = showtimes[row["event_id"]].setdefault(
            row["showtime_id"],
            {
                "id": row["showtime_id"],
                "event_id": row["event_id"],
                "start_at": row["start_at"],
                "venue": "",
                "tiers": [],
            },
        )
        if row["tier_id"] is not None:
            bucket["tiers"].append(  # type: ignore[union-attr]
                TicketTier(
                    id=row["tier_id"],
                    showtime_id=row["showtime_id"],
                    name=row["tier_name"],
                    price_cents=row["price_cents"],
                    stock_total=row["stock_total"],
                    stock_sold=row["stock_sold"],
                    per_order_limit=row["per_order_limit"],
                )
            )

    now_iso = to_iso(now or utc_now())
    cards: list[EventCard] = []
    for event_row in event_rows:
        event = _row_to_event(event_row)
        items = [
            Showtime(
                id=raw["id"],  # type: ignore[arg-type]
                event_id=raw["event_id"],  # type: ignore[arg-type]
                start_at=raw["start_at"],  # type: ignore[arg-type]
                venue=event.venue,
                tiers=tuple(raw["tiers"]),  # type: ignore[arg-type]
            )
            for raw in showtimes[event.id].values()
        ]
        items.sort(key=lambda item: item.start_at)
        future = [item for item in items if item.start_at >= now_iso]

        if future:
            next_showtime = future[0]
            available_prices = [
                tier.price_cents for item in future for tier in item.tiers if not tier.sold_out
            ]
            all_prices = [tier.price_cents for item in future for tier in item.tiers]
            min_price = min(available_prices) if available_prices else (min(all_prices) if all_prices else None)
            sold_out = all(item.sold_out for item in future)
        else:
            next_showtime = items[-1] if items else None
            all_prices = [tier.price_cents for item in items for tier in item.tiers]
            min_price = min(all_prices) if all_prices else None
            sold_out = event.status == "on_sale"

        cards.append(
            EventCard(
                event=event,
                next_start_at=next_showtime.start_at if next_showtime else None,
                min_price_cents=min_price,
                has_future_showtime=bool(future),
                sold_out=sold_out,
            )
        )

    if sort == "price_asc":
        cards.sort(key=lambda card: (card.min_price_cents is None, card.min_price_cents or 0, card.event.title))
    elif sort == "price_desc":
        cards.sort(key=lambda card: (card.min_price_cents is None, -(card.min_price_cents or 0), card.event.title))
    elif sort == "title":
        cards.sort(key=lambda card: card.event.title)
    else:
        cards.sort(
            key=lambda card: (
                card.event.status == "ended" or not card.has_future_showtime,
                card.next_start_at or "9999",
                card.event.id,
            )
        )
    return cards


def get_event(conn: sqlite3.Connection, event_id: int) -> Event | None:
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return _row_to_event(row) if row else None


def list_showtimes(conn: sqlite3.Connection, event_id: int) -> tuple[Showtime, ...]:
    rows = conn.execute(
        "SELECT * FROM showtimes WHERE event_id = ? ORDER BY start_at ASC, id ASC",
        (event_id,),
    ).fetchall()
    tiers = conn.execute(
        """
        SELECT t.* FROM ticket_tiers t
        JOIN showtimes s ON s.id = t.showtime_id
        WHERE s.event_id = ?
        ORDER BY t.showtime_id ASC, t.id ASC
        """,
        (event_id,),
    ).fetchall()
    grouped: dict[int, list[TicketTier]] = {}
    for row in tiers:
        grouped.setdefault(row["showtime_id"], []).append(_row_to_tier(row))
    return tuple(
        Showtime(
            id=row["id"],
            event_id=row["event_id"],
            start_at=row["start_at"],
            venue=row["venue"],
            tiers=tuple(grouped.get(row["id"], [])),
        )
        for row in rows
    )


def get_event_detail(
    conn: sqlite3.Connection,
    event_id: int,
    *,
    now: datetime | None = None,
) -> EventDetail | None:
    event = get_event(conn, event_id)
    if not event:
        return None
    return EventDetail(
        event=event,
        showtimes=list_showtimes(conn, event_id),
        now_iso=to_iso(now or utc_now()),
    )


def get_tier_context(conn: sqlite3.Connection, tier_id: int) -> TierContext | None:
    row = conn.execute(
        """
        SELECT t.id AS tier_id, t.showtime_id, t.name AS tier_name, t.price_cents,
               t.stock_total, t.stock_sold, t.per_order_limit,
               s.start_at, s.venue AS showtime_venue, s.event_id,
               e.title, e.category, e.city, e.venue AS event_venue, e.summary,
               e.notice, e.status
        FROM ticket_tiers t
        JOIN showtimes s ON s.id = t.showtime_id
        JOIN events e ON e.id = s.event_id
        WHERE t.id = ?
        """,
        (tier_id,),
    ).fetchone()
    if not row:
        return None
    tier = TicketTier(
        id=row["tier_id"],
        showtime_id=row["showtime_id"],
        name=row["tier_name"],
        price_cents=row["price_cents"],
        stock_total=row["stock_total"],
        stock_sold=row["stock_sold"],
        per_order_limit=row["per_order_limit"],
    )
    showtime = Showtime(
        id=row["showtime_id"],
        event_id=row["event_id"],
        start_at=row["start_at"],
        venue=row["showtime_venue"],
        tiers=(tier,),
    )
    event = Event(
        id=row["event_id"],
        title=row["title"],
        category=row["category"],
        city=row["city"],
        venue=row["event_venue"],
        summary=row["summary"],
        notice=row["notice"],
        status=row["status"],
    )
    return TierContext(tier=tier, showtime=showtime, event=event)


def get_tier_contexts(conn: sqlite3.Connection, tier_ids: list[int]) -> list[TierContext]:
    """按 tier_id 升序返回，用于下单时统一顺序加锁。"""

    contexts: list[TierContext] = []
    for tier_id in sorted(set(tier_ids)):
        context = get_tier_context(conn, tier_id)
        if context is None:
            return []
        contexts.append(context)
    return contexts


def list_filter_options(conn: sqlite3.Connection) -> tuple[list[str], list[str]]:
    categories = [row["category"] for row in conn.execute("SELECT DISTINCT category FROM events ORDER BY category")]
    cities = [row["city"] for row in conn.execute("SELECT DISTINCT city FROM events ORDER BY city")]
    return categories, cities
