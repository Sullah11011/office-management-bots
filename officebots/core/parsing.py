"""Parsing and formatting helpers shared by every bot."""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

from .errors import BotError

ISO_FMT = "%Y-%m-%dT%H:%M"


def to_iso(dt: datetime) -> str:
    return dt.strftime(ISO_FMT)


def from_iso(value: str) -> datetime:
    return datetime.strptime(value, ISO_FMT)


def human(value: datetime | str | None) -> str:
    if value is None or value == "":
        return "—"
    dt = from_iso(value) if isinstance(value, str) else value
    return dt.strftime("%a %d %b %H:%M")


def hhmm(value: str | None) -> str:
    return value[11:16] if value else "—"


def parse_date(text: str, today: date) -> date:
    t = text.strip().lower()
    if t == "today":
        return today
    if t == "tomorrow":
        return today + timedelta(days=1)
    try:
        return date.fromisoformat(t)
    except ValueError:
        raise BotError(f"Couldn't read the date '{text}'. Use YYYY-MM-DD, 'today' or 'tomorrow'.")


def parse_time(text: str) -> time:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text.strip())
    if not match:
        raise BotError(f"Couldn't read the time '{text}'. Use HH:MM (24-hour), e.g. 14:30.")
    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59:
        raise BotError(f"'{text}' is not a valid time.")
    return time(hours, minutes)


def parse_datetime(text: str, now: datetime) -> datetime:
    parts = text.split()
    if len(parts) != 2:
        raise BotError(f"Couldn't read '{text}'. Use 'YYYY-MM-DD HH:MM', e.g. 'tomorrow 10:30'.")
    return datetime.combine(parse_date(parts[0], now.date()), parse_time(parts[1]))


def parse_duration(text: str) -> int:
    """Parse '90', '45m', '1h', '1h30m' into minutes."""
    t = text.strip().lower().replace(" ", "")
    if t.isdigit():
        minutes = int(t)
    else:
        match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m(?:in)?)?", t)
        if not t or not match or not any(match.groups()):
            raise BotError(f"Couldn't read the duration '{text}'. Use e.g. 30m, 1h or 1h30m.")
        minutes = int(match.group(1) or 0) * 60 + int(match.group(2) or 0)
    if minutes <= 0:
        raise BotError("Duration must be greater than zero.")
    return minutes


def parse_int(text: str, what: str = "number") -> int:
    try:
        return int(text.strip().lstrip("#"))
    except (ValueError, AttributeError):
        raise BotError(f"'{text}' is not a valid {what}.")


def split_args(args: str, usage: str, required: int, total: int) -> list[str]:
    """Split 'a | b | c' style arguments.

    `required` fields must be present and non-empty; the result is padded with
    empty strings up to `total` fields.
    """
    parts = [p.strip() for p in args.split("|")] if args.strip() else []
    if len(parts) < required or len(parts) > total or any(not p for p in parts[:required]):
        raise BotError(f"Usage: {usage}")
    return parts + [""] * (total - len(parts))


WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DEFAULT_WORK_DAYS = frozenset(range(5))  # Monday–Friday


def business_days(start: date, end: date, work_days: frozenset[int] = DEFAULT_WORK_DAYS) -> int:
    """Count working days between start and end, inclusive (weekday numbers: Mon=0 … Sun=6)."""
    if end < start:
        return 0
    days = 0
    current = start
    while current <= end:
        if current.weekday() in work_days:
            days += 1
        current += timedelta(days=1)
    return days
