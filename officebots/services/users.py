from __future__ import annotations

import sqlite3

from ..core.clock import Clock
from ..core.db import Database
from ..core.errors import BotError
from ..core.parsing import to_iso

ROLES = ("employee", "manager", "admin")
STAFF = ("manager", "admin")


class UserService:
    """Registration and role-based access control.

    Roles:
      employee — everyday use (check in, request leave, book rooms...)
      manager  — approves leave, sees team reports, handles supply requests
      admin    — everything a manager can do, plus configuration and role changes
    """

    def __init__(self, db: Database, clock: Clock, admin_ids: frozenset[int] = frozenset()) -> None:
        self.db = db
        self.clock = clock
        self.admin_ids = admin_ids

    def register(self, user_id: int, name: str, department: str = "") -> sqlite3.Row:
        name, department = name.strip(), department.strip()
        if not name:
            raise BotError("Please give your name, e.g. /register Ayesha Khan | Finance")
        if len(name) > 80 or len(department) > 60:
            raise BotError("Name or department is too long.")

        if self.get(user_id):
            with self.db.tx() as c:
                c.execute("UPDATE users SET name = ?, department = ? WHERE id = ?", (name, department, user_id))
            return self.get(user_id)

        role = "employee"
        if user_id in self.admin_ids:
            role = "admin"
        elif not self.admin_ids and not self.db.one("SELECT 1 FROM users WHERE role = 'admin'"):
            # Bootstrap: with no ADMIN_IDS configured, the first person to register is admin.
            role = "admin"

        with self.db.tx() as c:
            c.execute(
                "INSERT INTO users (id, name, role, department, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, name, role, department, to_iso(self.clock())),
            )
        return self.get(user_id)

    def get(self, user_id: int) -> sqlite3.Row | None:
        return self.db.one("SELECT * FROM users WHERE id = ?", (user_id,))

    def require(self, user_id: int) -> sqlite3.Row:
        user = self.get(user_id)
        if user is None:
            raise BotError("You're not registered yet. Send /register <your name> | <department> first.")
        return user

    def require_role(self, user_id: int, *roles: str) -> sqlite3.Row:
        user = self.require(user_id)
        if user["role"] not in roles:
            raise BotError(f"Only {' or '.join(roles)} users can do that.")
        return user

    def is_staff(self, user_id: int) -> bool:
        user = self.get(user_id)
        return bool(user and user["role"] in STAFF)

    def set_role(self, actor_id: int, target_id: int, role: str) -> sqlite3.Row:
        self.require_role(actor_id, "admin")
        role = role.strip().lower()
        if role not in ROLES:
            raise BotError(f"Role must be one of: {', '.join(ROLES)}.")
        if self.get(target_id) is None:
            raise BotError(f"No registered user with id {target_id}.")
        if target_id == actor_id and role != "admin":
            raise BotError("You can't remove your own admin role. Ask another admin.")
        with self.db.tx() as c:
            c.execute("UPDATE users SET role = ? WHERE id = ?", (role, target_id))
        return self.get(target_id)

    def all(self) -> list[sqlite3.Row]:
        return self.db.all("SELECT * FROM users ORDER BY name")

    def ids_with_roles(self, *roles: str) -> list[int]:
        marks = ",".join("?" * len(roles))
        return [r["id"] for r in self.db.all(f"SELECT id FROM users WHERE role IN ({marks})", roles)]

    def name(self, user_id: int) -> str:
        user = self.get(user_id)
        return user["name"] if user else f"user {user_id}"
