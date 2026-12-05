from __future__ import annotations

import sqlite3

from ..core.clock import Clock
from ..core.db import Database
from ..core.errors import BotError
from ..core.parsing import to_iso
from .users import STAFF, UserService


class InventoryService:
    """Office supplies: stock levels, staff requests, fulfilment and low-stock alerts."""

    def __init__(self, db: Database, users: UserService, clock: Clock) -> None:
        self.db = db
        self.users = users
        self.clock = clock

    def find(self, name: str) -> sqlite3.Row | None:
        return self.db.one("SELECT * FROM inventory_items WHERE name = ? COLLATE NOCASE", (name.strip(),))

    def require_item(self, name: str) -> sqlite3.Row:
        item = self.find(name)
        if item is None:
            raise BotError(f"No item called '{name}'. See /stock.")
        return item

    def add_item(self, actor_id: int, name: str, quantity: int, unit: str = "pcs", reorder_level: int = 5) -> sqlite3.Row:
        self.users.require_role(actor_id, *STAFF)
        name = name.strip()
        if not name:
            raise BotError("Item name can't be empty.")
        if quantity < 0 or reorder_level < 0:
            raise BotError("Quantity and reorder level can't be negative.")
        if self.find(name):
            raise BotError(f"'{name}' already exists. Use /restock to add more.")
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO inventory_items (name, quantity, unit, reorder_level) VALUES (?, ?, ?, ?)",
                (name, quantity, unit.strip() or "pcs", reorder_level),
            )
        return self.find(name)

    def restock(self, actor_id: int, name: str, quantity: int) -> sqlite3.Row:
        self.users.require_role(actor_id, *STAFF)
        item = self.require_item(name)
        if quantity <= 0:
            raise BotError("Restock quantity must be positive.")
        with self.db.tx() as c:
            c.execute("UPDATE inventory_items SET quantity = quantity + ? WHERE id = ?", (quantity, item["id"]))
        return self.find(name)

    def stock(self) -> list[sqlite3.Row]:
        return self.db.all("SELECT * FROM inventory_items ORDER BY name")

    def low_stock(self) -> list[sqlite3.Row]:
        return self.db.all("SELECT * FROM inventory_items WHERE quantity <= reorder_level ORDER BY quantity")

    def request(self, user_id: int, item_name: str, quantity: int) -> sqlite3.Row:
        self.users.require(user_id)
        item = self.require_item(item_name)
        if quantity <= 0:
            raise BotError("Quantity must be positive.")
        with self.db.tx() as c:
            cur = c.execute(
                "INSERT INTO supply_requests (item_id, user_id, quantity, created_at) VALUES (?, ?, ?, ?)",
                (item["id"], user_id, quantity, to_iso(self.clock())),
            )
        return self.get_request(cur.lastrowid)

    def get_request(self, request_id: int) -> sqlite3.Row | None:
        return self.db.one(
            "SELECT s.*, i.name AS item_name, i.unit AS unit, i.quantity AS in_stock, u.name AS user_name "
            "FROM supply_requests s JOIN inventory_items i ON i.id = s.item_id JOIN users u ON u.id = s.user_id "
            "WHERE s.id = ?",
            (request_id,),
        )

    def pending_requests(self) -> list[sqlite3.Row]:
        return self.db.all(
            "SELECT s.*, i.name AS item_name, i.unit AS unit, i.quantity AS in_stock, u.name AS user_name "
            "FROM supply_requests s JOIN inventory_items i ON i.id = s.item_id JOIN users u ON u.id = s.user_id "
            "WHERE s.status = 'pending' ORDER BY s.created_at"
        )

    def _pending_or_fail(self, request_id: int) -> sqlite3.Row:
        req = self.get_request(request_id)
        if req is None:
            raise BotError(f"Supply request #{request_id} not found.")
        if req["status"] != "pending":
            raise BotError(f"Request #{request_id} is already {req['status']}.")
        return req

    def fulfil(self, actor_id: int, request_id: int) -> sqlite3.Row:
        self.users.require_role(actor_id, *STAFF)
        req = self._pending_or_fail(request_id)
        with self.db.tx() as c:
            item = c.execute("SELECT quantity FROM inventory_items WHERE id = ?", (req["item_id"],)).fetchone()
            if item["quantity"] < req["quantity"]:
                raise BotError(
                    f"Only {item['quantity']} {req['unit']} of {req['item_name']} in stock; "
                    f"request needs {req['quantity']}. Restock first."
                )
            c.execute("UPDATE inventory_items SET quantity = quantity - ? WHERE id = ?", (req["quantity"], req["item_id"]))
            c.execute(
                "UPDATE supply_requests SET status = 'fulfilled', handled_by = ?, handled_at = ? WHERE id = ?",
                (actor_id, to_iso(self.clock()), request_id),
            )
        return self.get_request(request_id)

    def reject(self, actor_id: int, request_id: int, note: str = "") -> sqlite3.Row:
        self.users.require_role(actor_id, *STAFF)
        self._pending_or_fail(request_id)
        with self.db.tx() as c:
            c.execute(
                "UPDATE supply_requests SET status = 'rejected', handled_by = ?, note = ?, handled_at = ? WHERE id = ?",
                (actor_id, note.strip(), to_iso(self.clock()), request_id),
            )
        return self.get_request(request_id)
