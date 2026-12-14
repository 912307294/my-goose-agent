"""页面注册与跳转。app.py 负责 st.navigation，视图层通过 goto 切换。"""

from __future__ import annotations

import streamlit as st

from src.ui.views import checkout, my_orders, order_result, payment, ticket_detail, ticket_list

PAGE_SPECS = [
    ("tickets", "票务列表", "🎫", "tickets", ticket_list.render, True),
    ("detail", "票务详情", "🎟️", "detail", ticket_detail.render, False),
    ("checkout", "订单确认", "🧾", "checkout", checkout.render, False),
    ("payment", "模拟支付", "💳", "pay", payment.render, False),
    ("order", "订单详情", "📄", "order", order_result.render, False),
    ("orders", "我的订单", "📚", "orders", my_orders.render, False),
]


def _page(spec) -> st.Page:
    key, title, icon, url_path, render, is_default = spec
    return st.Page(
        render,
        title=title,
        icon=icon,
        url_path=url_path,
        default=is_default,
    )


def build_pages() -> list[st.Page]:
    return [_page(spec) for spec in PAGE_SPECS]


def goto(key: str, query_params: dict[str, object] | None = None) -> None:
    """切换到指定页面；默认清空查询参数。"""

    spec = next((item for item in PAGE_SPECS if item[0] == key), None)
    if spec is None:
        raise KeyError(f"unknown page: {key}")
    params = {name: str(value) for name, value in (query_params or {}).items()}
    st.switch_page(_page(spec), query_params=params)
