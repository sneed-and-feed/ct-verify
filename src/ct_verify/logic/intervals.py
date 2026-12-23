"""Exact rational rounding and censoring intervals using fractions.Fraction."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

CensorKind = Literal["none", "lt", "le", "gt", "ge"]

_NUM_RE = re.compile(
    r"^\s*(?P<op>\\?<|\\?>|<=|>=|≤|≥|<|>)?\s*(?P<num>[+-−]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*$"
)


@dataclass(frozen=True)
class NumericInterval:
    """Closed exact rational interval [lo, hi] representing a printed measurement."""

    lo: Fraction
    hi: Fraction
    raw: str
    censored: CensorKind = "none"
    decimals: int | None = None

    def overlaps(self, other: NumericInterval) -> bool:
        return self.lo <= other.hi and other.lo <= self.hi

    def contains_value(self, x: float | Fraction) -> bool:
        fx = x if isinstance(x, Fraction) else Fraction(str(x))
        return self.lo <= fx <= self.hi

    def is_definitely_lt(self, bound: Fraction | int | float) -> bool:
        fb = bound if isinstance(bound, Fraction) else Fraction(str(bound))
        return self.hi < fb

    def is_definitely_gt(self, bound: Fraction | int | float) -> bool:
        fb = bound if isinstance(bound, Fraction) else Fraction(str(bound))
        return self.lo > fb

    def midpoint_float(self) -> float:
        return float((self.lo + self.hi) / 2)

    def width_float(self) -> float:
        return float(self.hi - self.lo)


def _count_decimals(num_str: str) -> int:
    s = num_str.lower()
    if "e" in s:
        mant, exp_s = s.split("e", 1)
        exp = int(exp_s)
        mant_dec = len(mant.split(".", 1)[1]) if "." in mant else 0
        return max(0, mant_dec - exp)
    if "." in s:
        return len(s.split(".", 1)[1])
    return 0


_LOCALE_COMMA_RE = re.compile(r"^\s*[+-−]?\d+,\d{1,3}\s*$")
_STRICT_THOUSANDS_RE = re.compile(r"^\s*[+-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*$")


def is_probable_locale_decimal_comma(raw: object, companion_values: list[object] | None = None) -> bool:
    """Return True when raw uses a comma as a decimal mark (e.g. '-0,052' or '1,016' next to '0.988')."""
    if raw is None or not isinstance(raw, str):
        return False
    s = raw.strip().replace("%", "").strip()
    if "," not in s or "." in s:
        return False
    # Leading zero before comma (e.g. "0,052", "-0,052") is unambiguously a decimal comma
    if re.match(r"^[+-−]?0,\d+$", s):
        return True
    # Single comma followed by 1-2 digits (e.g. "12,5", "1,25") is unambiguously a decimal comma
    if re.match(r"^[+-−]?\d+,\d{1,2}$", s):
        return True
    # Single comma followed by 3 digits (e.g. "1,016"): check companion values (e.g. CI bounds using '.' in same order of magnitude)
    if re.match(r"^[+-−]?\d{1,2},\d{3}$", s) and companion_values:
        cand_dec = float(s.replace(",", ".").replace("−", "-"))
        comp_nums = []
        for cv in companion_values:
            if isinstance(cv, str) and "." in cv:
                try:
                    comp_nums.append(float(cv.strip().replace("−", "-")))
                except ValueError:
                    pass
        if len(comp_nums) >= 2 and min(comp_nums) <= cand_dec <= max(comp_nums):
            return True
    return False


def is_probable_dropped_decimal_point(raw: object) -> bool:
    """Return True when raw has a leading zero followed by >=2 digits with no decimal point (e.g. '-0141', '0052')."""
    if raw is None or not isinstance(raw, str):
        return False
    s = raw.strip().replace("%", "").strip()
    return bool(re.match(r"^[+-−]?0\d{2,}$", s))


def parse_numeric_interval(raw: object, *, domain_lo: Fraction | None = None, domain_hi: Fraction | None = None) -> NumericInterval | None:
    """Parse a printed numeric or censored value into an exact rounding interval.

    Examples:
        "12.3"    -> [12.25, 12.35]
        "<0.0001" -> [domain_lo or 0, 0.0001]
        ">0.95"   -> [0.95, domain_hi or +inf_approx]
        "\\<0.05" -> [domain_lo or 0, 0.05]  (handles CT.gov escaped CommonMark)
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        f = Fraction(raw)
        return NumericInterval(lo=f, hi=f, raw=str(raw), censored="none", decimals=0)
    if isinstance(raw, float):
        if not math.isfinite(raw):
            return None
        s = repr(raw)
        f = Fraction(s)
        dec = _count_decimals(s)
        half = Fraction(1, 2) * (Fraction(1, 10) ** dec) if dec > 0 else Fraction(0)
        return NumericInterval(lo=f - half, hi=f + half, raw=s, censored="none", decimals=dec)

    s = str(raw).strip()
    if not s:
        return None
    cleaned = s.replace("%", "").strip()
    # Reject ambiguous or unambiguous European decimal commas instead of silently multiplying by 1000!
    if "," in cleaned:
        if re.match(r"^[+-−]?0,\d+$", cleaned) or re.match(r"^[+-−]?\d+,\d{1,2}$", cleaned):
            return None
        if _STRICT_THOUSANDS_RE.match(cleaned):
            cleaned = cleaned.replace(",", "")
        else:
            return None
    m = _NUM_RE.match(cleaned)
    if not m:
        return None

    op_raw = (m.group("op") or "").replace("\\", "")
    num_s = m.group("num").replace("−", "-")
    try:
        val = Fraction(num_s)
    except ValueError:
        return None

    dec = _count_decimals(num_s)
    # Use generous rounding half-ulp of 0.500001 * 10^(-d)? No — exact 0.5 * 10^(-d);
    # keep exact arithmetic to match IEEE-rounded decimal printing.
    half = Fraction(1, 2) * (Fraction(1, 10) ** dec)

    if op_raw in ("<", "<=", "≤"):
        lo = domain_lo if domain_lo is not None else Fraction(0)
        hi = max(lo, val)
        kind: CensorKind = "lt" if op_raw == "<" else "le"
        return NumericInterval(lo=lo, hi=hi, raw=s, censored=kind, decimals=dec)
    if op_raw in (">", ">=", "≥"):
        hi = domain_hi if domain_hi is not None else max(val, Fraction(10**9))
        lo = min(val, hi)
        kind = "gt" if op_raw == ">" else "ge"
        return NumericInterval(lo=lo, hi=hi, raw=s, censored=kind, decimals=dec)

    lo = val - half
    hi = val + half
    if domain_lo is not None and lo < domain_lo and val >= domain_lo:
        lo = domain_lo
    if domain_hi is not None and hi > domain_hi and val <= domain_hi:
        hi = domain_hi
    return NumericInterval(lo=lo, hi=hi, raw=s, censored="none", decimals=dec)


