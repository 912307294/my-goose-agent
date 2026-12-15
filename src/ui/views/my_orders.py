"""我的订单：订单号 + 手机号查询，以及本会话订单列表。"""

from __future__ import annotations

import streamlit as st

from src.errors import BookingError
from src.formatting import ORDER_NO_PATTERN, PHONE_PATTERN, normalize_phone
from src.services import booking
from src.ui import common


def render() -> None:
    st.title("📚 我的订单")
    st.caption("支持订单号 + 手机号查询；下方展示本会话创建或查询过的订单。")

    with st.form("order_lookup_form"):
        left, right = st.columns(2)
        order_no_input = left.text_input("订单号", placeholder="TB20261214-8F3K2Q")
        phone_input = right.text_input("手机号", placeholder="11 位手机号")
        submitted = st.form_submit_button("查询订单", type="primary")

    if submitted:
        order_no = order_no_input.strip().upper()
        phone = normalize_phone(phone_input)
        if not order_no:
            st.error("请输入订单号")
        elif not ORDER_NO_PATTERN.fullmatch(order_no):
            st.error("订单号格式不正确，应形如 TB20261214-8F3K2Q")
        elif not PHONE_PATTERN.fullmatch(phone):
            st.error("手机号格式不正确，请输入 11 位手机号")
        else:
            try:
                found = booking.find_order(order_no, phone)
            except BookingError as exc:
                st.error(exc.detail)
            else:
                if found is None:
                    st.info("查无订单，请核对订单号与手机号。")
                else:
                    st.success("已找到订单")
                    common.add_session_order(found.order_no)
                    common.render_order_card(found, key_prefix="lookup")

    st.divider()
    st.subheader("本会话订单")
    order_nos = common.session_order_nos()
    if not order_nos:
        st.info("本会话还没有订单，去「票务列表」挑选心仪的票档吧。")
        return

    for order_no in order_nos:
        try:
            order = booking.get_order(order_no)
        except BookingError:
            continue
        common.render_order_card(order, key_prefix="session")
