"""
Pure-Python 5-field calendar cron parser, validator, and next-run evaluator.

Evaluates `minute hour day_of_month month day_of_week` in an explicit IANA
timezone (`ZoneInfo`) with zero external dependencies.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

_MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_DOW_NAMES = {
    "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6,
}

_DOW_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def _parse_token(tok: str, names: dict[str, int] | None = None) -> int:
    low = tok.strip().lower()
    if names and low in names:
        return names[low]
    return int(low)


def _parse_field(
    field: str,
    low: int,
    high: int,
    *,
    names: dict[str, int] | None = None,
    wrap_seven_to_zero: bool = False,
) -> set[int]:
    out: set[int] = set()
    raw = field.strip()
    if not raw:
        raise ValueError("empty cron field")

    for part in raw.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"invalid list item in '{field}'")

        step = 1
        if "/" in part:
            base, step_str = part.split("/", 1)
            step = int(step_str)
            if step <= 0:
                raise ValueError(f"step must be positive in '{field}'")
        else:
            base = part

        if base == "*":
            start, end = low, high
        elif "-" in base:
            a_str, b_str = base.split("-", 1)
            start = _parse_token(a_str, names)
            end = _parse_token(b_str, names)
            if wrap_seven_to_zero and end == 7 and start <= 6:
                pass
            elif start > end:
                raise ValueError(f"range start > end in '{field}'")
        else:
            val = _parse_token(base, names)
            start = end = val

        if start < low or end > high:
            raise ValueError(f"value out of bounds [{low}..{high}] in '{field}'")

        for v in range(start, end + 1, step):
            out.add(0 if (wrap_seven_to_zero and v == 7) else v)

    if not out:
        raise ValueError(f"no values matched in '{field}'")
    return out


def parse_cron_expr(expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int], bool, bool]:
    parts = (expr or "").strip().split()
    if len(parts) != 5:
        raise ValueError("cron_expr must have exactly 5 fields: minute hour dom month dow")

    minutes = _parse_field(parts[0], 0, 59)
    hours = _parse_field(parts[1], 0, 23)
    doms = _parse_field(parts[2], 1, 31)
    months = _parse_field(parts[3], 1, 12, names=_MONTH_NAMES)
    dows = _parse_field(parts[4], 0, 7, names=_DOW_NAMES, wrap_seven_to_zero=True)
    dom_wild = parts[2].strip() == "*"
    dow_wild = parts[4].strip() == "*"
    return minutes, hours, doms, months, dows, dom_wild, dow_wild


def validate_cron_expr(expr: str) -> str | None:
    """Return an error string if invalid, or None if valid."""
    try:
        parse_cron_expr(expr)
        return None
    except ValueError as exc:
        return str(exc)


def next_cron_epoch(expr: str, tz_name: str = "Asia/Kuala_Lumpur", after_epoch: int | None = None) -> int:
    """Compute the next Unix epoch strictly after `after_epoch` in `tz_name`."""
    import time

    minutes, hours, doms, months, dows, dom_wild, dow_wild = parse_cron_expr(expr)
    tz = ZoneInfo(tz_name or "Asia/Kuala_Lumpur")
    base = int(after_epoch if after_epoch is not None else time.time())
    start_ts = ((base // 60) + 1) * 60
    cur = datetime.fromtimestamp(start_ts, tz=tz)

    # Scan up to 366 days (527,040 minutes)
    for _ in range(527040):
        if cur.month in months and cur.hour in hours and cur.minute in minutes:
            # Python weekday(): Mon=0..Sun=6 -> cron dow: Sun=0, Mon=1..Sat=6
            cron_dow = (cur.weekday() + 1) % 7
            dom_match = cur.day in doms
            dow_match = cron_dow in dows
            if dom_wild and dow_wild:
                day_ok = True
            elif dom_wild:
                day_ok = dow_match
            elif dow_wild:
                day_ok = dom_match
            else:
                day_ok = dom_match or dow_match
            if day_ok:
                return int(cur.timestamp())
        cur += timedelta(minutes=1)

    raise ValueError(f"No matching run time within 1 year for cron '{expr}'")


def describe_cron_expr(expr: str) -> str:
    """Return a concise human-readable description for common 5-field cron expressions."""
    parts = (expr or "").strip().split()
    if len(parts) != 5:
        return expr
    m_raw, h_raw, dom_raw, mon_raw, dow_raw = parts
    try:
        _, _, _, _, dows, dom_wild, dow_wild = parse_cron_expr(expr)
    except ValueError:
        return expr

    if m_raw.startswith("*/") and h_raw == "*" and dom_wild and mon_raw == "*" and dow_wild:
        return f"Every {m_raw[2:]} min"

    if m_raw.isdigit() and h_raw.isdigit() and dom_wild and mon_raw == "*":
        hhmm = f"{int(h_raw):02d}:{int(m_raw):02d}"
        if dow_wild or dows == {0, 1, 2, 3, 4, 5, 6}:
            return f"Daily at {hhmm}"
        if dows == {1, 2, 3, 4, 5}:
            return f"Weekdays at {hhmm}"
        if dows == {0, 6}:
            return f"Weekends at {hhmm}"
        order = [1, 2, 3, 4, 5, 6, 0]
        names = [_DOW_LABELS[d] for d in order if d in dows]
        return f"{', '.join(names)} at {hhmm}"

    return expr
