"""种子数据：8 个条目，覆盖演出 / 电影 / 景区、上海 / 北京 / 杭州。

幂等策略：依赖各表自然键唯一约束 + INSERT OR IGNORE；同一天重复执行不会产生重复数据。
CLI：
    python -m src.db.seed          # 幂等补齐
    python -m src.db.seed --reset  # 清空后重建
"""

from __future__ import annotations

import argparse
from typing import Any

from src.db.connection import connect, immediate_transaction, initialize_database
from src.timeutils import shanghai_datetime, to_iso

DEFAULT_NOTICE = (
    "1. 本系统为演示项目，所有订单均为模拟订单，不产生真实出票与扣款。\n"
    "2. 请于开场前 30 分钟到达场馆，凭订单号入场。\n"
    "3. 单笔订单每个票档限购 3 张，下单后请在 15 分钟内完成支付。\n"
    "4. 票品一经售出，除场次取消外不支持退换。"
)

# tier: (名称, 单价分, 总库存, 已售数量, 每人限购)
SEED_EVENTS: list[dict[str, Any]] = [
    {
        "title": "星河回声·沉浸式音乐会",
        "category": "演出",
        "city": "上海",
        "venue": "梅赛德斯-奔驰文化中心",
        "summary": "以星空投影与全景声场打造的沉浸式音乐会，90 分钟连续演出，适合首次观演的乐迷。",
        "notice": DEFAULT_NOTICE,
        "status": "on_sale",
        "showtimes": [
            {
                "offset_days": 3,
                "time": "19:30",
                "venue": "梅赛德斯-奔驰文化中心",
                "tiers": [
                    ("内场 VIP 区", 88000, 60, 12, 3),
                    ("看台 A 区", 58000, 100, 100, 3),
                    ("看台 B 区", 38000, 120, 5, 3),
                ],
            },
            {
                "offset_days": 14,
                "time": "19:30",
                "venue": "梅赛德斯-奔驰文化中心",
                "tiers": [
                    ("内场 VIP 区", 88000, 60, 20, 3),
                    ("看台 A 区", 58000, 100, 30, 3),
                    ("看台 B 区", 38000, 120, 40, 3),
                ],
            },
        ],
    },
    {
        "title": "午夜列车·悬疑话剧",
        "category": "演出",
        "city": "北京",
        "venue": "首都剧场",
        "summary": "改编自经典密室推理的舞台剧，三幕结构、全场 120 分钟，含中场休息 15 分钟。",
        "notice": DEFAULT_NOTICE,
        "status": "on_sale",
        "showtimes": [
            {
                "offset_days": 3,
                "time": "19:30",
                "venue": "首都剧场",
                "tiers": [
                    ("池座", 38000, 80, 20, 3),
                    ("一楼中区", 28000, 100, 10, 3),
                    ("二楼后区", 18000, 120, 40, 3),
                ],
            },
            {
                "offset_days": 7,
                "time": "19:30",
                "venue": "首都剧场",
                "tiers": [
                    ("池座", 38000, 80, 8, 3),
                    ("一楼中区", 28000, 100, 5, 3),
                    ("二楼后区", 18000, 120, 6, 3),
                ],
            },
            {
                "offset_days": 14,
                "time": "19:30",
                "venue": "首都剧场",
                "tiers": [
                    ("池座", 38000, 80, 0, 3),
                    ("一楼中区", 28000, 100, 0, 3),
                    ("二楼后区", 18000, 120, 0, 3),
                ],
            },
        ],
    },
    {
        "title": "《深海来信》IMAX 特别放映",
        "category": "电影",
        "city": "上海",
        "venue": "百丽宫影城（环贸店）",
        "summary": "深海纪录片 IMAX 特别放映场，含 15 分钟映后主创访谈录像，仅此一场。",
        "notice": "1. 本系统为演示项目，订单与支付均为模拟。\n2. 电影票需对号入座，请提前 15 分钟入场。\n3. 单笔订单每个票档限购 3 张。",
        "status": "on_sale",
        "showtimes": [
            {
                "offset_days": 7,
                "time": "20:00",
                "venue": "百丽宫影城（环贸店）IMAX 厅",
                "tiers": [
                    ("IMAX 激光厅", 12000, 120, 30, 3),
                    ("杜比全景声厅", 9000, 80, 80, 3),
                    ("普通厅", 6000, 100, 40, 3),
                ],
            }
        ],
    },
    {
        "title": "《城市之光》数字修复版",
        "category": "电影",
        "city": "杭州",
        "venue": "西湖文化广场影院",
        "summary": "经典默片 4K 数字修复版，现场钢琴配乐，两场限量放映。",
        "notice": "1. 本系统为演示项目，订单与支付均为模拟。\n2. 默片专场谢绝 12 岁以下观众入场。\n3. 单笔订单每个票档限购 3 张。",
        "status": "on_sale",
        "showtimes": [
            {
                "offset_days": 3,
                "time": "18:30",
                "venue": "西湖文化广场影院 1 号厅",
                "tiers": [
                    ("情侣座", 8000, 40, 40, 3),
                    ("普通座", 5000, 80, 80, 3),
                    ("早鸟座", 3500, 60, 60, 3),
                ],
            },
            {
                "offset_days": 14,
                "time": "18:30",
                "venue": "西湖文化广场影院 1 号厅",
                "tiers": [
                    ("情侣座", 8000, 40, 5, 3),
                    ("普通座", 5000, 80, 10, 3),
                    ("早鸟座", 3500, 60, 0, 3),
                ],
            },
        ],
    },
    {
        "title": "西湖夜游·画舫船票",
        "category": "景区",
        "city": "杭州",
        "venue": "西湖游船码头",
        "summary": "夜游西湖约 60 分钟，含讲解与茶水，途经三潭印月、雷峰塔夜景。",
        "notice": "1. 本系统为演示项目，订单与支付均为模拟。\n2. 请提前 20 分钟到码头取票，过时不候。\n3. 单笔订单每个票档限购 3 张。",
        "status": "on_sale",
        "showtimes": [
            {
                "offset_days": 3,
                "time": "19:00",
                "venue": "西湖游船码头",
                "tiers": [
                    ("甲板观景票", 22800, 50, 10, 3),
                    ("舱内票", 16800, 80, 20, 3),
                    ("亲子套票", 29900, 30, 0, 3),
                ],
            },
            {
                "offset_days": 7,
                "time": "19:00",
                "venue": "西湖游船码头",
                "tiers": [
                    ("甲板观景票", 22800, 50, 2, 3),
                    ("舱内票", 16800, 80, 5, 3),
                    ("亲子套票", 29900, 30, 1, 3),
                ],
            },
        ],
    },
    {
        "title": "云端观景台·日落场",
        "category": "景区",
        "city": "上海",
        "venue": "环球金融中心观光厅",
        "summary": "限时日落观景场，含一杯饮品，可俯瞰黄浦江两岸天际线。",
        "notice": "1. 本系统为演示项目，订单与支付均为模拟。\n2. 观景台可能因天气临时关闭，届时可改期。\n3. 单笔订单每个票档限购 3 张。",
        "status": "upcoming",
        "showtimes": [
            {
                "offset_days": 7,
                "time": "17:30",
                "venue": "环球金融中心 100 层",
                "tiers": [
                    ("成人票", 18000, 120, 0, 3),
                    ("学生票", 12000, 80, 0, 3),
                    ("亲子票", 26000, 40, 0, 3),
                ],
            },
            {
                "offset_days": 14,
                "time": "17:30",
                "venue": "环球金融中心 100 层",
                "tiers": [
                    ("成人票", 18000, 120, 0, 3),
                    ("学生票", 12000, 80, 0, 3),
                    ("亲子票", 26000, 40, 0, 3),
                ],
            },
        ],
    },
    {
        "title": "冬日回声·室内乐专场",
        "category": "演出",
        "city": "北京",
        "venue": "中山音乐堂",
        "summary": "弦乐四重奏与钢琴合作的冬日主题室内乐专场，含导赏。",
        "notice": DEFAULT_NOTICE,
        "status": "ended",
        "showtimes": [
            {
                "offset_days": -5,
                "time": "19:30",
                "venue": "中山音乐堂",
                "tiers": [
                    ("贵宾席", 48000, 40, 40, 3),
                    ("一楼席", 38000, 80, 78, 3),
                    ("二楼席", 28000, 60, 60, 3),
                ],
            },
            {
                "offset_days": -2,
                "time": "19:30",
                "venue": "中山音乐堂",
                "tiers": [
                    ("贵宾席", 48000, 40, 40, 3),
                    ("一楼席", 38000, 80, 80, 3),
                    ("二楼席", 28000, 60, 59, 3),
                ],
            },
        ],
    },
    {
        "title": "长城晨光徒步",
        "category": "景区",
        "city": "北京",
        "venue": "慕田峪长城",
        "summary": "清晨出发的长城徒步活动，含往返接驳、讲解与早餐包。",
        "notice": "1. 本系统为演示项目，订单与支付均为模拟。\n2. 活动遇雨取消并全额退款（演示环境除外）。\n3. 单笔订单每个票档限购 3 张。",
        "status": "on_sale",
        "showtimes": [
            {
                "offset_days": 3,
                "time": "06:30",
                "venue": "慕田峪长城游客中心",
                "tiers": [
                    ("成人票", 12000, 100, 10, 3),
                    ("学生票", 8000, 50, 50, 3),
                    ("亲子票", 20000, 30, 0, 3),
                ],
            },
            {
                "offset_days": 14,
                "time": "06:30",
                "venue": "慕田峪长城游客中心",
                "tiers": [
                    ("成人票", 12000, 100, 3, 3),
                    ("学生票", 8000, 50, 8, 3),
                    ("亲子票", 20000, 30, 1, 3),
                ],
            },
        ],
    },
]


