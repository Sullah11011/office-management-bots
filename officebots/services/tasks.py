from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from ..core.clock import Clock
from ..core.db import Database
from ..core.errors import BotError
from ..core.parsing import to_iso
from .users import STAFF, UserService

PRIORITIES = ("low", "medium", "high")


class TaskService:
    """Task assignment, completion tracking and deadline reminders."""

    def __init__(self, db: Database, users: UserService, clock: Clock) -> None:
        self.db = db
        self.users = users
        self.clock = clock

    def create(
        self,
        creator_id: int,
        title: str,
        assignee_id: int | None = None,
        due_at: datetime | None = None,
        priority: str = "medium",
    ) -> sqlite3.Row:
        creator = self.users.require(creator_id)
        title = title.strip()
        if not title:
            raise BotError("Task title can't be empty.")
        if len(title) > 200:
            raise BotError("Task title is too long (max 200 characters).")
        assignee_id = creator_id if assignee_id is None else assignee_id
        if self.users.get(assignee_id) is None:
            raise BotError(f"No registered user with id {assignee_id}. See /users.")
        if assignee_id != creator_id and creator["role"] not in STAFF:
            raise BotError("Only managers and admins can assign tasks to other people.")
        priority = (priority or "medium").strip().lower()
        if priority not in PRIORITIES:
            raise BotError(f"Priority must be one of: {', '.join(PRIORITIES)}.")
        if due_at is not None and due_at < self.clock():
            raise BotError("The due date is in the past.")
        with self.db.tx() as c:
            cur = c.execute(
                "INSERT INTO tasks (title, assignee_id, creator_id, due_at, priority, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (title, assignee_id, creator_id, to_iso(due_at) if due_at else None, priority, to_iso(self.clock())),
            )
        return self.get(cur.lastrowid)

    def get(self, task_id: int) -> sqlite3.Row | None:
        return self.db.one(
            "SELECT t.*, a.name AS assignee_name, c.name AS creator_name FROM tasks t "
            "JOIN users a ON a.id = t.assignee_id JOIN users c ON c.id = t.creator_id WHERE t.id = ?",
            (task_id,),
        )

    def complete(self, user_id: int, task_id: int) -> sqlite3.Row:
        user = self.users.require(user_id)
        task = self.get(task_id)
        if task is None:
            raise BotError(f"Task #{task_id} not found.")
        if user_id not in (task["assignee_id"], task["creator_id"]) and user["role"] != "admin":
            raise BotError("You can only complete tasks assigned to you or created by you.")
        if task["status"] == "done":
            raise BotError(f"Task #{task_id} is already done.")
        with self.db.tx() as c:
            c.execute(
                "UPDATE tasks SET status = 'done', completed_at = ? WHERE id = ?", (to_iso(self.clock()), task_id)
            )
        return self.get(task_id)

    def for_user(self, user_id: int, include_done: bool = False) -> list[sqlite3.Row]:
        self.users.require(user_id)
        status = "" if include_done else "AND t.status = 'open'"
        return self.db.all(
            "SELECT t.*, c.name AS creator_name FROM tasks t JOIN users c ON c.id = t.creator_id "
            f"WHERE t.assignee_id = ? {status} "
            "ORDER BY t.status, t.due_at IS NULL, t.due_at, "
            "CASE t.priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END",
            (user_id,),
        )

    def overdue(self) -> list[sqlite3.Row]:
        return self.db.all(
            "SELECT t.*, a.name AS assignee_name FROM tasks t JOIN users a ON a.id = t.assignee_id "
            "WHERE t.status = 'open' AND t.due_at IS NOT NULL AND t.due_at < ? ORDER BY t.due_at",
            (to_iso(self.clock()),),
        )

    def due_reminders(self, window_minutes: int = 60) -> list[sqlite3.Row]:
        """Open tasks due within the window that haven't been reminded yet. Marks them reminded."""
        horizon = to_iso(self.clock() + timedelta(minutes=window_minutes))
        with self.db.tx() as c:
            rows = c.execute(
                "SELECT * FROM tasks WHERE status = 'open' AND reminded = 0 AND due_at IS NOT NULL AND due_at <= ?",
                (horizon,),
            ).fetchall()
            c.executemany("UPDATE tasks SET reminded = 1 WHERE id = ?", [(r["id"],) for r in rows])
        return rows
