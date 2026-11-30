"""Independent ground truth for the dashboard KPIs.

Re-generates the deterministic seed rows (same rules as `db.seed_if_empty`)
in plain Python — no database, no code shared with `db.summary()` — and
prints what the dashboard *should* show for each month. Compare the output
with `GET /api/summary?month=YYYY-MM`.

Usage:  python backend/scripts/expected_kpis.py [YYYY-MM-DD]
        (defaults to today in Malaysia time, UTC+8, matching the seed)
"""

import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

MYT = timezone(timedelta(hours=8))

CATEGORIES = [
    ("Cafe", ["Latte", "Iced Tea", "Sandwich", "Protein Bar"]),
    ("Pro Shop", ["Paddle", "Grip Tape", "Ball Pack", "Cap"]),
    ("Coaching", ["Private Lesson", "Group Clinic"]),
    ("Court Booking", ["Peak Hour", "Off-Peak Hour"]),
]
CHANNELS = ["online", "in_store"]
PRICES = [15, 20, 28, 35, 45, 60, 85, 120]
DISCOUNTS = [0, 0, 0, 0, 10, 15, 20]


def seed_rows(today):
    for d in range(75):
        day = today - timedelta(days=d)
        for i in range(1 + ((d * 3 + 1) % 3)):
            k = d + i
            yield {
                "month": day.strftime("%Y-%m"),
                "category": CATEGORIES[k % 4][0],
                "channel": CHANNELS[k % 2],
                "quantity": 1 + (k % 4),
                "unit_price": Decimal(PRICES[k % 8]),
                "discount_pct": Decimal(DISCOUNTS[k % 7]),
                "status": "refunded" if k % 13 == 0 else "completed",
            }


def money(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def main():
    today = (
        date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.now(MYT).date()
    )
    by_month = defaultdict(list)
    for r in seed_rows(today):
        by_month[r["month"]].append(r)

    for month in sorted(by_month):
        rows = by_month[month]
        done = [r for r in rows if r["status"] == "completed"]
        net = lambda r: r["quantity"] * r["unit_price"] * (1 - r["discount_pct"] / 100)
        revenue = sum((net(r) for r in done), Decimal(0))
        cats, chans = defaultdict(Decimal), defaultdict(Decimal)
        for r in done:
            cats[r["category"]] += net(r)
            chans[r["channel"]] += net(r)
        print(f"== {month}  ({len(rows)} rows, {len(rows) - len(done)} refunded)")
        print(f"  revenue  {money(revenue)}")
        print(f"  orders   {len(done)}")
        print(f"  AOV      {money(revenue / len(done)) if done else 0}")
        print(f"  attain   {money(revenue / 100)}%  (vs RM 10,000 target, if seeded)")
        print("  category " + ", ".join(f"{k}={money(v)}" for k, v in sorted(cats.items())))
        print("  channel  " + ", ".join(f"{k}={money(v)}" for k, v in sorted(chans.items())))


if __name__ == "__main__":
    main()
