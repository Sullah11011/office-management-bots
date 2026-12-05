from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import time

try:  # python-dotenv is optional
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None


def _parse_time(value: str) -> time:
    hours, minutes = value.strip().split(":")
    return time(int(hours), int(minutes))


def _parse_ids(value: str) -> frozenset[int]:
    return frozenset(int(x) for x in value.replace(" ", "").split(",") if x)


def _parse_days(value: str) -> frozenset[int]:
    names = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    days = set()
    for part in value.lower().replace(" ", "").split(","):
        if part:
            if part[:3] not in names:
                raise ValueError(f"WORK_DAYS: unknown day '{part}'")
            days.add(names.index(part[:3]))
    return frozenset(days) or frozenset(range(5))


def _parse_list(value: str) -> tuple[str, ...]:
    return tuple(x.strip().lower() for x in value.split(",") if x.strip())


@dataclass(frozen=True)
class Settings:
    telegram_token: str | None = None
    db_path: str = "data/office.db"
    timezone: str = "Asia/Karachi"
    work_start: time = time(9, 0)
    work_days: frozenset[int] = frozenset(range(5))  # Mon=0 … Sun=6
    late_grace_minutes: int = 15
    annual_leave_days: int = 20
    admin_ids: frozenset[int] = field(default_factory=frozenset)
    reminder_interval_minutes: int = 15
    reminder_window_minutes: int = 60
    daily_digest_time: time = time(10, 0)
    enabled_bots: tuple[str, ...] = ()  # empty means "all bots"

    @classmethod
    def from_env(cls) -> "Settings":
        if load_dotenv is not None:
            load_dotenv()
        env = os.environ.get
        return cls(
            telegram_token=env("TELEGRAM_BOT_TOKEN") or None,
            db_path=env("OFFICEBOTS_DB", "data/office.db"),
            timezone=env("OFFICEBOTS_TIMEZONE", "Asia/Karachi"),
            work_start=_parse_time(env("WORK_START", "09:00")),
            work_days=_parse_days(env("WORK_DAYS", "mon,tue,wed,thu,fri")),
            late_grace_minutes=int(env("LATE_GRACE_MINUTES", "15")),
            annual_leave_days=int(env("ANNUAL_LEAVE_DAYS", "20")),
            admin_ids=_parse_ids(env("ADMIN_IDS", "")),
            reminder_interval_minutes=int(env("REMINDER_INTERVAL_MINUTES", "15")),
            reminder_window_minutes=int(env("REMINDER_WINDOW_MINUTES", "60")),
            daily_digest_time=_parse_time(env("DAILY_DIGEST_TIME", "10:00")),
            enabled_bots=_parse_list(env("ENABLED_BOTS", "")),
        )