def seed_database(db_path: str | None = None) -> dict[str, int]:
    """幂等写入种子数据，返回本次新插入的行数统计。"""

    stats = {"events": 0, "showtimes": 0, "ticket_tiers": 0}
    with connect(db_path) as conn:
        with immediate_transaction(conn):
            for event in SEED_EVENTS:
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO events
                        (title, category, city, venue, summary, notice, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event["title"],
                        event["category"],
                        event["city"],
                        event["venue"],
                        event["summary"],
                        event["notice"],
                        event["status"],
                    ),
                )
                stats["events"] += max(cursor.rowcount, 0)
                row = conn.execute(
                    "SELECT id FROM events WHERE title = ? AND category = ? AND city = ? AND venue = ?",
                    (event["title"], event["category"], event["city"], event["venue"]),
                ).fetchone()
                event_id = row["id"]

                for showtime in event["showtimes"]:
                    start_at = to_iso(shanghai_datetime(showtime["offset_days"], showtime["time"]))
                    cursor = conn.execute(
                        "INSERT OR IGNORE INTO showtimes (event_id, start_at, venue) VALUES (?, ?, ?)",
                        (event_id, start_at, showtime["venue"]),
                    )
                    stats["showtimes"] += max(cursor.rowcount, 0)
                    showtime_row = conn.execute(
                        "SELECT id FROM showtimes WHERE event_id = ? AND start_at = ?",
                        (event_id, start_at),
                    ).fetchone()
                    showtime_id = showtime_row["id"]

                    for name, price, stock_total, stock_sold, limit in showtime["tiers"]:
                        cursor = conn.execute(
                            """
                            INSERT OR IGNORE INTO ticket_tiers
                                (showtime_id, name, price_cents, stock_total, stock_sold, per_order_limit)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (showtime_id, name, price, stock_total, stock_sold, limit),
                        )
                        stats["ticket_tiers"] += max(cursor.rowcount, 0)
    return stats


def reset_database(db_path: str | None = None) -> dict[str, int]:
    """清空业务数据（保留表结构）后重新写入种子数据。"""

    with connect(db_path) as conn:
        with immediate_transaction(conn):
            conn.execute("DELETE FROM order_items")
            conn.execute("DELETE FROM orders")
            conn.execute("DELETE FROM ticket_tiers")
            conn.execute("DELETE FROM showtimes")
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('events', 'showtimes', 'ticket_tiers', 'orders', 'order_items')")
    return seed_database(db_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="初始化票务演示数据库")
    parser.add_argument("--reset", action="store_true", help="先清空业务数据再写入种子数据")
    parser.add_argument("--db", default=None, help="数据库路径（默认读取 DB_PATH）")
    args = parser.parse_args()

    initialize_database(args.db, seed=False)
    stats = reset_database(args.db) if args.reset else seed_database(args.db)
    action = "重置" if args.reset else "幂等初始化"
    print(
        f"{action}完成：events +{stats['events']}，showtimes +{stats['showtimes']}，"
        f"ticket_tiers +{stats['ticket_tiers']}"
    )


if __name__ == "__main__":
    main()
