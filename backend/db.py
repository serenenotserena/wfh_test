"""Database layer — connection pool, schema, seed data, and all queries.

Follows the app's convention of keeping schema + queries together with no
migration framework: `init_db()` creates the tables at startup and seeds
sample data the first time the database is empty.

The dashboard KPIs are computed in `summary()`.
"""

import calendar
import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import asyncpg

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://sales:sales@localhost:5442/sales"
)

# Malaysia is UTC+8 all year. The server runs in UTC, so we can't use date.today().
MALAYSIA_TIME = timezone(timedelta(hours=8))


def today_in_malaysia():
    return datetime.now(MALAYSIA_TIME).date()


# Shared connection pool, set by init_db().
pool: asyncpg.Pool | None = None

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sales (
    id           SERIAL PRIMARY KEY,
    sale_date    DATE          NOT NULL,
    product      TEXT          NOT NULL,
    category     TEXT          NOT NULL,
    channel      TEXT          NOT NULL,          -- 'online' | 'in_store'
    quantity     INTEGER       NOT NULL,
    unit_price   NUMERIC(10,2) NOT NULL,
    discount_pct NUMERIC(5,2)  NOT NULL DEFAULT 0,
    status       TEXT          NOT NULL DEFAULT 'completed',  -- 'completed' | 'refunded'
    created_at   TIMESTAMPTZ   NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS monthly_targets (
    id            SERIAL PRIMARY KEY,
    month         TEXT          NOT NULL UNIQUE,   -- 'YYYY-MM'
    target_amount NUMERIC(12,2) NOT NULL
);
"""


async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10)
    async with pool.acquire() as conn:
        await conn.execute(SCHEMA_SQL)
        await seed_if_empty(conn)


async def close_db():
    if pool is not None:
        await pool.close()


# --------------------------------------------------------------------------- #
# Revenue helper
# --------------------------------------------------------------------------- #

def _line_net(r):
    """Net revenue for a single sale line."""
    price = r["quantity"] * r["unit_price"]
    discount = price * r["discount_pct"] / 100
    return float(price - discount)


# --------------------------------------------------------------------------- #
# Filters
# --------------------------------------------------------------------------- #

def _build_filters(month, category, channel):
    """Return (where_sql, params) for the shared sales filters."""
    clauses, params = [], []
    if month:
        params.append(month)
        clauses.append(f"to_char(sale_date, 'YYYY-MM') = ${len(params)}")
    if category:
        params.append(category)
        clauses.append(f"category = ${len(params)}")
    if channel:
        params.append(channel)
        clauses.append(f"channel = ${len(params)}")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


# --------------------------------------------------------------------------- #
# Summary KPIs
# --------------------------------------------------------------------------- #

async def summary(conn, month=None, category=None, channel=None):
    where, params = _build_filters(month, category, channel)

    # Refunded sales are not revenue or orders.
    if where:
        where = where + " AND status = 'completed'"
    else:
        where = "WHERE status = 'completed'"

    rows = await conn.fetch(f"SELECT * FROM sales {where}", *params)

    # Totals
    total_revenue = 0.0
    order_count = 0
    for r in rows:
        total_revenue += _line_net(r)
        order_count += 1

    aov = total_revenue / order_count if order_count else 0.0

    # Revenue by category
    by_category = {}
    for r in rows:
        category_name = r["category"]
        if category_name not in by_category:
            by_category[category_name] = 0.0
        by_category[category_name] += _line_net(r)

    # Revenue by channel
    by_channel = {"online": 0.0, "in_store": 0.0}
    for r in rows:
        ch = r["channel"]
        if ch == "in_store":
            by_channel["in_store"] += _line_net(r)
        elif ch == "online":
            by_channel["online"] += _line_net(r)

    # Target attainment for the selected month
    target = None
    if month:
        target = await conn.fetchval(
            "SELECT target_amount FROM monthly_targets WHERE month = $1", month
        )

    attainment_pct = None
    if target:
        attainment_pct = round(total_revenue / float(target) * 100, 1)

    return {
        "total_revenue": round(total_revenue, 2),
        "order_count": order_count,
        "avg_order_value": round(aov, 2),
        "target": float(target) if target is not None else None,
        "attainment_pct": attainment_pct,
        "by_category": [
            {"category": k, "revenue": round(v, 2)} for k, v in sorted(by_category.items())
        ],
        "by_channel": [
            {"channel": k, "revenue": round(v, 2)} for k, v in by_channel.items()
        ],
    }


# --------------------------------------------------------------------------- #
# Pace to target
# --------------------------------------------------------------------------- #

def first_and_last_day(month):
    """'2026-11' -> (2026-11-01, 2026-11-30)."""
    year = int(month[0:4])
    month_number = int(month[5:7])
    days_in_month = calendar.monthrange(year, month_number)[1]
    return date(year, month_number, 1), date(year, month_number, days_in_month)


def round_or_none(value, digits=2):
    if value is None:
        return None
    return round(value, digits)


def compute_pace(month, today, mtd_revenue, target):
    """Forecast where `month` will end, based on sales up to `today`."""
    first_day, last_day = first_and_last_day(month)
    days_in_month = last_day.day

    if today < first_day:
        phase = "future"
        days_elapsed = 0
        projected = None
    elif today > last_day:
        phase = "past"
        days_elapsed = days_in_month
        projected = mtd_revenue
    else:
        phase = "current"
        days_elapsed = today.day  # today counts, so this is never 0
        projected = mtd_revenue / days_elapsed * days_in_month

    gap = None
    pace_pct = None
    status = None
    if projected is not None and target:
        gap = projected - target
        pace_pct = projected / target * 100
        if phase == "past":
            status = "achieved" if gap >= 0 else "missed"
        else:
            status = "on_track" if gap >= 0 else "at_risk"

    return {
        "month": month,
        "today": today.isoformat(),
        "phase": phase,
        "mtd_revenue": round(mtd_revenue, 2),
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
        "projected_revenue": round_or_none(projected),
        "target": round_or_none(target),
        "gap": round_or_none(gap),
        "pace_pct": round_or_none(pace_pct, 1),
        "status": status,
    }


async def pace(conn, month, today=None):
    if today is None:
        today = today_in_malaysia()
    first_day, last_day = first_and_last_day(month)

    # Only sales up to today: a sale dated later this month hasn't happened yet.
    rows = await conn.fetch(
        "SELECT * FROM sales"
        " WHERE status = 'completed' AND sale_date BETWEEN $1 AND $2",
        first_day,
        min(today, last_day),
    )
    mtd_revenue = 0.0
    for r in rows:
        mtd_revenue += _line_net(r)

    target = await conn.fetchval(
        "SELECT target_amount FROM monthly_targets WHERE month = $1", month
    )
    if target is not None:
        target = float(target)

    return compute_pace(month, today, mtd_revenue, target)


async def daily_revenue(conn, month, today=None):
    """Revenue and running total for each day of `month`, up to today."""
    if today is None:
        today = today_in_malaysia()
    first_day, last_day = first_and_last_day(month)
    end_day = min(today, last_day)
    if end_day < first_day:
        return []

    rows = await conn.fetch(
        "SELECT * FROM sales"
        " WHERE status = 'completed' AND sale_date BETWEEN $1 AND $2",
        first_day,
        end_day,
    )
    revenue_by_day = {}
    for r in rows:
        day = r["sale_date"]
        if day not in revenue_by_day:
            revenue_by_day[day] = 0.0
        revenue_by_day[day] += _line_net(r)

    result = []
    running_total = 0.0
    day = first_day
    while day <= end_day:
        revenue = revenue_by_day.get(day, 0.0)
        running_total += revenue
        result.append(
            {
                "date": day.isoformat(),
                "revenue": round(revenue, 2),
                "cumulative": round(running_total, 2),
            }
        )
        day += timedelta(days=1)
    return result


# --------------------------------------------------------------------------- #
# Sales CRUD
# --------------------------------------------------------------------------- #

async def list_sales(conn, month=None, category=None, channel=None):
    where, params = _build_filters(month, category, channel)
    rows = await conn.fetch(
        f"SELECT * FROM sales {where} ORDER BY sale_date DESC, id DESC", *params
    )
    return [dict(r) for r in rows]


async def create_sale(conn, s):
    row = await conn.fetchrow(
        "INSERT INTO sales (sale_date, product, category, channel, quantity,"
        " unit_price, discount_pct, status)"
        " VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING *",
        s["sale_date"],
        s["product"],
        s["category"],
        s["channel"],
        int(s["quantity"]),
        Decimal(str(s["unit_price"])),
        Decimal(str(s.get("discount_pct") or 0)),
        s.get("status") or "completed",
    )
    return dict(row)


async def delete_sale(conn, sale_id):
    await conn.execute("DELETE FROM sales WHERE id = $1", sale_id)


async def filters(conn):
    cats = await conn.fetch("SELECT DISTINCT category FROM sales ORDER BY category")
    chans = await conn.fetch("SELECT DISTINCT channel FROM sales ORDER BY channel")
    # Include months that have a target but no sales yet.
    months = await conn.fetch(
        "SELECT to_char(sale_date, 'YYYY-MM') AS m FROM sales"
        " UNION SELECT month FROM monthly_targets ORDER BY m DESC"
    )
    return {
        "categories": [r["category"] for r in cats],
        "channels": [r["channel"] for r in chans],
        "months": [r["m"] for r in months],
    }


async def list_targets(conn):
    rows = await conn.fetch(
        "SELECT month, target_amount FROM monthly_targets ORDER BY month DESC"
    )
    return [{"month": r["month"], "target_amount": float(r["target_amount"])} for r in rows]


# --------------------------------------------------------------------------- #
# Seed data (first boot only) — dated relative to today so the current month is
# always partially elapsed and the pacing feature stays demonstrable.
# --------------------------------------------------------------------------- #

def _month_str(d: date, back: int) -> str:
    y, m = d.year, d.month - back
    while m <= 0:
        m += 12
        y -= 1
    return f"{y}-{m:02d}"


async def seed_if_empty(conn):
    n = await conn.fetchval("SELECT COUNT(*) FROM sales")
    if n and n > 0:
        return

    today = today_in_malaysia()
    categories = [
        ("Cafe", ["Latte", "Iced Tea", "Sandwich", "Protein Bar"]),
        ("Pro Shop", ["Paddle", "Grip Tape", "Ball Pack", "Cap"]),
        ("Coaching", ["Private Lesson", "Group Clinic"]),
        ("Court Booking", ["Peak Hour", "Off-Peak Hour"]),
    ]
    channels = ["online", "in_store"]
    prices = [15, 20, 28, 35, 45, 60, 85, 120]
    discounts = [0, 0, 0, 0, 10, 15, 20]

    rows = []
    for d in range(75):  # today back to 74 days ago
        day = today - timedelta(days=d)
        count = 1 + ((d * 3 + 1) % 3)  # 1..3 sales per day
        for i in range(count):
            k = d + i
            cat, products = categories[k % len(categories)]
            product = products[(k // 2) % len(products)]
            channel = channels[k % 2]
            quantity = 1 + (k % 4)
            unit_price = prices[k % len(prices)]
            discount = discounts[k % len(discounts)]
            status = "refunded" if (k % 13 == 0) else "completed"
            rows.append(
                (day, product, cat, channel, quantity, Decimal(unit_price), Decimal(discount), status)
            )

    await conn.executemany(
        "INSERT INTO sales (sale_date, product, category, channel, quantity,"
        " unit_price, discount_pct, status) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
        rows,
    )

    for back in range(3):
        await conn.execute(
            "INSERT INTO monthly_targets (month, target_amount) VALUES ($1, $2)"
            " ON CONFLICT (month) DO NOTHING",
            _month_str(today, back),
            Decimal(10000),
        )
