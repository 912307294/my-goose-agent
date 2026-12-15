"""全局配置：从环境变量 / .env 读取，不在代码中写死密钥。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _path_env(name: str, default: str) -> Path:
    raw = os.getenv(name, "").strip()
    path = Path(raw) if raw else Path(default)
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


@dataclass(frozen=True)
class Settings:
    db_path: Path
    order_pending_ttl_minutes: int
    max_qty_per_tier: int
    seed_on_start: bool
    openai_api_key: str


def get_settings() -> Settings:
    """每次调用都重新读取环境变量，便于测试注入临时配置。"""

    return Settings(
        db_path=_path_env("DB_PATH", "data/booking.db"),
        order_pending_ttl_minutes=max(1, _int_env("ORDER_PENDING_TTL_MINUTES", 15)),
        max_qty_per_tier=max(1, _int_env("MAX_QTY_PER_TIER", 3)),
        seed_on_start=_bool_env("SEED_ON_START", True),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
    )
