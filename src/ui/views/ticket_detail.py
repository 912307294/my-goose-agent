"""票务详情：场次选择、票档价格与剩余、数量步进、实时小计。"""

from __future__ import annotations

import streamlit as st

from src.config import get_settings
from src.errors import BookingError
from src.services import catalog
from src.ui import common


def _read_event_id() -> int | None:
    raw = st.query_params.get("event_id")
    if raw is None:
        return None
    raw = str(raw).strip()
    return int(raw) if raw.isdigit() else None


def _render_tiers(event, showtime) -> None:
    max_qty_setting = get_settings().max_qty_per_tier
    purchasable_event = event.status == "on_sale"

    if showtime.sold_out:
        st.warning("本场次所有票档均已售罄。")
    elif not purchasable_event:
        st.info("该条目当前不可购买，票档仅供预览。")

    for tier in showtime.tiers:
        limit = max(0, min(tier.remaining, tier.per_order_limit, max_qty_setting))
        disabled = tier.sold_out or limit <= 0 or not purchasable_event
        with st.container(border=True):
            info_col, price_col, stock_col, action_col = st.columns([2.5, 1.1, 1.3, 1.8])
            with info_col:
                suffix = "  :red-badge[售罄]" if tier.sold_out else ""
                st.markdown(f"**{tier.name}**{suffix}")
                st.caption(f"每人限购 {min(tier.per_order_limit, max_qty_setting)} 张")
            with price_col:
                st.caption("单价")
                st.markdown(f"**{common.money(tier.price_cents)}**")
            with stock_col:
                st.caption("剩余")
                st.write(f"{tier.remaining} / {tier.stock_total} 张")
            with action_col:
                quantity = st.number_input(
                    "数量",
                    min_value=1,
                    max_value=max(1, limit),
                    value=1,
                    step=1,
                    key=f"qty_{tier.id}",
                    disabled=disabled,
                    label_visibility="collapsed",
                )
                st.caption(f"小计 {common.money(tier.price_cents * int(quantity))}" if not disabled else "暂不可购买")
                if st.button(
                    "立即购买",
                    key=f"buy_{tier.id}",
                    type="primary",
                    disabled=disabled,
                    width="stretch",
                ):
                    common.goto_checkout(tier.id, int(quantity))


def render() -> None:
    event_id = _read_event_id()
    st.title("🎟️ 票务详情")
    if event_id is None:
        st.warning("请先从票务列表选择一个条目。")
        common.back_to_list_button()
        return

    try:
        detail = catalog.get_event_detail(event_id)
    except BookingError as exc:
        st.error(exc.detail)
        common.back_to_list_button()
        return

    event = detail.event
    future = detail.future_showtimes
    sold_out = bool(future) and all(item.sold_out for item in future)
    label, tone = common.event_status_label(event.status, sold_out=sold_out)

    st.subheader(event.title)
    common.badge(label, tone)
    st.caption(f"{event.category} · {event.city} · {event.venue}")
    st.write(event.summary)

    with st.expander("购票须知", expanded=False):
        st.text(event.notice)

    st.divider()
    st.markdown("#### 选择场次与票档")

    if event.status == "ended" or not future:
        st.info("该条目已结束，暂无可购场次。")
        common.back_to_list_button()
        return

    if len(future) == 1:
        selected = future[0]
        st.markdown(f"**场次**：{common.fmt_dt(selected.start_at, with_weekday=True)} · {selected.venue}")
    else:
        labels = [
            f"{common.fmt_dt(item.start_at, with_weekday=True)} · {item.venue}" for item in future
        ]
        index = st.selectbox(
            "选择场次",
            options=list(range(len(labels))),
            format_func=lambda value: labels[value],
            key=f"showtime_select_{event.id}",
        )
        selected = future[int(index) % len(future)]

    _render_tiers(event, selected)

    st.divider()
    common.back_to_list_button(key="detail_back")
