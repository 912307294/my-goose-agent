"""视图层共用的小工具：格式化、徽章、会话订单、页面跳转。"""

from __future__ import annotations

import streamlit as st

from src.formatting import format_money, mask_phone
from src.models import (
    ORDER_STATUS_CANCELLED,
    ORDER_STATUS_EXPIRED,
    ORDER_STATUS_FAILED,
    ORDER_STATUS_PAID,
    ORDER_STATUS_PENDING,
    Order,
)
from src.timeutils import format_shanghai

ORDER_STATUS_TONES = {
    ORDER_STATUS_PENDING: "orange",
    ORDER_STATUS_PAID: "green",
    ORDER_STATUS_FAILED: "red",
    ORDER_STATUS_CANCELLED: "gray",
    ORDER_STATUS_EXPIRED: "gray",
}

EVENT_STATUS_TONES = {
    "on_sale": "green",
    "upcoming": "blue",
    "ended": "gray",
}


def money(cents: int | None) -> str:
    return format_money(cents)


def fmt_dt(raw: str | None, with_weekday: bool = False) -> str:
    if not raw:
        return "--"
    return format_shanghai(raw, with_weekday=with_weekday)


def badge(label: str, tone: str) -> None:
    st.markdown(f":{tone}-badge[{label}]")


def order_badge(order: Order) -> None:
    badge(order.status_label, ORDER_STATUS_TONES.get(order.status, "gray"))


def event_status_label(status: str, sold_out: bool = False) -> tuple[str, str]:
    if status == "ended":
        return "已结束", "gray"
    if status == "upcoming":
        return "即将开售", "blue"
    if sold_out:
        return "已售罄", "red"
    return "售票中", "green"


def add_session_order(order_no: str) -> None:
    order_nos: list[str] = st.session_state.setdefault("session_order_nos", [])
    if order_no in order_nos:
        order_nos.remove(order_no)
    order_nos.insert(0, order_no)


def session_order_nos() -> list[str]:
    return list(st.session_state.get("session_order_nos", []))


def back_to_list_button(*, key: str = "back_to_list") -> None:
    from src.ui import router

    if st.button("返回票务列表", key=key):
        router.goto("tickets")


def goto_detail(event_id: int) -> None:
    from src.ui import router

    router.goto("detail", {"event_id": event_id})


def goto_checkout(tier_id: int, quantity: int) -> None:
    from src.ui import router

    router.goto("checkout", {"tier_id": tier_id, "qty": quantity})


def goto_payment(order_no: str) -> None:
    from src.ui import router

    router.goto("payment", {"order_no": order_no})


def goto_order(order_no: str) -> None:
    from src.ui import router

    router.goto("order", {"order_no": order_no})


def render_order_card(order: Order, *, key_prefix: str = "order") -> None:
    with st.container(border=True):
        left, right = st.columns([3, 1])
        with left:
            titles = "、".join(dict.fromkeys(item.event_title for item in order.items))
            st.markdown(f"**{titles or '票务订单'}**")
            st.caption(
                f"订单号 {order.order_no} · 共 {order.total_quantity} 张 · "
                f"下单时间 {fmt_dt(order.created_at)}"
            )
        with right:
            st.markdown(f"### {money(order.total_cents)}")
            order_badge(order)
        if st.button("查看订单详情", key=f"{key_prefix}_{order.order_no}"):
            goto_order(order.order_no)


def masked_phone(phone: str) -> str:
    return mask_phone(phone)
