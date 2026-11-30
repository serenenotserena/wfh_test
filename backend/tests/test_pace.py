"""Edge cases for the Pace-to-Target forecast (pure maths, no database).

Run from backend/:  python -m pytest
"""

import json
import math
from datetime import date

import pytest

from db import compute_pace, parse_month


def assert_finite(result):
    """No NaN / Infinity anywhere, and the payload is valid strict JSON."""
    for v in result.values():
        if isinstance(v, float):
            assert math.isfinite(v)
    json.dumps(result, allow_nan=False)


def test_current_month_run_rate():
    # 10 of 30 days elapsed, RM 3,000 so far -> RM 9,000 projected.
    r = compute_pace("2026-11", date(2026, 11, 10), 3000.0, 10000.0)
    assert r["phase"] == "current"
    assert (r["days_elapsed"], r["days_in_month"]) == (10, 30)
    assert r["projected_revenue"] == 9000.0
    assert r["gap"] == -1000.0
    assert r["pace_pct"] == 90.0
    assert r["status"] == "at_risk"


def test_current_month_on_track():
    r = compute_pace("2026-11", date(2026, 11, 15), 6000.0, 10000.0)
    assert r["projected_revenue"] == 12000.0
    assert r["status"] == "on_track"


def test_first_day_of_month_counts_today_as_elapsed():
    # Day 1 must not be 0 days elapsed (that would divide by zero).
    r = compute_pace("2026-12", date(2026, 12, 1), 40.0, 10000.0)
    assert r["days_elapsed"] == 1
    assert r["projected_revenue"] == 40.0 * 31
    assert_finite(r)


def test_past_month_projects_actual_total():
    r = compute_pace("2026-10", date(2026, 12, 1), 6988.4, 10000.0)
    assert r["phase"] == "past"
    assert r["days_elapsed"] == r["days_in_month"] == 31
    assert r["projected_revenue"] == 6988.4  # no extrapolation
    assert r["status"] == "missed"


def test_last_day_of_month_is_still_current_and_equals_actual():
    r = compute_pace("2026-11", date(2026, 11, 30), 8144.7, 10000.0)
    assert r["phase"] == "current"
    assert r["projected_revenue"] == 8144.7


def test_future_month_is_not_applicable():
    r = compute_pace("2027-01", date(2026, 12, 1), 0.0, 10000.0)
    assert r["phase"] == "future"
    assert r["days_elapsed"] == 0
    assert r["projected_revenue"] is None
    assert r["gap"] is None and r["pace_pct"] is None and r["status"] is None
    assert_finite(r)


@pytest.mark.parametrize("target", [None, 0.0])
def test_missing_or_zero_target(target):
    r = compute_pace("2026-11", date(2026, 11, 10), 3000.0, target)
    assert r["projected_revenue"] == 9000.0
    assert r["gap"] is None and r["pace_pct"] is None and r["status"] is None
    assert_finite(r)


@pytest.mark.parametrize(
    "month,days",
    [("2026-01", 31), ("2026-02", 28), ("2028-02", 29), ("2100-02", 28),
     ("2000-02", 29), ("2026-04", 30), ("2026-12", 31)],
)
def test_days_in_month_including_leap_years(month, days):
    assert parse_month(month)[1].day == days


def test_leap_february_run_rate_uses_29_days():
    r = compute_pace("2028-02", date(2028, 2, 10), 1000.0, 3000.0)
    assert r["days_in_month"] == 29
    assert r["projected_revenue"] == 2900.0


def test_malformed_month_is_rejected():
    with pytest.raises(ValueError):
        parse_month("2026-13")
