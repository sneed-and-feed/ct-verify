"""Interval algebra for partial ISO-8601 dates returned by ClinicalTrials.gov."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date
from typing import Literal

DatePrecision = Literal["year", "month", "day"]

_YMD_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_YM_RE = re.compile(r"^(\d{4})-(\d{2})$")
_Y_RE = re.compile(r"^(\d{4})$")


@dataclass(frozen=True)
class DateInterval:
    """Closed calendar interval [lo, hi] for exact or partial dates."""

    lo: date
    hi: date
    raw: str
    precision: DatePrecision

    def strictly_after(self, other: DateInterval) -> bool:
        """True iff every date in self is strictly later than every date in other."""
        return self.lo > other.hi

    def strictly_before(self, other: DateInterval) -> bool:
        """True iff every date in self is strictly earlier than every date in other."""
        return self.hi < other.lo

    def min_gap_days(self, other: DateInterval) -> int:
        """Minimum positive day gap self - other when self.strictly_after(other)."""
        return (self.lo - other.hi).days


def parse_date_interval(raw: str | None) -> DateInterval | None:
    """Parse 'YYYY', 'YYYY-MM', or 'YYYY-MM-DD' into an exact closed DateInterval."""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    try:
        m = _YMD_RE.match(s)
        if m:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return DateInterval(lo=d, hi=d, raw=s, precision="day")
        m = _YM_RE.match(s)
        if m:
            y, mo = int(m.group(1)), int(m.group(2))
            last = calendar.monthrange(y, mo)[1]
            return DateInterval(lo=date(y, mo, 1), hi=date(y, mo, last), raw=s, precision="month")
        m = _Y_RE.match(s)
        if m:
            y = int(m.group(1))
            return DateInterval(lo=date(y, 1, 1), hi=date(y, 12, 31), raw=s, precision="year")
    except ValueError:
        return None
    return None
