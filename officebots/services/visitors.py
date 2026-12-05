from __future__ import annotations

import sqlite3
from datetime import date, datetime

from ..core.clock import Clock
from ..core.db import Database
from ..core.errors import BotError
from ..core.parsing import to_iso
from .users import UserService


class VisitorService:
    """Visitor pre-registration, front-desk check-in/out and badges."""

    def __init__(self, db: Database, users: UserService, clock: Clock) -> None:
        self.db = db
        self.users = users
        self.clock = clock

    def register(
        self,
        host_id: int,
        name: str,
        expected_at: datetime | None = None,
        company: str = "",
        purpose: str = "",
    ) -> sqlite3.Row:
        self.users.require(host_id)
        name = name.strip()
        if not name:
            raise BotError("Visitor name can't be empty.")
        with self.db.tx() as c:
            cur = c.execute(
                "INSERT INTO visitors (name, company, purpose, host_id, expected_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (name, company.strip(), purpose.strip(), host_id,
                 to_iso(expected_at) if expected_at else None, to_iso(self.clock())),
            )
        return self.get(cur.lastrowid)

    def walk_in(self, actor_id: int, name: str, host_id: int, company: str = "", purpose: str = "") -> sqlite3.Row:
        self.users.require(actor_id)
        if self.users.get(host_id) is None:
            raise BotError(f"No registered host with id {host_id}. See /users.")
        visitor = self.register(host_id, name, None, company, purpose)
        return self.check_in(actor_id, visitor["id"])

    def get(self, visitor_id: int) -> sqlite3.Row | None:
        return self.db.one(
            "SELECT v.*, u.name AS host_name FROM visitors v JOIN users u ON u.id = v.host_id WHERE v.id = ?",
            (visitor_id,),
        )

    def check_in(self, actor_id: int, visitor_id: int) -> sqlite3.Row:
        self.users.require(actor_id)
        visitor = self.get(visitor_id)
        if visitor is None:
            raise BotError(f"Visitor #{visitor_id} not found.")
        if visitor["checked_in_at"]:
            raise BotError(f"{visitor['name']} is already checked in (badge {visitor['badge']}).")
        now = self.clock()
        badge = f"V-{now:%m%d}-{visitor_id:04d}"
        with self.db.tx() as c:
            c.execute(
                "UPDATE visitors SET checked_in_at = ?, badge = ? WHERE id = ?", (to_iso(now), badge, visitor_id)
            )
        return self.get(visitor_id)

    def check_out(self, actor_id: int, visitor_id: int) -> sqlite3.Row:
        self.users.require(actor_id)
        visitor = self.get(visitor_id)
        if visitor is None:
            raise BotError(f"Visitor #{visitor_id} not found.")
        if not visitor["checked_in_at"]:
            raise BotError(f"{visitor['name']} hasn't checked in.")
        if visitor["checked_out_at"]:
            raise BotError(f"{visitor['name']} has already checked out.")
        with self.db.tx() as c:
            c.execute("UPDATE visitors SET checked_out_at = ? WHERE id = ?", (to_iso(self.clock()), visitor_id))
        return self.get(visitor_id)

    def on_site(self) -> list[sqlite3.Row]:
        return self.db.all(
            "SELECT v.*, u.name AS host_name FROM visitors v JOIN users u ON u.id = v.host_id "
            "WHERE v.checked_in_at IS NOT NULL AND v.checked_out_at IS NULL ORDER BY v.checked_in_at"
        )

    def expected(self, day: date) -> list[sqlite3.Row]:
        return self.db.all(
            "SELECT v.*, u.name AS host_name FROM visitors v JOIN users u ON u.id = v.host_id "
            "WHERE v.checked_in_at IS NULL AND (v.expected_at IS NULL OR substr(v.expected_at, 1, 10) = ?) "
            "AND substr(v.created_at, 1, 10) <= ? ORDER BY v.expected_at",
            (day.isoformat(), day.isoformat()),
        )
