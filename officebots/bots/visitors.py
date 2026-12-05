"""Visitor bot: pre-registration, front-desk check-in/out, host alerts."""
from __future__ import annotations

from ..core.errors import BotError
from ..core.parsing import hhmm, human, parse_datetime, parse_int, split_args
from .base import BotModule, Command, Response


def _who(v) -> str:
    company = f" ({v['company']})" if v["company"] else ""
    purpose = f" — {v['purpose']}" if v["purpose"] else ""
    return f"{v['name']}{company}{purpose}"


def register(s, uid: int, args: str) -> Response:
    name, when, company, purpose = split_args(
        args, "/visitor <name> | [expected YYYY-MM-DD HH:MM or -] | [company] | [purpose]", 1, 4
    )
    expected = parse_datetime(when, s.clock()) if when and when != "-" else None
    v = s.visitors.register(uid, name, expected, company, purpose)
    when_txt = f" expected {human(v['expected_at'])}" if v["expected_at"] else ""
    return Response(f"🪪 Visitor #{v['id']} registered: {_who(v)}{when_txt}.\nReception checks them in with /vcheckin {v['id']}.")


def walkin(s, uid: int, args: str) -> Response:
    name, host, company, purpose = split_args(args, "/walkin <name> | <host user id> | [company] | [purpose]", 2, 4)
    v = s.visitors.walk_in(uid, name, parse_int(host, "host id"), company, purpose)
    notify = [] if v["host_id"] == uid else [(v["host_id"], f"🔔 Your visitor {_who(v)} has arrived at reception (badge {v['badge']}).")]
    return Response(f"✅ {v['name']} checked in for {v['host_name']}. Badge: {v['badge']}", notify=notify)


def vcheckin(s, uid: int, args: str) -> Response:
    if not args.strip():
        raise BotError("Usage: /vcheckin <visitor id>")
    v = s.visitors.check_in(uid, parse_int(args, "visitor id"))
    notify = [] if v["host_id"] == uid else [(v["host_id"], f"🔔 Your visitor {_who(v)} has arrived (badge {v['badge']}).")]
    return Response(f"✅ {v['name']} checked in at {hhmm(v['checked_in_at'])}. Badge: {v['badge']}", notify=notify)


def vcheckout(s, uid: int, args: str) -> Response:
    if not args.strip():
        raise BotError("Usage: /vcheckout <visitor id>")
    v = s.visitors.check_out(uid, parse_int(args, "visitor id"))
    return Response(f"👋 {v['name']} checked out at {hhmm(v['checked_out_at'])}. Please collect badge {v['badge']}.")


def visitors(s, uid: int, args: str) -> Response:
    s.users.require(uid)
    on_site = s.visitors.on_site()
    expected = s.visitors.expected(s.clock().date())
    lines = [f"🏢 On site now ({len(on_site)}):"]
    lines += [f"#{v['id']} {_who(v)} · host {v['host_name']} · in {hhmm(v['checked_in_at'])} · {v['badge']}" for v in on_site] or ["—"]
    lines += ["", f"🕒 Expected today ({len(expected)}):"]
    lines += [
        f"#{v['id']} {_who(v)} · host {v['host_name']}" + (f" · {hhmm(v['expected_at'])}" if v["expected_at"] else "")
        for v in expected
    ] or ["—"]
    return Response("\n".join(lines))


MODULE = BotModule(
    key="visitors",
    title="Visitors",
    description="Visitor pre-registration, reception check-in/out, badges and host alerts",
    commands=(
        Command("visitor", "/visitor <name> | [expected time] | [company] | [purpose]", "Pre-register your visitor", register),
        Command("walkin", "/walkin <name> | <host id> | [company] | [purpose]", "Register and check in a walk-in visitor", walkin),
        Command("vcheckin", "/vcheckin <id>", "Check a visitor in (notifies the host)", vcheckin),
        Command("vcheckout", "/vcheckout <id>", "Check a visitor out", vcheckout),
        Command("visitors", "/visitors", "Who's on site and who's expected today", visitors),
    ),
)
