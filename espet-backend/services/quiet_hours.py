"""Quiet / Sleep Hours evaluation and validation for ESPET proactive engines."""

from __future__ import annotations

import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

DEFAULT_QUIET_HOURS_ENABLED = False
DEFAULT_QUIET_HOURS_START = "23:00"
DEFAULT_QUIET_HOURS_END = "07:00"
DEFAULT_QUIET_HOURS_MODE = "suppress"
QUIET_HOURS_MODES = ("suppress", "silent")
DEFAULT_TIMEZONE = "Asia/Kuala_Lumpur"

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def validate_hhmm(value: object) -> str | None:
    """Validate a 24-hour 'HH:MM' string and return it trimmed, or None if invalid."""
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    if not _HHMM_RE.match(trimmed):
        return None
    return trimmed


def parse_hhmm_minutes(value: str) -> int | None:
    """Convert a valid 'HH:MM' string to minutes since midnight (0..1439)."""
    valid = validate_hhmm(value)
    if valid is None:
        return None
    hh, mm = valid.split(":", 1)
    return int(hh) * 60 + int(mm)


def normalize_quiet_hours(dev: dict | None) -> dict:
    """Return normalized quiet-hours settings merged with safe defaults."""
    d = dev if isinstance(dev, dict) else {}
    enabled = bool(d.get("quiet_hours_enabled", DEFAULT_QUIET_HOURS_ENABLED))
    start = validate_hhmm(d.get("quiet_hours_start")) or DEFAULT_QUIET_HOURS_START
    end = validate_hhmm(d.get("quiet_hours_end")) or DEFAULT_QUIET_HOURS_END
    raw_mode = d.get("quiet_hours_mode")
    mode = raw_mode if raw_mode in QUIET_HOURS_MODES else DEFAULT_QUIET_HOURS_MODE
    tz_raw = d.get("timezone")
    timezone = str(tz_raw).strip() if isinstance(tz_raw, str) and tz_raw.strip() else DEFAULT_TIMEZONE
    return {
        "enabled": enabled,
        "start": start,
        "end": end,
        "mode": mode,
        "timezone": timezone,
    }


def _resolve_zone(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo(DEFAULT_TIMEZONE)


def is_quiet_hours_active(dev: dict | None, now_epoch: float | int | None = None) -> bool:
    """Return True when quiet hours are enabled and now falls inside [start, end)."""
    cfg = normalize_quiet_hours(dev)
    if not cfg["enabled"]:
        return False
    start_m = parse_hhmm_minutes(cfg["start"])
    end_m = parse_hhmm_minutes(cfg["end"])
    if start_m is None or end_m is None or start_m == end_m:
        return False

    ts = float(now_epoch) if now_epoch is not None else time.time()
    tz = _resolve_zone(cfg["timezone"])
    local_dt = datetime.fromtimestamp(ts, tz=tz)
    now_m = local_dt.hour * 60 + local_dt.minute

    if start_m < end_m:
        return start_m <= now_m < end_m
    return now_m >= start_m or now_m < end_m


def quiet_hours_status(dev: dict | None, now_epoch: float | int | None = None) -> dict:
    """Return normalized quiet-hours configuration along with active evaluation."""
    cfg = normalize_quiet_hours(dev)
    return {
        **cfg,
        "active": is_quiet_hours_active(dev, now_epoch=now_epoch),
    }
