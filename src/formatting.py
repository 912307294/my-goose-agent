"""纯格式化 / 校验工具（不依赖 streamlit，service 与 UI 均可复用）。"""

from __future__ import annotations

import re

ORDER_NO_PATTERN = re.compile(r"^TB\d{8}-[A-Z0-9]{6}$")
PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")


def normalize_phone(raw: str | None) -> str:
    return re.sub(r"[\s-]", "", raw or "")


def mask_phone(phone: str) -> str:
    if len(phone) >= 7:
        return f"{phone[:3]}****{phone[-4:]}"
    return phone


def format_money(cents: int | None) -> str:
    if cents is None:
        return "--"
    return f"¥{cents / 100:,.2f}"
