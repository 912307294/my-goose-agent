"""订单详情 / 支付结果：状态、快照、金额、时间，待支付可继续支付或取消。"""

from __future__ import annotations

import streamlit as st

from src.errors import BookingError
from src.models import (
    ORDER_STATUS_CANCELLED,
    ORDER_STATUS_EXPIRED,
    ORDER_STATUS_FAILED,
    ORDER_STATUS_PAID,
    ORDER_STATUS_PENDING,
)
from src.services import booking
from src.ui import common


def _status_banner(order) -> None:
    if order.status == ORDER_STATUS_PAID:
        st.success("支付成功，订单已确认（演示环境不产生真实出票）。")
    elif order.status == ORDER_STATUS_PENDING:
        st.warning("订单待支付，请在有效期内完成模拟支付。")
    elif order.status == ORDER_STATUS_FAILED:
        st.error("模拟支付失败，已释放占用库存，可重新下单。")
    elif order.status == ORDER_STATUS_CANCELLED:
        st.info("订单已取消，库存已释放。")
    elif order.status == ORDER_STATUS_EXPIRED:
        st.info("订单已超时失效，库存已释放。")


def _item_rows(order) -> list[dict[str, object]]:
    return [
        {
            "票务": item.event_title,
            "场次": common.fmt_dt(item.showtime_start_at, with_weekday=True),
            "票档": item.tier_name,
            "数量": item.quantity,
            "单价": common.money(item.unit_price_cents),
            "小计": common.money(item.subtotal_cents),
            "场馆": item.venue,
        }
        for item in order.items
    ]


def render() -> None:
    st.title("📄 订单详情")

    order_no = st.query_params.get("order_no")
    if not order_no:
        st.warning("缺少订单号，请从「我的订单」进入。")
        common.back_to_list_button()
        return

    try:
        order = booking.get_order(str(order_no))
    except BookingError as exc:
        st.error(exc.detail)
        common.back_to_list_button()
        return

    _status_banner(order)
    common.order_badge(order)

    with st.container(border=True):
        left, right = st.columns(2)
        with left:
            st.write(f"**订单号**：{order.order_no}")
            st.write(f"**取票人**：{order.buyer_name}")
            st.write(f"**手机号**：{common.masked_phone(order.buyer_phone)}")
            st.write(f"**下单时间**：{common.fmt_dt(order.created_at)}")
        with right:
            st.write(f"**订单状态**：{order.status_label}")
            st.write(f"**支付时间**：{common.fmt_dt(order.paid_at)}")
            st.write(f"**支付截止**：{common.fmt_dt(order.expires_at)}")
            st.write(f"**订单总额**：{common.money(order.total_cents)}")

    st.markdown("#### 订单明细")
    st.dataframe(_item_rows(order), hide_index=True, width="stretch")
    st.markdown(f"### 合计 {common.money(order.total_cents)}（{order.total_cents} 分）")

    st.divider()
    if order.status == ORDER_STATUS_PENDING:
        pay_col, cancel_col, _ = st.columns([1.4, 1.4, 3])
        if pay_col.button("继续支付", type="primary", width="stretch"):
            common.goto_payment(order.order_no)
        if cancel_col.button("取消订单", width="stretch"):
            try:
                booking.cancel_order(order.order_no)
            except BookingError as exc:
                st.error(exc.detail)
            else:
                st.rerun()

    action_cols = st.columns([1.3, 1.3, 3])
    if action_cols[0].button("我的订单", key="order_go_orders", width="stretch"):
        from src.ui import router

        router.goto("orders")
    common.back_to_list_button(key="order_back")

    st.caption("提示：以上信息为下单时的快照，票务内容或价格后续调整不会影响本订单。")
