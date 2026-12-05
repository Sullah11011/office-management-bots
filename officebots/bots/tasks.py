"""Task bot: assign tasks, track completion, deadline reminders."""
from __future__ import annotations

from ..core.errors import BotError
from ..core.parsing import human, parse_datetime, parse_int, split_args
from .base import BotModule, Command, Job, Response

PRIORITY_ICON = {"high": "🔴", "medium": "🟡", "low": "🟢"}


def fmt(t, show_assignee: bool = False) -> str:
    due = f" · due {human(t['due_at'])}" if t["due_at"] else ""
    who = f" · {t['assignee_name']}" if show_assignee else ""
    done = "✔️ " if t["status"] == "done" else ""
    return f"#{t['id']} {done}{PRIORITY_ICON[t['priority']]} {t['title']}{due}{who}"


def create(s, uid: int, args: str) -> Response:
    title, due, assignee, priority = split_args(
        args, "/task <title> | [due YYYY-MM-DD HH:MM or -] | [assignee id or me] | [low|medium|high]", 1, 4
    )
    due_at = parse_datetime(due, s.clock()) if due and due != "-" else None
    assignee_id = None if assignee.lower() in ("", "me", "-") else parse_int(assignee, "user id")
    t = s.tasks.create(uid, title, assignee_id, due_at, priority or "medium")
    notify = []
    if t["assignee_id"] != uid:
        notify.append((t["assignee_id"], f"🆕 New task from {t['creator_name']}:\n{fmt(t)}\nMark done with /done {t['id']}"))
    return Response(f"✅ Task created for {t['assignee_name']}:\n{fmt(t)}", notify=notify)


def mine(s, uid: int, args: str) -> Response:
    include_done = args.strip().lower() == "all"
    rows = s.tasks.for_user(uid, include_done)
    if not rows:
        return Response("🎉 No open tasks.")
    return Response("📝 Your tasks:\n" + "\n".join(fmt(t) for t in rows))


def done(s, uid: int, args: str) -> Response:
    if not args.strip():
        raise BotError("Usage: /done <task id>")
    t = s.tasks.complete(uid, parse_int(args, "task id"))
    notify = []
    if t["creator_id"] != uid:
        notify.append((t["creator_id"], f"✔️ {t['assignee_name']} completed: {t['title']} (#{t['id']})"))
    return Response(f"✔️ Task #{t['id']} marked done. Nice work!", notify=notify)


def overdue(s, uid: int, args: str) -> Response:
    s.users.require_role(uid, "manager", "admin")
    rows = s.tasks.overdue()
    if not rows:
        return Response("No overdue tasks. 🎉")
    return Response("⚠️ Overdue tasks:\n" + "\n".join(fmt(t, show_assignee=True) for t in rows))


def reminders(s) -> list:
    out = []
    now = s.clock()
    for t in s.tasks.due_reminders(s.settings.reminder_window_minutes):
        word = "is overdue" if t["due_at"] < now.strftime("%Y-%m-%dT%H:%M") else "is due soon"
        out.append((t["assignee_id"], f"⏰ Reminder: task #{t['id']} \"{t['title']}\" {word} ({human(t['due_at'])}). /done {t['id']}"))
    return out


MODULE = BotModule(
    key="tasks",
    title="Tasks",
    description="Task assignment, completion tracking and automatic deadline reminders",
    commands=(
        Command("task", "/task <title> | [due] | [assignee id] | [priority]", "Create a task (for yourself or, as manager, for others)", create),
        Command("tasks", "/tasks [all]", "Your open tasks (add 'all' to include done)", mine),
        Command("done", "/done <id>", "Mark a task as done", done),
        Command("overdue", "/overdue", "All overdue tasks (manager/admin)", overdue, staff_only=True),
    ),
    jobs=(Job("task_reminders", lambda st: st.reminder_interval_minutes, reminders),),
)
