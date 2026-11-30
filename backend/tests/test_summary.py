"""Regression tests for the summary KPI bugs fixed in Part A.

Uses a tiny fake connection so no database is needed.
"""

import asyncio
from decimal import Decimal

import db


def sale(category, channel, qty, price, disc=0, status="completed"):
    return {
        "category": category,
        "channel": channel,
        "quantity": qty,
        "unit_price": Decimal(price),
        "discount_pct": Decimal(disc),
        "status": status,
    }


class FakeConn:
    def __init__(self, rows, target=None):
        self.rows, self.target, self.sql = rows, target, []

    async def fetch(self, sql, *params):
        self.sql.append(sql)
        # Mimic the WHERE clause the real query must contain.
        if "status = 'completed'" in sql:
            return [r for r in self.rows if r["status"] == "completed"]
        return self.rows

    async def fetchval(self, sql, *params):
        return self.target


ROWS = [
    sale("Cafe", "online", 2, 100, disc=15),   # 170.00
    sale("Cafe", "online", 1, 50),             #  50.00
    sale("Pro Shop", "in_store", 1, 200),      # 200.00
    sale("Pro Shop", "online", 3, 10, status="refunded"),  # excluded
]


def run(rows=ROWS, month="2026-11", target=Decimal(1000)):
    conn = FakeConn(rows, target)
    return asyncio.run(db.summary(conn, month=month)), conn


def test_discount_is_a_percentage():
    s, _ = run([sale("Cafe", "online", 2, 100, disc=15)])
    assert s["total_revenue"] == 170.0  # 200 * 0.85, not 200 - 15


def test_refunds_are_not_revenue_or_orders():
    s, conn = run()
    assert "status = 'completed'" in conn.sql[-1]
    assert s["total_revenue"] == 420.0
    assert s["order_count"] == 3
    assert s["avg_order_value"] == 140.0


def test_category_breakdown_sums_every_sale():
    s, _ = run()
    assert s["by_category"] == [
        {"category": "Cafe", "revenue": 220.0},
        {"category": "Pro Shop", "revenue": 200.0},
    ]


def test_online_is_not_counted_as_in_store():
    s, _ = run()
    assert {c["channel"]: c["revenue"] for c in s["by_channel"]} == {
        "online": 220.0,
        "in_store": 200.0,
    }


def test_attainment_is_revenue_over_target():
    s, _ = run()
    assert s["attainment_pct"] == 42.0


def test_refund_rate():
    s, _ = run()
    assert s["refunded_count"] == 1
    assert s["refund_rate_pct"] == 25.0  # 1 of 4 sales


def test_refund_rate_with_no_sales():
    s, _ = run(rows=[])
    assert s["refunded_count"] == 0
    assert s["refund_rate_pct"] is None


def test_attainment_is_none_without_a_target():
    s, _ = run(target=None)
    assert s["attainment_pct"] is None
    s, _ = run(month=None, target=None)
    assert s["attainment_pct"] is None
