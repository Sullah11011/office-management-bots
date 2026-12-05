from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from officebots.app import build_services
from officebots.bots import select_modules
from officebots.core.config import Settings
from officebots.core.db import Database

ADMIN, MANAGER, ALICE, BOB = 100, 200, 300, 400


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def set(self, **kwargs) -> None:
        self.now = self.now.replace(**kwargs)

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 12, 7, 8, 50))  # a Monday morning


@pytest.fixture
def s(clock):
    settings = Settings(db_path=":memory:", admin_ids=frozenset({ADMIN}))
    services = build_services(settings, db=Database(":memory:"), clock=clock)
    services.modules = select_modules()
    services.users.register(ADMIN, "Admin Ali", "Operations")
    services.users.register(MANAGER, "Manager Maria", "Engineering")
    services.users.register(ALICE, "Alice", "Engineering")
    services.users.register(BOB, "Bob", "Finance")
    services.users.set_role(ADMIN, MANAGER, "manager")
    return services
