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

# Business timezone: Malaysia (UTC+8, no DST). The containers run in UTC, so
# `date.today()` would be *yesterday* between 00:00 and 08:00 local time.
MYT = timezone(timedelta(hours=8), "MYT")


def today_myt() -> date:
    """Today's calendar date in Malaysia, regardless of the server's clock."""
    return datetime.now(MYT).date()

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
    """Net revenue for a single sale line.

    `discount_pct` is a percentage (e.g. 15 = 15% off), so it scales the line
    total rather than being subtracted as a ringgit amount.
    """
    gross = r["quantity"] * r["unit_price"]
    return float(gross * (1 - r["discount_pct"] / 100))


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
    # KPIs count completed sales only — a refunded sale is neither revenue nor
    # an order. (The sales list still shows refunds; only the maths skips them.)
    where = f"{where} AND status = 'completed'" if where else "WHERE status = 'completed'"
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
        by_category[r["category"]] = by_category.get(r["category"], 0.0) + _line_net(r)

    # Revenue by channel
    by_channel = {"online": 0.0, "in_store": 0.0}
    for r in rows:
        ch = r["channel"]
        # Exact match: a substring test like `"in" in ch` also matches
        # "onl-in-e", which sent every online sale to in_store.
        by_channel[ch] = by_channel.get(ch, 0.0) + _line_net(r)

    # Target attainment for the selected month
    target = None
    if month:
        target = await conn.fetchval(
            "SELECT target_amount FROM monthly_targets WHERE month = $1", month
        )
    # Attainment = revenue as a share of the month's target. None when there is
    # no month selected / no target set, so the UI shows "—" instead of a
    # meaningless number or a division by zero.
    attainment_pct = round(total_revenue / float(target) * 100, 1) if target else None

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

def parse_month(month: str) -> tuple[date, date]:
    """'YYYY-MM' -> (first day, last day). Raises ValueError if malformed."""
    first = datetime.strptime(month, "%Y-%m").date()
    days = calendar.monthrange(first.year, first.month)[1]  # 28/29/30/31, leap-aware
    return first, first.replace(day=days)


def compute_pace(month: str, today: date, mtd_revenue: float, target: float | None):
    """Run-rate forecast for `month`, as seen on `today` (pure — no I/O).

    Three phases relative to today:
      * past    - month is over: nothing left to project, projected = actual.
      * current - projected = MTD / days elapsed * days in month. Today counts
                  as elapsed (its sales are already in MTD), so on the 1st
                  days_elapsed is 1, never 0.
      * future  - nothing has happened yet: days_elapsed = 0 and there is no
                  projection (None -> "N/A"), so we never divide by zero.

    Every ratio is guarded, so the result never contains NaN or Infinity:
    no target (or a zero target) gives None for the target-relative fields.
    """
    first, last = parse_month(month)
    days_in_month = last.day

    if today < first:
        phase, days_elapsed = "future", 0
    elif today > last:
        phase, days_elapsed = "past", days_in_month
    else:
        phase, days_elapsed = "current", today.day

    if phase == "future":
        projected = None
    elif phase == "past":
        projected = mtd_revenue
    else:
        projected = mtd_revenue / days_elapsed * days_in_month

    gap = pace_pct = status = None
    if projected is not None and target:
        gap = projected - target
        pace_pct = projected / target * 100
        if phase == "past":
            status = "achieved" if gap >= 0 else "missed"
        else:
            status = "on_track" if gap >= 0 else "at_risk"

    r2 = lambda x: None if x is None else round(x, 2)
    return {
        "month": month,
        "today": today.isoformat(),
        "phase": phase,
        "mtd_revenue": round(mtd_revenue, 2),
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
        "projected_revenue": r2(projected),
        "target": r2(target),
        "gap": r2(gap),
        "pace_pct": None if pace_pct is None else round(pace_pct, 1),
        "status": status,
    }


async def pace(conn, month: str, today: date | None = None):
    """Pace-to-target for a whole month (all categories and channels, since
    the target is set per month)."""
    today = today or today_myt()
    first, last = parse_month(month)
    # Month-to-date: completed sales from the 1st up to today. A sale dated
    # later in the month (e.g. a pre-booking) hasn't happened yet, so it is
    # not part of MTD.
    rows = await conn.fetch(
        "SELECT quantity, unit_price, discount_pct FROM sales"
        " WHERE status = 'completed' AND sale_date BETWEEN $1 AND $2",
        first,
        min(today, last),
    )
    mtd = sum((_line_net(r) for r in rows), 0.0)
    target = await conn.fetchval(
        "SELECT target_amount FROM monthly_targets WHERE month = $1", month
    )
    return compute_pace(month, today, mtd, float(target) if target is not None else None)


async def daily_revenue(conn, month: str, today: date | None = None):
    """Completed revenue per day of `month`, plus the running total, for each
    day that has happened (up to today, MYT). A future month returns []."""
    today = today or today_myt()
    first, last = parse_month(month)
    upto = min(today, last)
    if upto < first:
        return []
    rows = await conn.fetch(
        "SELECT sale_date, quantity, unit_price, discount_pct FROM sales"
        " WHERE status = 'completed' AND sale_date BETWEEN $1 AND $2",
        first,
        upto,
    )
    per_day = {}
    for r in rows:
        per_day[r["sale_date"]] = per_day.get(r["sale_date"], 0.0) + _line_net(r)

    series, running = [], 0.0
    for n in range(upto.day):  # every day, including days with no sales
        day = first + timedelta(days=n)
        running += per_day.get(day, 0.0)
        series.append(
            {
                "date": day.isoformat(),
                "revenue": round(per_day.get(day, 0.0), 2),
                "cumulative": round(running, 2),
            }
        )
    return series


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
    # Months with sales *or* a target, so a month that has a target but no
    # sales yet (e.g. next month) can still be selected and paced.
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

    today = today_myt()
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
