"""Wires settings, database and services together."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .core.clock import Clock, make_clock
from .core.config import Settings
from .core.db import Database
from .services.attendance import AttendanceService
from .services.inventory import InventoryService
from .services.leave import LeaveService
from .services.rooms import RoomService
from .services.tasks import TaskService
from .services.users import UserService
from .services.visitors import VisitorService

if TYPE_CHECKING:
    from .bots.base import BotModule


@dataclass
class Services:
    settings: Settings
    db: Database
    clock: Clock
    users: UserService
    leave: LeaveService
    attendance: AttendanceService
    rooms: RoomService
    tasks: TaskService
    visitors: VisitorService
    inventory: InventoryService
    modules: list["BotModule"] = field(default_factory=list)


def build_services(settings: Settings, db: Database | None = None, clock: Clock | None = None) -> Services:
    db = db or Database(settings.db_path)
    clock = clock or make_clock(settings.timezone)
    users = UserService(db, clock, settings.admin_ids)
    leave = LeaveService(db, users, clock, settings.annual_leave_days, settings.work_days)
    return Services(
        settings=settings,
        db=db,
        clock=clock,
        users=users,
        leave=leave,
        attendance=AttendanceService(db, users, leave, clock, settings.work_start, settings.late_grace_minutes),
        rooms=RoomService(db, users, clock),
        tasks=TaskService(db, users, clock),
        visitors=VisitorService(db, users, clock),
        inventory=InventoryService(db, users, clock),
    )
