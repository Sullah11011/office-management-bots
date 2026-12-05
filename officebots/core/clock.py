from __future__ import annotations

from datetime import datetime
from typing import Callable
from zoneinfo import ZoneInfo

Clock = Callable[[], datetime]


def make_clock(timezone: str) -> Clock:
    """Return a function giving the current local time (naive, minute precision).

    All timestamps in the database are naive local times in the office time zone,
    which keeps queries and display simple.
    """
    zone = ZoneInfo(timezone)

    def now() -> datetime:
        return datetime.now(zone).replace(tzinfo=None, second=0, microsecond=0)

    return now
