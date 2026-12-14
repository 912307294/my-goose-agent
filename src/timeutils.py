"""UTC / Asia-Shanghai 时间工具。存储一律 UTC ISO-8601，展示统一转 Asia/Shanghai。"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
SHANGHAI = ZoneInfo("Asia/Shanghai")

WEEKDAYS_CN = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def utc_now() -> datetime:
    return datetime.now(UTC)


def to_iso(value: datetime) -> str:
    """统一写入 UTC ISO-8601（秒级精度，带 Z）。"""

    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(raw: str) -> datetime:
    value = raw.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def add_minutes(value: datetime, minutes: int) -> datetime:
    return value + timedelta(minutes=minutes)


def shanghai_now() -> datetime:
    return utc_now().astimezone(SHANGHAI)


def shanghai_today() -> date:
    return shanghai_now().date()


def shanghai_datetime(days_from_today: int, hour_minute: str) -> datetime:
    """以「上海本地日 + HH:MM」构造时间，返回带时区 datetime。"""

    hour, minute = (int(part) for part in hour_minute.split(":"))
    day = shanghai_today() + timedelta(days=days_from_today)
    return datetime.combine(day, time(hour=hour, minute=minute), tzinfo=SHANGHAI)


def format_shanghai(raw: str | datetime, with_weekday: bool = False) -> str:
    """把 UTC ISO 字符串或 datetime 展示为上海时间。"""

    value = parse_iso(raw) if isinstance(raw, str) else raw
    local = value.astimezone(SHANGHAI)
    text = local.strftime("%Y-%m-%d %H:%M")
    if with_weekday:
        text = f"{text} {WEEKDAYS_CN[local.weekday()]}"
    return text


def shanghai_date_stamp(value: datetime | None = None) -> str:
    """订单号日期段：上海时区的 YYYYMMDD。"""

    moment = (value or utc_now()).astimezone(SHANGHAI)
    return moment.strftime("%Y%m%d")
