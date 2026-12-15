"""种子数据：幂等、覆盖度、重置。"""

from __future__ import annotations

from src.db.connection import connect, initialize_database
from src.db.seed import reset_database, seed_database


def _scalar(db_path, sql: str, params=()):
    with connect(db_path) as conn:
        return conn.execute(sql, params).fetchone()[0]


def _counts(db_path) -> tuple[int, int, int]:
    return (
        _scalar(db_path, "SELECT COUNT(*) FROM events"),
        _scalar(db_path, "SELECT COUNT(*) FROM showtimes"),
        _scalar(db_path, "SELECT COUNT(*) FROM ticket_tiers"),
    )


def test_seed_is_idempotent(tmp_path, monkeypatch):
    path = tmp_path / "seed.db"
    monkeypatch.setenv("DB_PATH", str(path))
    initialize_database(path, seed=True)
    first_counts = _counts(path)

    stats = seed_database(path)
    assert stats == {"events": 0, "showtimes": 0, "ticket_tiers": 0}
    assert _counts(path) == first_counts

    assert first_counts[0] == 8
    assert first_counts[2] == first_counts[1] * 3


def test_seed_covers_required_scenarios(tmp_path, monkeypatch):
    path = tmp_path / "seed-coverage.db"
    monkeypatch.setenv("DB_PATH", str(path))
    initialize_database(path, seed=True)

    categories = {
        row[0] for row in _rows(path, "SELECT DISTINCT category FROM events")
    }
    cities = {row[0] for row in _rows(path, "SELECT DISTINCT city FROM events")}
    statuses = {row[0] for row in _rows(path, "SELECT DISTINCT status FROM events")}
    assert categories == {"演出", "电影", "景区"}
    assert len(cities) == 3
    assert {"on_sale", "upcoming", "ended"} <= statuses

    single_showtime_events = _rows(
        path,
        "SELECT event_id FROM showtimes GROUP BY event_id HAVING COUNT(*) = 1",
    )
    multi_showtime_events = _rows(
        path,
        "SELECT event_id FROM showtimes GROUP BY event_id HAVING COUNT(*) >= 2",
    )
    assert single_showtime_events
    assert multi_showtime_events

    sold_out_showtimes = _rows(
        path,
        """
        SELECT showtime_id FROM ticket_tiers
        GROUP BY showtime_id
        HAVING SUM(CASE WHEN stock_sold >= stock_total THEN 1 ELSE 0 END) = COUNT(*)
        """,
    )
    partial_sold_out_tiers = _rows(
        path,
        "SELECT id FROM ticket_tiers WHERE stock_sold > 0 AND stock_sold < stock_total",
    )
    assert sold_out_showtimes
    assert partial_sold_out_tiers

    tiers_per_showtime = _rows(
        path,
        "SELECT showtime_id FROM ticket_tiers GROUP BY showtime_id HAVING COUNT(*) <> 3",
    )
    assert tiers_per_showtime == []


def test_reset_rebuilds_seed_data(tmp_path, monkeypatch):
    path = tmp_path / "seed-reset.db"
    monkeypatch.setenv("DB_PATH", str(path))
    initialize_database(path, seed=True)
    original_counts = _counts(path)

    with connect(path) as conn:
        conn.execute(
            """
            INSERT INTO orders
                (order_no, idempotency_key, buyer_name, buyer_phone, status,
                 total_cents, created_at, updated_at, paid_at, expires_at)
            VALUES ('TB20261214-ABC123', 'reset-key', '测试', '13800000000', 'pending',
                    1000, '2026-12-14T00:00:00Z', '2026-12-14T00:00:00Z', NULL,
                    '2026-12-14T00:15:00Z')
            """
        )

    stats = reset_database(path)
    assert stats["events"] > 0
    assert _counts(path) == original_counts
    assert _scalar(path, "SELECT COUNT(*) FROM orders") == 0


def _rows(db_path, sql: str, params=()):
    with connect(db_path) as conn:
        return conn.execute(sql, params).fetchall()
