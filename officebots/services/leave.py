from __future__ import annotations

import sqlite3
from datetime import date

from ..core.clock import Clock
from ..core.db import Database
from ..core.errors import BotError
from ..core.parsing import DEFAULT_WORK_DAYS, business_days, to_iso
from .users import STAFF, UserService

LEAVE_TYPES = ("annual", "sick", "casual", "unpaid")


class LeaveService:
    """Leave requests with approval workflow and annual-leave balances."""

    def __init__(self, db: Database, users: UserService, clock: Clock, annual_allowance: int = 20,
                 work_days: frozenset[int] = DEFAULT_WORK_DAYS) -> None:
        self.db = db
        self.users = users
        self.clock = clock
        self.annual_allowance = annual_allowance
        self.work_days = work_days

    def request(self, user_id: int, leave_type: str, start: date, end: date, reason: str = "") -> sqlite3.Row:
        self.users.require(user_id)
        leave_type = leave_type.strip().lower()
        if leave_type not in LEAVE_TYPES:
            raise BotError(f"Leave type must be one of: {', '.join(LEAVE_TYPES)}.")
        if end < start:
            raise BotError("End date can't be before the start date.")
        today = self.clock().date()
        if start < today and leave_type != "sick":
            raise BotError("Only sick leave can be requested for past dates.")
        days = business_days(start, end, self.work_days)
        if days == 0:
            raise BotError("That range has no working days.")

        overlap = self.db.one(
            "SELECT id FROM leave_requests WHERE user_id = ? AND status IN ('pending', 'approved') "
            "AND start_date <= ? AND end_date >= ?",
            (user_id, end.isoformat(), start.isoformat()),
        )
        if overlap:
            raise BotError(f"This overlaps your existing leave request #{overlap['id']}.")

        if leave_type == "annual":
            bal = self.balance(user_id, start.year)
            if days > bal["available"]:
                raise BotError(
                    f"Not enough annual leave: you asked for {days} day(s) but have {bal['available']} available "
                    f"({bal['used']} used, {bal['pending']} pending of {bal['allowance']})."
                )

        with self.db.tx() as c:
            cur = c.execute(
                "INSERT INTO leave_requests (user_id, leave_type, start_date, end_date, days, reason, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, leave_type, start.isoformat(), end.isoformat(), days, reason.strip(), to_iso(self.clock())),
            )
        return self.get(cur.lastrowid)

    def get(self, request_id: int) -> sqlite3.Row | None:
        return self.db.one(
            "SELECT l.*, u.name AS user_name FROM leave_requests l JOIN users u ON u.id = l.user_id WHERE l.id = ?",
            (request_id,),
        )

    def balance(self, user_id: int, year: int | None = None) -> dict:
        year = year or self.clock().year
        rows = self.db.all(
            "SELECT status, COALESCE(SUM(days), 0) AS days FROM leave_requests "
            "WHERE user_id = ? AND leave_type = 'annual' AND substr(start_date, 1, 4) = ? "
            "AND status IN ('approved', 'pending') GROUP BY status",
            (user_id, str(year)),
        )
        totals = {r["status"]: r["days"] for r in rows}
        used, pending = totals.get("approved", 0), totals.get("pending", 0)
        return {
            "year": year,
            "allowance": self.annual_allowance,
            "used": used,
            "pending": pending,
            "remaining": self.annual_allowance - used,
            "available": self.annual_allowance - used - pending,
        }

    def review(self, reviewer_id: int, request_id: int, approve: bool, note: str = "") -> sqlite3.Row:
        self.users.require_role(reviewer_id, *STAFF)
        req = self.get(request_id)
        if req is None:
            raise BotError(f"Leave request #{request_id} not found.")
        if req["user_id"] == reviewer_id:
            raise BotError("You can't review your own leave request.")
        if req["status"] != "pending":
            raise BotError(f"Request #{request_id} is already {req['status']}.")
        with self.db.tx() as c:
            c.execute(
                "UPDATE leave_requests SET status = ?, reviewer_id = ?, review_note = ?, reviewed_at = ? WHERE id = ?",
                ("approved" if approve else "rejected", reviewer_id, note.strip(), to_iso(self.clock()), request_id),
            )
        return self.get(request_id)

    def cancel(self, user_id: int, request_id: int) -> sqlite3.Row:
        req = self.get(request_id)
        if req is None or req["user_id"] != user_id:
            raise BotError(f"You have no leave request #{request_id}.")
        today = self.clock().date().isoformat()
        if req["status"] == "pending" or (req["status"] == "approved" and req["start_date"] > today):
            with self.db.tx() as c:
                c.execute("UPDATE leave_requests SET status = 'cancelled' WHERE id = ?", (request_id,))
            return self.get(request_id)
        raise BotError(f"Request #{request_id} is {req['status']} and can no longer be cancelled.")

    def mine(self, user_id: int, limit: int = 10) -> list[sqlite3.Row]:
        return self.db.all(
            "SELECT * FROM leave_requests WHERE user_id = ? ORDER BY start_date DESC LIMIT ?", (user_id, limit)
        )

    def pending(self) -> list[sqlite3.Row]:
        return self.db.all(
            "SELECT l.*, u.name AS user_name FROM leave_requests l JOIN users u ON u.id = l.user_id "
            "WHERE l.status = 'pending' ORDER BY l.start_date"
        )

    def on_leave_ids(self, day: date) -> set[int]:
        d = day.isoformat()
        rows = self.db.all(
            "SELECT user_id FROM leave_requests WHERE status = 'approved' AND start_date <= ? AND end_date >= ?",
            (d, d),
        )
        return {r["user_id"] for r in rows}

    def leave_days_between(self, user_id: int, start: date, end: date) -> int:
        rows = self.db.all(
            "SELECT start_date, end_date FROM leave_requests WHERE user_id = ? AND status = 'approved' "
            "AND start_date <= ? AND end_date >= ?",
            (user_id, end.isoformat(), start.isoformat()),
        )
        total = 0
        for r in rows:
            s = max(start, date.fromisoformat(r["start_date"]))
            e = min(end, date.fromisoformat(r["end_date"]))
            total += business_days(s, e, self.work_days)
        return total
