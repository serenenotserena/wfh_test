"""Edge cases for the Pace-to-Target forecast (no database needed).

Run from backend/:  python -m pytest
"""

import math
from datetime import date

import pytest

from db import compute_pace, first_and_last_day


def has_no_nan_or_infinity(result):
    for value in result.values():
        if isinstance(value, float) and not math.isfinite(value):
            return False
    return True


def test_current_month_at_risk():
    # 10 of 30 days, RM 3,000 so far -> RM 9,000 projected.
    r = compute_pace("2026-11", date(2026, 11, 10), 3000.0, 10000.0)
    assert r["phase"] == "current"
    assert r["days_elapsed"] == 10
    assert r["days_in_month"] == 30
    assert r["projected_revenue"] == 9000.0
    assert r["gap"] == -1000.0
    assert r["pace_pct"] == 90.0
    assert r["status"] == "at_risk"


def test_current_month_on_track():
    r = compute_pace("2026-11", date(2026, 11, 15), 6000.0, 10000.0)
    assert r["projected_revenue"] == 12000.0
    assert r["status"] == "on_track"


def test_first_day_counts_as_one_day():
    r = compute_pace("2026-12", date(2026, 12, 1), 40.0, 10000.0)
    assert r["days_elapsed"] == 1
    assert r["projected_revenue"] == 40.0 * 31
    assert has_no_nan_or_infinity(r)


def test_past_month_uses_actual_total():
    r = compute_pace("2026-10", date(2026, 12, 1), 6988.4, 10000.0)
    assert r["phase"] == "past"
    assert r["days_elapsed"] == 31
    assert r["projected_revenue"] == 6988.4
    assert r["status"] == "missed"


def test_last_day_of_month():
    r = compute_pace("2026-11", date(2026, 11, 30), 8144.7, 10000.0)
    assert r["phase"] == "current"
    assert r["projected_revenue"] == 8144.7


def test_future_month_is_not_applicable():
    r = compute_pace("2027-01", date(2026, 12, 1), 0.0, 10000.0)
    assert r["phase"] == "future"
    assert r["days_elapsed"] == 0
    assert r["projected_revenue"] is None
    assert r["gap"] is None
    assert r["pace_pct"] is None
    assert r["status"] is None
    assert has_no_nan_or_infinity(r)


def test_missing_target():
    r = compute_pace("2026-11", date(2026, 11, 10), 3000.0, None)
    assert r["projected_revenue"] == 9000.0
    assert r["gap"] is None
    assert r["pace_pct"] is None
    assert r["status"] is None


def test_zero_target():
    r = compute_pace("2026-11", date(2026, 11, 10), 3000.0, 0.0)
    assert r["pace_pct"] is None
    assert r["status"] is None
    assert has_no_nan_or_infinity(r)


def test_days_in_month():
    assert first_and_last_day("2026-01")[1].day == 31
    assert first_and_last_day("2026-04")[1].day == 30
    assert first_and_last_day("2026-02")[1].day == 28
    assert first_and_last_day("2028-02")[1].day == 29  # leap year
    assert first_and_last_day("2100-02")[1].day == 28  # not a leap year
    assert first_and_last_day("2000-02")[1].day == 29  # leap year


def test_leap_february_uses_29_days():
    r = compute_pace("2028-02", date(2028, 2, 10), 1000.0, 3000.0)
    assert r["days_in_month"] == 29
    assert r["projected_revenue"] == 2900.0


def test_bad_month_is_rejected():
    with pytest.raises(ValueError):
        first_and_last_day("2026-13")
