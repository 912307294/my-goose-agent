"""订单确认：核对明细、填写购买人信息、勾选须知后生成待支付订单。"""

from __future__ import annotations

import uuid

import streamlit as st

from src.errors import BookingError
from src.formatting import PHONE_PATTERN, normalize_phone
from src.services import booking
from src.ui import common
from src.timeutils import format_shanghai


def _read_int(name: str) -> int | None:
    raw = st.query_params.get(name)
    if raw is None:
        return None
    raw = str(raw).strip()
    return int(raw) if raw.isdigit() else None


def render() -> None:
    st.title("🧾 订单确认")

    tier_id = _read_int("tier_id")
    if tier_id is None:
        st.warning("请先选择票档后再提交订单。")
        common.back_to_list_button()
        return

    try:
        context = booking.get_tier_context(tier_id)
    except BookingError as exc:
        st.error(exc.detail)
        common.back_to_list_button()
        return

    max_qty = booking.max_purchasable(context)
    if max_qty <= 0:
        st.error("该票档已售罄或暂不可售，请返回详情页重新选择。")
        common.back_to_list_button()
        return

    requested = _read_int("qty") or 1
    quantity = min(max(requested, 1), max_qty)
    if quantity != requested:
        st.caption(f"数量已按可购上限调整为 {quantity} 张。")
    total_cents = context.tier.price_cents * quantity

    with st.container(border=True):
        st.markdown(f"#### {context.event.title}")
        st.caption(f"{context.event.category} · {context.event.city} · {context.showtime.venue}")
        left, right = st.columns([3, 2])
        with left:
            st.write(f"**场次**：{format_shanghai(context.showtime.start_at, with_weekday=True)}")
            st.write(f"**票档**：{context.tier.name}")
            st.write(f"**单价 × 数量**：{common.money(context.tier.price_cents)} × {quantity}")
        with right:
            st.caption("应付总额（整数分存储）")
            st.markdown(f"## {common.money(total_cents)}")
            st.caption(f"总额：{total_cents} 分")

    with st.expander("购票须知", expanded=True):
        st.text(context.event.notice)

    st.divider()

    errors: list[str] = []
    with st.form("checkout_form"):
        name = st.text_input("取票人姓名", key="buyer_name", placeholder="请输入真实姓名")
        phone = st.text_input("手机号", key="buyer_phone", placeholder="11 位手机号")
        agree = st.checkbox("我已阅读并同意购票须知与演示说明", key="agree_notice")
        submitted = st.form_submit_button("提交订单", type="primary")

    if submitted:
        clean_name = name.strip()
        clean_phone = normalize_phone(phone)
        if not clean_name:
            errors.append("请填写取票人姓名")
        elif len(clean_name) > 40:
            errors.append("姓名不能超过 40 个字符")
        if not PHONE_PATTERN.fullmatch(clean_phone):
            errors.append("请输入 11 位有效手机号（以 1 开头）")
        if not agree:
            errors.append("请先勾选同意购票须知")

        if errors:
            for message in errors:
                st.error(message)
        else:
            token_key = f"checkout_token:{tier_id}:{quantity}"
            token = st.session_state.get(token_key) or uuid.uuid4().hex
            st.session_state[token_key] = token
            try:
                order = booking.create_order(
                    [(tier_id, quantity)],
                    buyer_name=clean_name,
                    buyer_phone=clean_phone,
                    idempotency_key=token,
                )
            except BookingError as exc:
                st.error(exc.detail)
            else:
                st.session_state.pop(token_key, None)
                common.add_session_order(order.order_no)
                common.goto_payment(order.order_no)

    common.back_to_list_button(key="checkout_back")
