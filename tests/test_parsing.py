from datetime import date, datetime

import pytest

from officebots.core.errors import BotError
from officebots.core.parsing import business_days, parse_date, parse_datetime, parse_duration, split_args


def test_parse_date_keywords():
    today = date(2026, 12, 7)
    assert parse_date("today", today) == today
    assert parse_date("Tomorrow", today) == date(2026, 12, 8)
    assert parse_date("2026-12-25", today) == date(2026, 12, 25)
    with pytest.raises(BotError):
        parse_date("25/12/2026", today)


def test_parse_datetime():
    now = datetime(2026, 12, 7, 8, 0)
    assert parse_datetime("tomorrow 14:30", now) == datetime(2026, 12, 8, 14, 30)
    for bad in ("tomorrow", "2026-12-08 25:00", "2026-12-08 9am"):
        with pytest.raises(BotError):
            parse_datetime(bad, now)


@pytest.mark.parametrize("text,minutes", [("90", 90), ("45m", 45), ("1h", 60), ("1h30m", 90), ("2h 15m", 135), ("30min", 30)])
def test_parse_duration(text, minutes):
    assert parse_duration(text) == minutes


@pytest.mark.parametrize("bad", ["", "abc", "0", "h"])
def test_parse_duration_rejects(bad):
    with pytest.raises(BotError):
        parse_duration(bad)


def test_split_args():
    assert split_args("a | b", "u", 1, 3) == ["a", "b", ""]
    with pytest.raises(BotError):
        split_args("", "u", 1, 2)
    with pytest.raises(BotError):
        split_args("a|b|c", "u", 1, 2)
    with pytest.raises(BotError):
        split_args(" | b", "u", 1, 2)


def test_business_days():
    assert business_days(date(2026, 12, 7), date(2026, 12, 13)) == 5  # Mon..Sun
    assert business_days(date(2026, 12, 12), date(2026, 12, 13)) == 0  # weekend
    assert business_days(date(2026, 12, 8), date(2026, 12, 7)) == 0


def test_work_days_env(monkeypatch):
    from officebots.core.config import Settings
    monkeypatch.setenv("WORK_DAYS", "mon,tue,wed,thu,fri,sat")
    assert Settings.from_env().work_days == frozenset(range(6))
