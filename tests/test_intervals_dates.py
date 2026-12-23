"""Unit tests for Fraction-based numeric intervals, GRIM feasibility, and partial-date intervals."""

from datetime import date
from fractions import Fraction

from ct_verify.logic.dates import parse_date_interval
from ct_verify.logic.intervals import (
    grim_percentage_feasible,
    parse_age_years,
    parse_int_strict,
    parse_numeric_interval,
)


def test_numeric_interval_rounding_and_escaping():
    iv = parse_numeric_interval("12.3")
    assert iv is not None
    assert iv.lo == Fraction("12.25")
    assert iv.hi == Fraction("12.35")

    # Escaped CommonMark '<' seen in real CT.gov JSON (e.g. "p\\<0.020")
    iv_esc = parse_numeric_interval(r"\<0.020")
    assert iv_esc is not None
    assert iv_esc.censored == "lt"
    assert iv_esc.lo == Fraction(0)
    assert iv_esc.hi == Fraction("0.020")
    assert iv_esc.is_definitely_lt(Fraction("0.05"))


def test_grim_percentage_feasible():
    # N=20 -> possible percentages are multiples of 5.0%
    ok, k = grim_percentage_feasible(parse_numeric_interval("35.0"), 20)
    assert ok and k == 7
    ok_bad, _ = grim_percentage_feasible(parse_numeric_interval("32.5"), 20)
    assert not ok_bad
    # N=3 -> 33.3% rounds from 1/3 = 33.3333...
    ok_third, k_third = grim_percentage_feasible(parse_numeric_interval("33.3"), 3)
    assert ok_third and k_third == 1


def test_parse_age_and_int():
    assert parse_age_years("18 Years") == Fraction(18)
    assert parse_age_years("6 Months") == Fraction(1, 2)
    assert parse_int_strict("1,234") == 1234
    assert parse_int_strict("NA") is None
    assert parse_int_strict("12.5") is None


def test_partial_date_intervals_prevent_false_inversions():
    y_2020 = parse_date_interval("2020")
    mid_2020 = parse_date_interval("2020-06-15")
    assert y_2020 is not None and mid_2020 is not None
    assert not y_2020.strictly_after(mid_2020)
    assert not mid_2020.strictly_after(y_2020)

    # Disjoint dates MUST trigger strictly_after
    d_start = parse_date_interval("2022-03")
    d_end = parse_date_interval("2022-02-20")
    assert d_start is not None and d_end is not None
    assert d_start.strictly_after(d_end)
    assert d_start.min_gap_days(d_end) == 9
    assert parse_date_interval("2024-02").hi == date(2024, 2, 29)
