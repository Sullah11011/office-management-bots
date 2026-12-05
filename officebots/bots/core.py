"""Core bot: registration, help, roles and announcements. Always enabled."""
from __future__ import annotations

from ..core.errors import BotError
from ..core.parsing import parse_int, split_args
from ..services.users import ROLES
from .base import BotModule, Command, Response, notify_many


def start(s, uid: int, args: str) -> Response:
    user = s.users.get(uid)
    if user:
        return Response(f"Welcome back, {user['name']}! Send /help to see what I can do.")
    return Response(
        "👋 Hi! I'm your office assistant.\n\n"
        "First, register: /register <your name> | <department>\n"
        f"Example: /register Ayesha Khan | Finance\n\nYour user id is {uid}."
    )


def help_cmd(s, uid: int, args: str) -> Response:
    is_staff = s.users.is_staff(uid)
    lines = ["🤖 Office Management Bots\n"]
    for module in s.modules:
        cmds = [c for c in module.commands if is_staff or not c.staff_only]
        if not cmds:
            continue
        lines.append(f"— {module.title} —")
        lines += [f"{c.usage}\n   {c.help}" for c in cmds]
        lines.append("")
    lines.append("Fields in [brackets] are optional; separate fields with |")
    return Response("\n".join(lines))


def register(s, uid: int, args: str) -> Response:
    name, dept = split_args(args, "/register <name> | [department]", 1, 2)
    existed = s.users.get(uid) is not None
    user = s.users.register(uid, name, dept)
    if existed:
        return Response(f"✏️ Profile updated: {user['name']} ({user['department'] or 'no department'}).")
    return Response(
        f"✅ Registered {user['name']} as {user['role']}.\nYour id: {uid}. Send /help to get started."
    )


def whoami(s, uid: int, args: str) -> Response:
    u = s.users.require(uid)
    return Response(f"👤 {u['name']}\nId: {u['id']}\nRole: {u['role']}\nDepartment: {u['department'] or '—'}")


def users_cmd(s, uid: int, args: str) -> Response:
    s.users.require_role(uid, "manager", "admin")
    rows = s.users.all()
    if not rows:
        return Response("No users yet.")
    lines = [f"👥 {len(rows)} user(s):"]
    lines += [f"{u['id']} · {u['name']} · {u['role']} · {u['department'] or '—'}" for u in rows]
    return Response("\n".join(lines))


def setrole(s, uid: int, args: str) -> Response:
    parts = args.split()
    if len(parts) != 2:
        raise BotError(f"Usage: /setrole <user id> <{'|'.join(ROLES)}>")
    target = s.users.set_role(uid, parse_int(parts[0], "user id"), parts[1])
    return Response(
        f"✅ {target['name']} is now {target['role']}.",
        notify=[(target["id"], f"Your role was changed to {target['role']}.")] if target["id"] != uid else [],
    )


def announce(s, uid: int, args: str) -> Response:
    sender = s.users.require_role(uid, "manager", "admin")
    if not args.strip():
        raise BotError("Usage: /announce <message>")
    recipients = [u["id"] for u in s.users.all()]
    text = f"📢 Announcement from {sender['name']}:\n\n{args.strip()}"
    notes = notify_many(recipients, text, exclude=uid)
    return Response(f"Sent to {len(notes)} people.", notify=notes)


MODULE = BotModule(
    key="core",
    title="General",
    description="Registration, help, roles and announcements",
    commands=(
        Command("start", "/start", "Introduction", start),
        Command("help", "/help", "Show all commands", help_cmd),
        Command("register", "/register <name> | [department]", "Register or update your profile", register),
        Command("whoami", "/whoami", "Show your profile and role", whoami),
        Command("users", "/users", "List everyone (manager/admin)", users_cmd, staff_only=True),
        Command("setrole", "/setrole <user id> <employee|manager|admin>", "Change a role (admin)", setrole, staff_only=True),
        Command("announce", "/announce <message>", "Message everyone (manager/admin)", announce, staff_only=True),
    ),
)
