"""Kuala Lumpur time for every timestamp a person reads.

The server can run in any timezone (containers default to UTC) and SQLite's
CURRENT_TIMESTAMP is always UTC, so nothing here depends on the process
timezone: instants are converted to KL explicitly.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

KL_TZ = ZoneInfo("Asia/Kuala_Lumpur")

# SQLite CURRENT_TIMESTAMP: UTC wall-clock with no zone marker.
_SQLITE_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


def now_kl() -> datetime:
    return datetime.now(KL_TZ)


def today_kl() -> str:
    """KL calendar date as YYYY-MM-DD."""
    return now_kl().date().isoformat()


def sqlite_utc_to_kl(raw: str | None) -> str | None:
    """Mark a SQLite CURRENT_TIMESTAMP value as a KL ISO 8601 instant.

    Left bare, "2026-12-05 06:52:57" is read as local time by browsers and
    the LLM, which puts it 8 hours early. Values that are not a bare SQLite
    timestamp (None, an already zoned string) are returned unchanged.
    """
    if isinstance(raw, str) and _SQLITE_UTC_RE.match(raw):
        utc = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        return utc.astimezone(KL_TZ).isoformat()
    return raw
