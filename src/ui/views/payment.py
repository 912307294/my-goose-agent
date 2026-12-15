"""模拟支付：常驻演示声明，成功 / 失败两个入口。"""

from __future__ import annotations

import streamlit as st

from src.errors import BookingError
from src.models import ORDER_STATUS_PENDING
from src.services import booking
from src.ui import common
from src.timeutils import format_shanghai, parse_iso, utc_now

SIMULATION_NOTICE = "本页面为演示用模拟支付，不产生真实扣款。"


def _render_summary(order) -> None:
    with st.container(border=True):
        st.markdown(f"#### 订单号 {order.order_no}")
        for item in order.items:
            st.write(
                f"{item.event_title} · {format_shanghai(item.showtime_start_at, with_weekday=True)} · "
                f"{item.tier_name} × {item.quantity}"
            )
        st.caption(f"共 {order.total_quantity} 张")
        st.markdown(f"## 应付金额 {common.money(order.total_cents)}")


def render() -> None:
    st.title("💳 模拟支付")
    st.warning(f"⚠️ {SIMULATION_NOTICE}")

    order_no = st.query_params.get("order_no")
    if not order_no:
        st.info("请先在订单确认页提交订单。")
        common.back_to_list_button()
        return

    try:
        order = booking.get_order(str(order_no))
    except BookingError as exc:
        st.error(exc.detail)
        common.back_to_list_button()
        return

    _render_summary(order)

    if order.status != ORDER_STATUS_PENDING:
        st.info(f"订单当前状态为「{order.status_label}」，无需再次支付。")
        if st.button("查看订单详情", type="primary"):
            common.goto_order(order.order_no)
        return

    remaining_minutes = int((parse_iso(order.expires_at) - utc_now()).total_seconds() // 60)
    st.caption(
        f"请在 {format_shanghai(order.expires_at)} 前完成支付"
        f"（约剩 {max(remaining_minutes, 0)} 分钟，超时订单自动过期并释放库存）"
    )

    guard_key = f"pay_guard:{order.order_no}"
    done = bool(st.session_state.get(guard_key, False))
    success_col, fail_col = st.columns(2)

    if success_col.button("模拟支付成功", type="primary", disabled=done, width="stretch"):
        st.session_state[guard_key] = True
        try:
            result = booking.pay_order(order.order_no, success=True)
        except BookingError as exc:
            st.session_state[guard_key] = False
            st.error(exc.detail)
        else:
            common.add_session_order(result.order.order_no)
            common.goto_order(result.order.order_no)

    if fail_col.button("模拟支付失败", disabled=done, width="stretch"):
        st.session_state[guard_key] = True
        try:
            result = booking.pay_order(order.order_no, success=False)
        except BookingError as exc:
            st.session_state[guard_key] = False
            st.error(exc.detail)
        else:
            common.add_session_order(result.order.order_no)
            common.goto_order(result.order.order_no)

    st.caption("两个按钮分别对应验收所需的成功路径与失败路径；支付失败会释放已占用库存。")
    if st.button("暂不支付，查看订单详情", width="stretch"):
        common.goto_order(order.order_no)
