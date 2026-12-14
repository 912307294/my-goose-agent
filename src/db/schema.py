"""建表 DDL。所有时间字段为 UTC ISO-8601 文本，金额字段为整数分。"""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    city TEXT NOT NULL,
    venue TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    notice TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'on_sale'
        CHECK (status IN ('on_sale', 'upcoming', 'ended')),
    UNIQUE (title, category, city, venue)
);

CREATE TABLE IF NOT EXISTS showtimes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    start_at TEXT NOT NULL,
    venue TEXT NOT NULL,
    UNIQUE (event_id, start_at)
);

CREATE TABLE IF NOT EXISTS ticket_tiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    showtime_id INTEGER NOT NULL REFERENCES showtimes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock_total INTEGER NOT NULL CHECK (stock_total >= 0),
    stock_sold INTEGER NOT NULL DEFAULT 0 CHECK (stock_sold >= 0),
    per_order_limit INTEGER NOT NULL DEFAULT 3 CHECK (per_order_limit > 0),
    UNIQUE (showtime_id, name)
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    idempotency_key TEXT NOT NULL UNIQUE,
    buyer_name TEXT NOT NULL,
    buyer_phone TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'paid', 'failed', 'cancelled', 'expired')),
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    paid_at TEXT,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    tier_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_cents INTEGER NOT NULL,
    subtotal_cents INTEGER NOT NULL,
    event_title TEXT NOT NULL,
    showtime_start_at TEXT NOT NULL,
    tier_name TEXT NOT NULL,
    venue TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_showtimes_event ON showtimes (event_id, start_at);
CREATE INDEX IF NOT EXISTS idx_tiers_showtime ON ticket_tiers (showtime_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (status, expires_at);
CREATE INDEX IF NOT EXISTS idx_orders_phone ON orders (buyer_phone);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items (order_id);
"""