def parse_int_strict(raw: object) -> int | None:
    """Parse an exact non-negative or signed integer string; rejects decimals/NA."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    s = str(raw).strip()
    if not s:
        return None
    s = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)
    if re.fullmatch(r"[+-]?\d+", s):
        return int(s)
    return None


def grim_percentage_feasible(pct: NumericInterval, n: int, *, slack: Fraction = Fraction(0)) -> tuple[bool, int | None]:
    """Exact GRIM feasibility test for a percentage printed over denominator n > 0.

    Returns (True, witness_k) iff there exists integer k in [0, n] such that
    100*k/n lies in [pct.lo - slack, pct.hi + slack].
    """
    if n <= 0:
        return False, None
    lo = pct.lo - slack
    hi = pct.hi + slack
    # Solve lo <= 100*k/n <= hi  <=>  ceil(n*lo/100) <= k <= floor(n*hi/100)
    k_min_frac = (Fraction(n) * lo) / Fraction(100)
    k_max_frac = (Fraction(n) * hi) / Fraction(100)
    k_lo = max(0, math.ceil(k_min_frac))
    k_hi = min(n, math.floor(k_max_frac))
    if k_lo <= k_hi:
        return True, k_lo
    return False, None


def parse_age_years(raw: str | None) -> Fraction | None:
    """Parse ClinicalTrials.gov age strings like '18 Years', '6 Months', '2 Weeks', '3 Days', '30 Minutes'."""
    if not raw:
        return None
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(Year|Years|Month|Months|Week|Weeks|Day|Days|Hour|Hours|Minute|Minutes)\s*$", raw, re.I)
    if not m:
        return None
    val = Fraction(m.group(1))
    unit = m.group(2).lower().rstrip("s")
    if unit == "year":
        return val
    if unit == "month":
        return val / Fraction(12)
    if unit == "week":
        return val / Fraction(52)
    if unit == "day":
        return val / Fraction(365)
    if unit == "hour":
        return val / Fraction(365 * 24)
    if unit == "minute":
        return val / Fraction(365 * 24 * 60)
    return None
