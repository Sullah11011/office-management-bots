from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from ..core.clock import Clock
from ..core.db import Database
from ..core.errors import BotError
from ..core.parsing import to_iso
from .users import UserService

MIN_MINUTES, MAX_MINUTES = 15, 8 * 60


class RoomService:
    """Meeting-room booking with conflict detection."""

    def __init__(self, db: Database, users: UserService, clock: Clock) -> None:
        self.db = db
        self.users = users
        self.clock = clock

    def add_room(self, actor_id: int, name: str, capacity: int) -> sqlite3.Row:
        self.users.require_role(actor_id, "admin")
        name = name.strip()
        if not name:
            raise BotError("Room name can't be empty.")
        if capacity <= 0:
            raise BotError("Capacity must be at least 1.")
        if self.find(name):
            raise BotError(f"A room called '{name}' already exists.")
        with self.db.tx() as c:
            c.execute("INSERT INTO rooms (name, capacity) VALUES (?, ?)", (name, capacity))
        return self.find(name)

    def find(self, name: str) -> sqlite3.Row | None:
        return self.db.one("SELECT * FROM rooms WHERE name = ? COLLATE NOCASE", (name.strip(),))

    def require_room(self, name: str) -> sqlite3.Row:
        room = self.find(name)
        if room is None:
            names = ", ".join(r["name"] for r in self.list_rooms()) or "none yet"
            raise BotError(f"No room called '{name}'. Rooms: {names}.")
        return room

    def list_rooms(self) -> list[sqlite3.Row]:
        return self.db.all("SELECT * FROM rooms ORDER BY name")

    def _conflict(self, room_id: int, start: datetime, end: datetime) -> sqlite3.Row | None:
        return self.db.one(
            "SELECT b.*, u.name AS user_name FROM bookings b JOIN users u ON u.id = b.user_id "
            "WHERE b.room_id = ? AND b.status = 'active' AND b.start_at < ? AND b.end_at > ?",
            (room_id, to_iso(end), to_iso(start)),
        )

    def book(self, user_id: int, room_name: str, start: datetime, minutes: int, title: str = "") -> sqlite3.Row:
        self.users.require(user_id)
        room = self.require_room(room_name)
        if not MIN_MINUTES <= minutes <= MAX_MINUTES:
            raise BotError(f"Bookings must be between {MIN_MINUTES} minutes and {MAX_MINUTES // 60} hours.")
        if start < self.clock():
            raise BotError("You can't book a time in the past.")
        end = start + timedelta(minutes=minutes)
        with self.db.tx() as c:
            clash = self._conflict(room["id"], start, end)
            if clash:
                raise BotError(
                    f"{room['name']} is taken {clash['start_at'][11:]}–{clash['end_at'][11:]} "
                    f"by {clash['user_name']} ({clash['title'] or 'meeting'}). Try /free to see open rooms."
                )
            cur = c.execute(
                "INSERT INTO bookings (room_id, user_id, title, start_at, end_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (room["id"], user_id, title.strip(), to_iso(start), to_iso(end), to_iso(self.clock())),
            )
        return self.get(cur.lastrowid)

    def get(self, booking_id: int) -> sqlite3.Row | None:
        return self.db.one(
            "SELECT b.*, r.name AS room_name, u.name AS user_name FROM bookings b "
            "JOIN rooms r ON r.id = b.room_id JOIN users u ON u.id = b.user_id WHERE b.id = ?",
            (booking_id,),
        )

    def cancel(self, user_id: int, booking_id: int) -> sqlite3.Row:
        user = self.users.require(user_id)
        booking = self.get(booking_id)
        if booking is None or booking["status"] != "active":
            raise BotError(f"No active booking #{booking_id}.")
        if booking["user_id"] != user_id and user["role"] != "admin":
            raise BotError("You can only cancel your own bookings.")
        with self.db.tx() as c:
            c.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        return self.get(booking_id)

    def schedule(self, day: date, room_name: str | None = None) -> list[sqlite3.Row]:
        sql = (
            "SELECT b.*, r.name AS room_name, u.name AS user_name FROM bookings b "
            "JOIN rooms r ON r.id = b.room_id JOIN users u ON u.id = b.user_id "
            "WHERE b.status = 'active' AND substr(b.start_at, 1, 10) = ?"
        )
        params: tuple = (day.isoformat(),)
        if room_name:
            room = self.require_room(room_name)
            sql += " AND b.room_id = ?"
            params += (room["id"],)
        return self.db.all(sql + " ORDER BY b.start_at, r.name", params)

    def available(self, start: datetime, minutes: int) -> list[sqlite3.Row]:
        end = start + timedelta(minutes=minutes)
        return [r for r in self.list_rooms() if self._conflict(r["id"], start, end) is None]

    def mine(self, user_id: int) -> list[sqlite3.Row]:
        return self.db.all(
            "SELECT b.*, r.name AS room_name FROM bookings b JOIN rooms r ON r.id = b.room_id "
            "WHERE b.user_id = ? AND b.status = 'active' AND b.end_at >= ? ORDER BY b.start_at",
            (user_id, to_iso(self.clock())),
        )
