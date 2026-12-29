"""When a slide is on the air, or a section is on the menu. Everything is
judged in the store's own time zone, so "11:00–14:00" means lunchtime at the
shop, wherever the server is.
"""
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def clean_time(v):
    """HH:MM, or None for "no limit"."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    v = v.strip()
    if not TIME.match(v):
        raise ValueError("Times look like 06:30 or 14:00.")
    return v


def clean_days(v):
    """Weekdays 0 (Monday) to 6, sorted; None (or empty) means every day."""
    if not v:
        return None
    if any(not isinstance(d, int) or d < 0 or d > 6 for d in v):
        raise ValueError("Days are 0 (Monday) to 6 (Sunday).")
    return sorted(set(v))


def utcnow() -> datetime:
    """The one clock. Tests replace this to step through a schedule."""
    return datetime.now(timezone.utc)


def local_now(tz_name: str) -> datetime:
    return utcnow().astimezone(ZoneInfo(tz_name))


def on_air(slide, now_local: datetime) -> bool:
    if not slide.is_active:
        return False
    today = now_local.date().isoformat()
    if slide.start_date and today < slide.start_date:
        return False
    if slide.end_date and today > slide.end_date:
        return False
    return in_window(slide, now_local)


def in_window(obj, now_local: datetime) -> bool:
    """Its days and its from/to times, for anything that has them: a slide,
    or a section shown only at breakfast."""
    if obj.days and now_local.weekday() not in obj.days:
        return False
    hhmm = now_local.strftime("%H:%M")
    start, end = obj.start_time, obj.end_time
    if start and end:
        # A window that runs past midnight (21:00–02:00) wraps around.
        inside = (start <= hhmm < end) if start <= end else (hhmm >= start or hhmm < end)
        if not inside:
            return False
    elif start and hhmm < start:
        return False
    elif end and hhmm >= end:
        return False
    return True
