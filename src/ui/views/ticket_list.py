"""票务列表：关键词 / 品类 / 城市筛选与排序。"""

from __future__ import annotations

import streamlit as st

from src.repositories.events import SORT_OPTIONS
from src.services import catalog
from src.ui import common

FILTER_DEFAULTS = {
    "filter_keyword": "",
    "filter_category": "全部",
    "filter_city": "全部",
    "filter_sort": "最近场次",
}
SORT_CHOICES = {label: key for key, label in SORT_OPTIONS.items()}


def _reset_filters() -> None:
    for key, value in FILTER_DEFAULTS.items():
        st.session_state[key] = value


def _filters_active() -> bool:
    return any(st.session_state.get(key, value) != value for key, value in FILTER_DEFAULTS.items())


def _render_card(card) -> None:
    event = card.event
    label, tone = common.event_status_label(event.status, sold_out=card.sold_out)
    with st.container(border=True):
        left, right = st.columns([4.2, 1.6])
        with left:
            st.markdown(f"#### {event.title}")
            common.badge(label, tone)
            st.caption(f"{event.category} · {event.city} · {event.venue}")
            st.write(event.summary)
        with right:
            st.caption("最近场次")
            next_text = common.fmt_dt(card.next_start_at, with_weekday=True) if card.next_start_at else "暂无场次"
            st.markdown(f"**{next_text}**")
            st.caption("起售价")
            st.markdown(f"### {common.money(card.min_price_cents)}")
            if st.button("查看详情", key=f"view_event_{event.id}", type="primary", width="stretch"):
                common.goto_detail(event.id)


def render() -> None:
    st.title("🎫 票务列表")
    st.caption("演出 / 电影 / 景区通用票务演示，下单与支付均为模拟流程。")

    categories, cities = catalog.filter_options()
    filter_cols = st.columns([2.2, 1, 1, 1.4])
    filter_cols[0].text_input(
        "关键词",
        key="filter_keyword",
        placeholder="搜索标题、场馆或城市",
    )
    filter_cols[1].selectbox("品类", ["全部", *categories], key="filter_category")
    filter_cols[2].selectbox("城市", ["全部", *cities], key="filter_city")
    filter_cols[3].selectbox("排序", list(SORT_CHOICES), key="filter_sort")

    category = st.session_state["filter_category"]
    city = st.session_state["filter_city"]
    cards = catalog.list_events(
        keyword=st.session_state["filter_keyword"],
        category=None if category == "全部" else category,
        city=None if city == "全部" else city,
        sort=SORT_CHOICES[st.session_state["filter_sort"]],
    )

    if not cards:
        st.info("没有找到符合条件的票务，试试清空筛选或更换关键词。")
        st.button("清空筛选", key="clear_empty", on_click=_reset_filters)
        return

    top_left, top_right = st.columns([3, 1])
    top_left.caption(f"共 {len(cards)} 个条目")
    if _filters_active():
        top_right.button("清空筛选", key="clear_filters", on_click=_reset_filters, width="stretch")

    for card in cards:
        _render_card(card)
