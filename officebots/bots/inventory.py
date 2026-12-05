"""Inventory bot: office supplies, requests and low-stock alerts."""
from __future__ import annotations

from ..core.errors import BotError
from ..core.parsing import parse_int, split_args
from .base import BotModule, Command, Job, Response, notify_many


def _item(i) -> str:
    flag = " ⚠️ low" if i["quantity"] <= i["reorder_level"] else ""
    return f"• {i['name']}: {i['quantity']} {i['unit']}{flag}"


def stock(s, uid: int, args: str) -> Response:
    s.users.require(uid)
    rows = s.inventory.stock()
    if not rows:
        return Response("No items in inventory yet.")
    return Response("📦 Stock:\n" + "\n".join(_item(i) for i in rows))


def additem(s, uid: int, args: str) -> Response:
    name, qty, unit, reorder = split_args(args, "/additem <name> | <quantity> | [unit] | [reorder level]", 2, 4)
    item = s.inventory.add_item(
        uid, name, parse_int(qty, "quantity"), unit or "pcs", parse_int(reorder, "reorder level") if reorder else 5
    )
    return Response(f"✅ Added {item['name']}: {item['quantity']} {item['unit']} (reorder at {item['reorder_level']}).")


def restock(s, uid: int, args: str) -> Response:
    name, qty = split_args(args, "/restock <name> | <quantity>", 2, 2)
    item = s.inventory.restock(uid, name, parse_int(qty, "quantity"))
    return Response(f"📦 {item['name']} now at {item['quantity']} {item['unit']}.")


def request(s, uid: int, args: str) -> Response:
    name, qty = split_args(args, "/request <item> | <quantity>", 2, 2)
    req = s.inventory.request(uid, name, parse_int(qty, "quantity"))
    staff = s.users.ids_with_roles("manager", "admin")
    note = (
        f"📦 Supply request #{req['id']} from {req['user_name']}: {req['quantity']} {req['unit']} {req['item_name']} "
        f"(in stock: {req['in_stock']})\n/fulfil {req['id']}  or  /rejectsupply {req['id']}"
    )
    return Response(f"📨 Request #{req['id']} sent: {req['quantity']} {req['unit']} {req['item_name']}.",
                    notify=notify_many(staff, note, exclude=uid))


def pending(s, uid: int, args: str) -> Response:
    s.users.require_role(uid, "manager", "admin")
    rows = s.inventory.pending_requests()
    if not rows:
        return Response("No pending supply requests.")
    return Response(
        "📦 Pending supply requests:\n"
        + "\n".join(f"#{r['id']} {r['user_name']}: {r['quantity']} {r['unit']} {r['item_name']} (in stock {r['in_stock']})" for r in rows)
    )


def fulfil(s, uid: int, args: str) -> Response:
    if not args.strip():
        raise BotError("Usage: /fulfil <request id>")
    r = s.inventory.fulfil(uid, parse_int(args, "request id"))
    notify = [(r["user_id"], f"✅ Your request for {r['quantity']} {r['unit']} {r['item_name']} is ready for pickup.")]
    left = s.inventory.find(r["item_name"])
    warn = f"\n⚠️ {left['name']} is low ({left['quantity']} left)." if left["quantity"] <= left["reorder_level"] else ""
    return Response(f"✅ Request #{r['id']} fulfilled.{warn}", notify=notify)


def rejectsupply(s, uid: int, args: str) -> Response:
    parts = args.strip().split(maxsplit=1)
    if not parts:
        raise BotError("Usage: /rejectsupply <request id> [reason]")
    r = s.inventory.reject(uid, parse_int(parts[0], "request id"), parts[1] if len(parts) > 1 else "")
    reason = f" Reason: {r['note']}" if r["note"] else ""
    return Response(
        f"❌ Request #{r['id']} rejected.",
        notify=[(r["user_id"], f"❌ Your request for {r['quantity']} {r['unit']} {r['item_name']} was declined.{reason}")],
    )


def lowstock(s, uid: int, args: str) -> Response:
    s.users.require(uid)
    rows = s.inventory.low_stock()
    if not rows:
        return Response("All items are above their reorder level. 👍")
    return Response("⚠️ Low stock:\n" + "\n".join(_item(i) for i in rows))


def low_stock_alert(s) -> list:
    rows = s.inventory.low_stock()
    if not rows:
        return []
    text = "⚠️ Daily low-stock alert:\n" + "\n".join(_item(i) for i in rows) + "\nRestock with /restock <name> | <qty>"
    return notify_many(s.users.ids_with_roles("admin"), text)


MODULE = BotModule(
    key="inventory",
    title="Inventory & Supplies",
    description="Office supply stock, staff requests, fulfilment and low-stock alerts",
    commands=(
        Command("stock", "/stock", "Current stock levels", stock),
        Command("request", "/request <item> | <quantity>", "Request supplies", request),
        Command("lowstock", "/lowstock", "Items at or below reorder level", lowstock),
        Command("additem", "/additem <name> | <qty> | [unit] | [reorder level]", "Add a new item (manager/admin)", additem, staff_only=True),
        Command("restock", "/restock <name> | <qty>", "Add stock (manager/admin)", restock, staff_only=True),
        Command("supplyrequests", "/supplyrequests", "Pending supply requests (manager/admin)", pending, staff_only=True),
        Command("fulfil", "/fulfil <id>", "Fulfil a request and deduct stock (manager/admin)", fulfil, staff_only=True),
        Command("rejectsupply", "/rejectsupply <id> [reason]", "Decline a request (manager/admin)", rejectsupply, staff_only=True),
    ),
    jobs=(Job("low_stock_alert", lambda st: st.daily_digest_time, low_stock_alert),),
)
