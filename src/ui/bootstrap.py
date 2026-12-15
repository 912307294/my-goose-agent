"""应用启动时的数据库初始化（只执行一次）。"""

from __future__ import annotations

import streamlit as st

from src.config import get_settings
from src.db.connection import initialize_database


@st.cache_resource(show_spinner=False)
def _initialize() -> str:
    settings = get_settings()
    initialize_database(settings.db_path, seed=settings.seed_on_start)
    return str(settings.db_path)


def ensure_database_ready() -> str:
    return _initialize()
