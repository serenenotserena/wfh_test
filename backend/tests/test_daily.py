"""Daily cumulative revenue series behind the pace chart."""

import asyncio
from datetime import date
from decimal import Decimal

import db


class FakeConn:
    def __init__(self, rows):
        self.rows = rows

    async def fetch(self, sql, first, upto):
        return [r for r in self.rows if first <= r["sale_date"] <= upto]


def row(d, qty, price, disc=0):
    return {"sale_date": d, "quantity": qty, "unit_price": Decimal(price), "discount_pct": Decimal(disc)}


ROWS = [
    row(date(2026, 11, 1), 1, 100),
    row(date(2026, 11, 1), 2, 50, disc=10),  # 90
    row(date(2026, 11, 3), 1, 30),
    row(date(2026, 11, 20), 1, 999),  # after "today" in the current-month case
]


def series(month, today):
    return asyncio.run(db.daily_revenue(FakeConn(ROWS), month, today))


def test_running_total_fills_days_without_sales():
    s = series("2026-11", date(2026, 11, 4))
    assert [p["cumulative"] for p in s] == [190.0, 190.0, 220.0, 220.0]
    assert s[1]["revenue"] == 0.0


def test_current_month_stops_at_today():
    s = series("2026-11", date(2026, 11, 4))
    assert s[-1]["date"] == "2026-11-04"  # the 20th's sale is not included


def test_past_month_covers_every_day():
    s = series("2026-11", date(2026, 12, 1))
    assert len(s) == 30
    assert s[-1]["cumulative"] == 1219.0


def test_future_month_is_empty():
    assert series("2027-01", date(2026, 12, 1)) == []
