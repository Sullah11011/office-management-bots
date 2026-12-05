"""Attendance bot: check-in/out, history, daily team report, monthly summary."""
from __future__ import annotations

import re

from ..core.errors import BotError
from ..core.parsing import hhmm, parse_date, parse_int
from .base import BotModule, Command, Job, Response, notify_many

ICONS = {"on_time": "✅", "late": "⏰", "on_leave": "🌴", "absent": "❌"}
LABELS = {"on_time": "on time", "late": "late", "on_leave": "on leave", "absent": "absent"}


def checkin(s, uid: int, args: str) -> Response:
    row = s.attendance.check_in(uid)
    if row["status"] == "late":
        return Response(f"⏰ Checked in at {hhmm(row['check_in'])} — marked late (start is {s.settings.work_start:%H:%M}).")
    return Response(f"✅ Checked in at {hhmm(row['check_in'])}. Have a great day!")


def checkout(s, uid: int, args: str) -> Response:
    row, hours = s.attendance.check_out(uid)
    return Response(f"👋 Checked out at {hhmm(row['check_out'])}. You worked {hours:.1f} h today.")


def history(s, uid: int, args: str) -> Response:
    days = parse_int(args, "number of days") if args.strip() else 7
    if not 1 <= days <= 90:
        raise BotError("Choose between 1 and 90 days.")
    rows = s.attendance.history(uid, days)
    if not rows:
        return Response(f"No attendance in the last {days} day(s).")
    lines = [f"🗓 Your last {days} day(s):"]
    lines += [
        f"{r['day']}  in {hhmm(r['check_in'])}  out {hhmm(r['check_out'])}  {ICONS[r['status']]} {LABELS[r['status']]}"
        for r in rows
    ]
    return Response("\n".join(lines))


def format_report(report: list[dict], day) -> str:
    if not report:
        return "No registered users yet."
    counts = {k: sum(1 for r in report if r["status"] == k) for k in ICONS}
    lines = [
        f"📋 Attendance for {day}",
        f"✅ {counts['on_time']} on time · ⏰ {counts['late']} late · 🌴 {counts['on_leave']} on leave · ❌ {counts['absent']} absent",
        "",
    ]
    for r in sorted(report, key=lambda r: (list(ICONS).index(r["status"]), r["name"])):
        times = f" ({hhmm(r['check_in'])}–{hhmm(r['check_out'])})" if r["check_in"] else ""
        lines.append(f"{ICONS[r['status']]} {r['name']}{times}")
    return "\n".join(lines)


def today(s, uid: int, args: str) -> Response:
    s.users.require_role(uid, "manager", "admin")
    day = parse_date(args, s.clock().date()) if args.strip() else s.clock().date()
    return Response(format_report(s.attendance.daily_report(day), day))


def summary(s, uid: int, args: str) -> Response:
    now = s.clock()
    year, month = now.year, now.month
    if args.strip():
        m = re.fullmatch(r"(\d{4})-(\d{1,2})", args.strip())
        if not m:
            raise BotError("Usage: /summary [YYYY-MM]")
        year, month = int(m.group(1)), int(m.group(2))
    sm = s.attendance.monthly_summary(uid, year, month)
    return Response(
        f"📊 Summary for {sm['month']}\n"
        f"Days present: {sm['days_present']} (✅ {sm['on_time']} on time, ⏰ {sm['late']} late)\n"
        f"Hours logged: {sm['hours']}\n"
        f"Approved leave days: {sm['leave_days']}"
    )


def daily_digest(s) -> list:
    """Each morning, send managers and admins the attendance report (working days only)."""
    day = s.clock().date()
    if day.weekday() not in s.settings.work_days:
        return []
    text = format_report(s.attendance.daily_report(day), day)
    return notify_many(s.users.ids_with_roles("manager", "admin"), text)


MODULE = BotModule(
    key="attendance",
    title="Attendance",
    description="Check-in/out, late tracking, daily team report and monthly summaries",
    commands=(
        Command("checkin", "/checkin", "Mark your arrival", checkin),
        Command("checkout", "/checkout", "Mark your departure and see hours worked", checkout),
        Command("attendance", "/attendance [days]", "Your recent attendance (default 7 days)", history),
        Command("summary", "/summary [YYYY-MM]", "Your monthly attendance summary", summary),
        Command("today", "/today [date]", "Team attendance report (manager/admin)", today, staff_only=True),
    ),
    jobs=(Job("attendance_digest", lambda st: st.daily_digest_time, daily_digest),),
)
