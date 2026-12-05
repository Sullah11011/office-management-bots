"""Meeting room bot: rooms, bookings, schedules, availability."""
from __future__ import annotations

from ..core.errors import BotError
from ..core.parsing import hhmm, human, parse_date, parse_datetime, parse_duration, parse_int, split_args
from .base import BotModule, Command, Response


def rooms(s, uid: int, args: str) -> Response:
    rows = s.rooms.list_rooms()
    if not rows:
        return Response("No rooms yet. An admin can add one with /addroom <name> | <capacity>.")
    return Response("🏢 Rooms:\n" + "\n".join(f"• {r['name']} (seats {r['capacity']})" for r in rows))


def addroom(s, uid: int, args: str) -> Response:
    name, cap = split_args(args, "/addroom <name> | <capacity>", 2, 2)
    room = s.rooms.add_room(uid, name, parse_int(cap, "capacity"))
    return Response(f"✅ Added room {room['name']} (seats {room['capacity']}).")


def book(s, uid: int, args: str) -> Response:
    room, when, duration, title = split_args(
        args, "/book <room> | <YYYY-MM-DD HH:MM> | <duration e.g. 1h> | [title]", 3, 4
    )
    start = parse_datetime(when, s.clock())
    b = s.rooms.book(uid, room, start, parse_duration(duration), title)
    return Response(
        f"📅 Booked {b['room_name']} — {human(b['start_at'])}–{hhmm(b['end_at'])}"
        f"{' · ' + b['title'] if b['title'] else ''} (booking #{b['id']})"
    )


def schedule(s, uid: int, args: str) -> Response:
    day_text, room = split_args(args, "/schedule [date] | [room]", 0, 2) if args.strip() else ("", "")
    day = parse_date(day_text, s.clock().date()) if day_text else s.clock().date()
    rows = s.rooms.schedule(day, room or None)
    if not rows:
        return Response(f"No bookings on {day}{' in ' + room if room else ''}.")
    lines = [f"📅 Bookings on {day}:"]
    lines += [
        f"#{b['id']} {hhmm(b['start_at'])}–{hhmm(b['end_at'])} {b['room_name']} · {b['title'] or 'meeting'} ({b['user_name']})"
        for b in rows
    ]
    return Response("\n".join(lines))


def free(s, uid: int, args: str) -> Response:
    when, duration = split_args(args, "/free <YYYY-MM-DD HH:MM> | [duration, default 1h]", 1, 2)
    start = parse_datetime(when, s.clock())
    minutes = parse_duration(duration) if duration else 60
    rows = s.rooms.available(start, minutes)
    if not rows:
        return Response(f"😕 No rooms free at {human(start)} for {minutes} min.")
    return Response(
        f"🟢 Free at {human(start)} for {minutes} min:\n" + "\n".join(f"• {r['name']} (seats {r['capacity']})" for r in rows)
    )


def mybookings(s, uid: int, args: str) -> Response:
    s.users.require(uid)
    rows = s.rooms.mine(uid)
    if not rows:
        return Response("You have no upcoming bookings.")
    return Response(
        "📅 Your upcoming bookings:\n"
        + "\n".join(f"#{b['id']} {human(b['start_at'])}–{hhmm(b['end_at'])} {b['room_name']} · {b['title'] or 'meeting'}" for b in rows)
    )


def cancelbooking(s, uid: int, args: str) -> Response:
    if not args.strip():
        raise BotError("Usage: /cancelbooking <booking id>")
    b = s.rooms.cancel(uid, parse_int(args, "booking id"))
    notify = []
    if b["user_id"] != uid:
        notify.append((b["user_id"], f"Your booking #{b['id']} ({b['room_name']}, {human(b['start_at'])}) was cancelled by an admin."))
    return Response(f"🗑 Booking #{b['id']} cancelled.", notify=notify)


MODULE = BotModule(
    key="rooms",
    title="Meeting Rooms",
    description="Room booking with clash detection, schedules and availability search",
    commands=(
        Command("rooms", "/rooms", "List meeting rooms", rooms),
        Command("book", "/book <room> | <YYYY-MM-DD HH:MM> | <duration> | [title]", "Book a room (e.g. tomorrow 10:00 | 1h)", book),
        Command("free", "/free <YYYY-MM-DD HH:MM> | [duration]", "Find rooms free at a time", free),
        Command("schedule", "/schedule [date] | [room]", "See bookings for a day", schedule),
        Command("mybookings", "/mybookings", "Your upcoming bookings", mybookings),
        Command("cancelbooking", "/cancelbooking <id>", "Cancel a booking", cancelbooking),
        Command("addroom", "/addroom <name> | <capacity>", "Add a meeting room (admin)", addroom, staff_only=True),
    ),
)
