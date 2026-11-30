"""Work out the correct dashboard numbers by hand, without using the app's code.

It rebuilds the sample sales with the same rules as `db.seed_if_empty` and
prints the expected KPIs for each month. Compare with /api/summary?month=YYYY-MM.

Usage:  python backend/scripts/expected_kpis.py [YYYY-MM-DD]
"""

import sys
from datetime import date, datetime, timedelta, timezone

CATEGORIES = ["Cafe", "Pro Shop", "Coaching", "Court Booking"]
CHANNELS = ["online", "in_store"]
PRICES = [15, 20, 28, 35, 45, 60, 85, 120]
DISCOUNTS = [0, 0, 0, 0, 10, 15, 20]


def make_sales(today):
    sales = []
    for d in range(75):
        day = today - timedelta(days=d)
        count = 1 + ((d * 3 + 1) % 3)
        for i in range(count):
            k = d + i
            sales.append(
                {
                    "month": day.strftime("%Y-%m"),
                    "category": CATEGORIES[k % 4],
                    "channel": CHANNELS[k % 2],
                    "quantity": 1 + (k % 4),
                    "unit_price": PRICES[k % 8],
                    "discount_pct": DISCOUNTS[k % 7],
                    "refunded": k % 13 == 0,
                }
            )
    return sales


def net_revenue(sale):
    price = sale["quantity"] * sale["unit_price"]
    return price - price * sale["discount_pct"] / 100


def main():
    if len(sys.argv) > 1:
        today = date.fromisoformat(sys.argv[1])
    else:
        today = datetime.now(timezone(timedelta(hours=8))).date()

    sales = make_sales(today)
    months = sorted(set(sale["month"] for sale in sales))

    for month in months:
        completed = []
        refunded = 0
        for sale in sales:
            if sale["month"] != month:
                continue
            if sale["refunded"]:
                refunded += 1
            else:
                completed.append(sale)

        revenue = 0
        by_category = {}
        by_channel = {}
        for sale in completed:
            amount = net_revenue(sale)
            revenue += amount
            by_category[sale["category"]] = by_category.get(sale["category"], 0) + amount
            by_channel[sale["channel"]] = by_channel.get(sale["channel"], 0) + amount

        orders = len(completed)
        print(f"== {month}  ({orders + refunded} rows, {refunded} refunded)")
        print(f"  revenue  {revenue:.2f}")
        print(f"  orders   {orders}")
        print(f"  AOV      {revenue / orders if orders else 0:.2f}")
        print(f"  attain   {revenue / 10000 * 100:.2f}%  (vs RM 10,000 target, if seeded)")
        print(f"  refunds  {refunded / (orders + refunded) * 100:.1f}%")
        print("  category", ", ".join(f"{k}={v:.2f}" for k, v in sorted(by_category.items())))
        print("  channel ", ", ".join(f"{k}={v:.2f}" for k, v in sorted(by_channel.items())))


if __name__ == "__main__":
    main()
