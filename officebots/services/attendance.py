from __future__ import annotations

import calendar
import sqlite3
from datetime import date, datetime, time, timedelta

from ..core.clock import Clock
from ..core.db import Database
from ..core.errors import BotError
from ..core.parsing import from_iso, to_iso
from .leave import LeaveService
from .users import UserService


class AttendanceService:
    """Daily check-in / check-out with late tracking and reports."""

    def __init__(
        self,
        db: Database,
        users: UserService,
        leave: LeaveService,
        clock: Clock,
        work_start: time = time(9, 0),
        grace_minutes: int = 15,
    ) -> None:
        self.db = db
        self.users = users
        self.leave = leave
        self.clock = clock
        self.work_start = work_start
        self.grace_minutes = grace_minutes

    def _today_row(self, user_id: int, day: date) -> sqlite3.Row | None:
        return self.db.one("SELECT * FROM attendance WHERE user_id = ? AND day = ?", (user_id, day.isoformat()))

    def check_in(self, user_id: int) -> sqlite3.Row:
        self.users.require(user_id)
        now = self.clock()
        existing = self._today_row(user_id, now.date())
        if existing:
            raise BotError(f"You already checked in today at {existing['check_in'][11:]}.")
        cutoff = datetime.combine(now.date(), self.work_start) + timedelta(minutes=self.grace_minutes)
        status = "late" if now > cutoff else "on_time"
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO attendance (user_id, day, check_in, status) VALUES (?, ?, ?, ?)",
                (user_id, now.date().isoformat(), to_iso(now), status),
            )
        return self._today_row(user_id, now.date())

    def check_out(self, user_id: int) -> tuple[sqlite3.Row, float]:
        self.users.require(user_id)
        now = self.clock()
        row = self._today_row(user_id, now.date())
        if row is None:
            raise BotError("You haven't checked in today. Use /checkin first.")
        if row["check_out"]:
            raise BotError(f"You already checked out today at {row['check_out'][11:]}.")
        with self.db.tx() as c:
            c.execute("UPDATE attendance SET check_out = ? WHERE id = ?", (to_iso(now), row["id"]))
        hours = (now - from_iso(row["check_in"])).total_seconds() / 3600
        return self._today_row(user_id, now.date()), round(hours, 2)

    def history(self, user_id: int, days: int = 7) -> list[sqlite3.Row]:
        self.users.require(user_id)
        since = (self.clock().date() - timedelta(days=days - 1)).isoformat()
        return self.db.all(
            "SELECT * FROM attendance WHERE user_id = ? AND day >= ? ORDER BY day DESC", (user_id, since)
        )

    def daily_report(self, day: date | None = None) -> list[dict]:
        day = day or self.clock().date()
        records = {
            r["user_id"]: r
            for r in self.db.all("SELECT * FROM attendance WHERE day = ?", (day.isoformat(),))
        }
        on_leave = self.leave.on_leave_ids(day)
        report = []
        for user in self.users.all():
            rec = records.get(user["id"])
            if rec:
                status = rec["status"]
            elif user["id"] in on_leave:
                status = "on_leave"
            else:
                status = "absent"
            report.append(
                {
                    "user_id": user["id"],
                    "name": user["name"],
                    "status": status,
                    "check_in": rec["check_in"] if rec else None,
                    "check_out": rec["check_out"] if rec else None,
                }
            )
        return report

    def monthly_summary(self, user_id: int, year: int, month: int) -> dict:
        self.users.require(user_id)
        if not 1 <= month <= 12:
            raise BotError("Month must be between 1 and 12.")
        prefix = f"{year:04d}-{month:02d}"
        rows = self.db.all(
            "SELECT * FROM attendance WHERE user_id = ? AND substr(day, 1, 7) = ?", (user_id, prefix)
        )
        hours = 0.0
        for r in rows:
            if r["check_out"]:
                hours += (from_iso(r["check_out"]) - from_iso(r["check_in"])).total_seconds() / 3600
        first = date(year, month, 1)
        last = date(year, month, calendar.monthrange(year, month)[1])
        return {
            "month": prefix,
            "days_present": len(rows),
            "on_time": sum(1 for r in rows if r["status"] == "on_time"),
            "late": sum(1 for r in rows if r["status"] == "late"),
            "hours": round(hours, 1),
            "leave_days": self.leave.leave_days_between(user_id, first, last),
        }
