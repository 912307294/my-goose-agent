"""应用入口：初始化数据库 + st.navigation 路由，不含业务逻辑。"""

from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="Goose 票务 · 网上订票系统",
    page_icon="🎫",
    layout="wide",
)

from src.ui import router  # noqa: E402
from src.ui.bootstrap import ensure_database_ready  # noqa: E402

ensure_database_ready()

with st.sidebar:
    st.markdown("## 🎫 Goose 票务")
    st.caption("演出 / 电影 / 景区 · 通用票务 MVP")
    if st.button("票务列表", key="nav_tickets", width="stretch"):
        router.goto("tickets")
    if st.button("我的订单", key="nav_orders", width="stretch"):
        router.goto("orders")
    st.divider()
    st.caption("演示系统：模拟支付，不产生真实扣款。")
    st.caption("AI 助手与联网检索本期未启用。")

navigation = st.navigation(router.build_pages(), position="hidden")
navigation.run()
