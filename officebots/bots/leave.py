"""Leave bot: requests, approvals, balances."""
from __future__ import annotations

from ..core.errors import BotError
from ..core.parsing import parse_date, parse_int, split_args
from ..services.leave import LEAVE_TYPES
from .base import BotModule, Command, Response, notify_many

STATUS_ICON = {"pending": "⏳", "approved": "✅", "rejected": "❌", "cancelled": "🚫"}


def fmt(r) -> str:
    span = r["start_date"] if r["start_date"] == r["end_date"] else f"{r['start_date']} → {r['end_date']}"
    who = f"{r['user_name']}: " if "user_name" in r.keys() else ""
    reason = f" — {r['reason']}" if r["reason"] else ""
    return f"#{r['id']} {STATUS_ICON[r['status']]} {who}{r['leave_type']} {span} ({r['days']}d){reason}"


def request(s, uid: int, args: str) -> Response:
    usage = f"/leave <{'|'.join(LEAVE_TYPES)}> | <start date> | [end date] | [reason]"
    kind, start, end, reason = split_args(args, usage, 2, 4)
    today = s.clock().date()
    start_d = parse_date(start, today)
    end_d = parse_date(end, today) if end else start_d
    req = s.leave.request(uid, kind, start_d, end_d, reason)
    managers = s.users.ids_with_roles("manager", "admin")
    note = f"📝 New leave request\n{fmt(req)}\nApprove: /approve {req['id']}   Reject: /reject {req['id']}"
    return Response(
        f"📨 Leave request #{req['id']} submitted ({req['days']} working day(s)). You'll be notified when it's reviewed.",
        notify=notify_many(managers, note, exclude=uid),
    )


def mine(s, uid: int, args: str) -> Response:
    s.users.require(uid)
    rows = s.leave.mine(uid)
    if not rows:
        return Response("You have no leave requests yet.")
    return Response("🌴 Your leave requests:\n" + "\n".join(fmt(r) for r in rows))


def balance(s, uid: int, args: str) -> Response:
    s.users.require(uid)
    b = s.leave.balance(uid)
    return Response(
        f"🌴 Annual leave {b['year']}\n"
        f"Allowance: {b['allowance']} · Used: {b['used']} · Pending: {b['pending']}\n"
        f"Available to request: {b['available']}"
    )


def pending(s, uid: int, args: str) -> Response:
    s.users.require_role(uid, "manager", "admin")
    rows = s.leave.pending()
    if not rows:
        return Response("No pending leave requests. 🎉")
    return Response("⏳ Pending leave requests:\n" + "\n".join(fmt(r) for r in rows))


def _review(s, uid: int, args: str, approve: bool) -> Response:
    parts = args.strip().split(maxsplit=1)
    if not parts:
        raise BotError(f"Usage: /{'approve' if approve else 'reject'} <request id> [note]")
    req = s.leave.review(uid, parse_int(parts[0], "request id"), approve, parts[1] if len(parts) > 1 else "")
    word = "approved ✅" if approve else "rejected ❌"
    note = f"\nNote: {req['review_note']}" if req["review_note"] else ""
    reviewer = s.users.name(uid)
    return Response(
        f"Request #{req['id']} {word}.",
        notify=[(req["user_id"], f"Your leave request was {word} by {reviewer}.\n{fmt(req)}{note}")],
    )


def approve(s, uid: int, args: str) -> Response:
    return _review(s, uid, args, True)


def reject(s, uid: int, args: str) -> Response:
    return _review(s, uid, args, False)


def cancel(s, uid: int, args: str) -> Response:
    if not args.strip():
        raise BotError("Usage: /cancelleave <request id>")
    req = s.leave.cancel(uid, parse_int(args, "request id"))
    return Response(f"🚫 Leave request #{req['id']} cancelled.")


MODULE = BotModule(
    key="leave",
    title="Leave",
    description="Leave requests, manager approvals and annual balances",
    commands=(
        Command("leave", "/leave <annual|sick|casual|unpaid> | <start> | [end] | [reason]", "Request leave (dates: YYYY-MM-DD, today, tomorrow)", request),
        Command("leaves", "/leaves", "Your leave requests", mine),
        Command("balance", "/balance", "Your annual leave balance", balance),
        Command("cancelleave", "/cancelleave <id>", "Cancel a pending or upcoming leave", cancel),
        Command("pendingleaves", "/pendingleaves", "Requests waiting for review (manager/admin)", pending, staff_only=True),
        Command("approve", "/approve <id> [note]", "Approve a leave request (manager/admin)", approve, staff_only=True),
        Command("reject", "/reject <id> [note]", "Reject a leave request (manager/admin)", reject, staff_only=True),
    ),
)
