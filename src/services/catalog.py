"""票务浏览服务。"""

from __future__ import annotations

from src.db.connection import connect
from src.errors import NotFoundError
from src.models import EventCard, EventDetail
from src.repositories import events as events_repo


def list_events(
    *,
    keyword: str = "",
    category: str | None = None,
    city: str | None = None,
    sort: str = "soonest",
    db_path: str | None = None,
) -> list[EventCard]:
    with connect(db_path) as conn:
        return events_repo.list_events(
            conn,
            keyword=keyword,
            category=category,
            city=city,
            sort=sort,
        )


def get_event_detail(event_id: int, *, db_path: str | None = None) -> EventDetail:
    with connect(db_path) as conn:
        detail = events_repo.get_event_detail(conn, event_id)
    if detail is None:
        raise NotFoundError("票务条目不存在或已下架")
    return detail


def filter_options(*, db_path: str | None = None) -> tuple[list[str], list[str]]:
    with connect(db_path) as conn:
        return events_repo.list_filter_options(conn)
