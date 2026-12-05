from __future__ import annotations

import asyncio
import datetime
import logging

import httpx

from auth.token_store import token_store
from services.kl_time import KL_TZ
from config import settings

logger = logging.getLogger("espet-backend.owner-briefing")


def _clean_ascii_16(text: str) -> str:
    ascii_str = (text or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(ascii_str.split())[:16].strip()


def _format_event_time(start_raw: str) -> tuple[str, str]:
    """Return (spoken_time, compact_hhmm) from an ISO dateTime or date string."""
    if not start_raw:
        return "soon", ""
    if "T" not in start_raw:
        return "today", "Today"
    try:
        dt = datetime.datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(KL_TZ)
        spoken = dt.strftime("%I:%M %p").lstrip("0")
        compact = dt.strftime("%H:%M")
        return spoken, compact
    except Exception:
        return "soon", ""


async def _fetch_next_calendar_event(access_token: str) -> dict | None:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    end_utc = now_utc + datetime.timedelta(hours=24)
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    "maxResults": "3",
                    "orderBy": "startTime",
                    "singleEvents": "true",
                    "timeMin": now_utc.isoformat(),
                    "timeMax": end_utc.isoformat(),
                },
            )
        if resp.status_code != 200:
            return None
        items = resp.json().get("items") or []
        if not items:
            return {"count": 0}
        ev = items[0]
        start_raw = (ev.get("start") or {}).get("dateTime") or (ev.get("start") or {}).get("date") or ""
        return {
            "count": len(items),
            "summary": str(ev.get("summary") or "Upcoming event").strip(),
            "start": start_raw,
        }
    except Exception as exc:
        logger.debug("Calendar briefing fetch skipped: %r", exc)
        return None


async def _fetch_unread_gmail_count(access_token: str) -> int | None:
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"q": "in:inbox is:unread", "maxResults": "10"},
            )
        if resp.status_code != 200:
            return None
        data = resp.json()
        msgs = data.get("messages") or []
        est = data.get("resultSizeEstimate")
        if len(msgs) < 10:
            return len(msgs)
        return int(est) if isinstance(est, int) and est >= len(msgs) else len(msgs)
    except Exception as exc:
        logger.debug("Gmail briefing fetch skipped: %r", exc)
        return None


async def build_owner_welcome_briefing(fallback_text: str | None = None) -> dict[str, str]:
    """Build a short spoken + OLED briefing using Google Calendar & Gmail if linked."""
    base_text = (fallback_text or settings.camera_owner_welcome_text or "Hi owner, welcome back.").strip()
    try:
        creds = await token_store.get_valid_credentials()
    except Exception as exc:
        logger.debug("Google credentials unavailable for briefing: %r", exc)
        creds = None

    if not creds or not getattr(creds, "token", None):
        return {
            "text": base_text,
            "display_title": "Owner Detected",
            "display_body": "Welcome Back",
        }

    cal_info, unread_count = await asyncio.gather(
        _fetch_next_calendar_event(creds.token),
        _fetch_unread_gmail_count(creds.token),
    )

    if cal_info is None and unread_count is None:
        return {
            "text": base_text,
            "display_title": "Owner Detected",
            "display_body": "Welcome Back",
        }

    parts = ["Welcome back!"]
    oled_body = "Welcome Back"

    if cal_info and cal_info.get("count", 0) > 0:
        summary = cal_info["summary"]
        spoken_time, compact_time = _format_event_time(cal_info.get("start", ""))
        parts.append(f"Your next event is {summary} at {spoken_time}.")
        oled_body = _clean_ascii_16(f"{compact_time} {summary}".strip()) or "Next Event Soon"
    elif cal_info is not None:
        parts.append("Your schedule is clear for the next 24 hours.")
        oled_body = "Schedule Clear"

    if isinstance(unread_count, int):
        if unread_count == 0:
            parts.append("You have no unread emails.")
        elif unread_count == 1:
            parts.append("You have 1 unread email.")
            if not (cal_info and cal_info.get("count", 0) > 0):
                oled_body = "1 Unread Mail"
        else:
            parts.append(f"You have {unread_count} unread emails.")
            if not (cal_info and cal_info.get("count", 0) > 0):
                oled_body = _clean_ascii_16(f"{unread_count} Unread Mails")

    return {
        "text": " ".join(parts),
        "display_title": "Welcome Back",
        "display_body": oled_body or "Welcome Back",
    }
