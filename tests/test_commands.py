"""End-to-end tests through the platform-neutral command layer."""
import re

import pytest

from officebots.adapters import dispatch
from officebots.bots import OPTIONAL, command_map, select_modules
from officebots.core.errors import BotError

from .conftest import ADMIN, ALICE, BOB, MANAGER


def run(s, user, line):
    name, _, args = line.lstrip("/").partition(" ")
    return dispatch(s, command_map(s.modules)[name], user, args)


def test_command_names_are_unique_and_valid():
    commands = [c for m in select_modules() for c in m.commands]
    names = [c.name for c in commands]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[a-z0-9_]{1,32}", n) for n in names)
    assert len(names) <= 100  # Telegram's command menu limit


def test_select_modules():
    keys = [m.key for m in select_modules(["leave", "rooms"])]
    assert keys == ["core", "leave", "rooms"]
    assert len(select_modules()) == len(OPTIONAL) + 1
    with pytest.raises(BotError):
        select_modules(["payroll"])


def test_help_hides_staff_commands_from_employees(s):
    assert "/approve" not in run(s, ALICE, "/help").text
    assert "/approve" in run(s, MANAGER, "/help").text


def test_unregistered_user_gets_friendly_error(s):
    assert "register" in run(s, 12345, "/checkin").text.lower()


def test_leave_flow_notifies_managers_and_requester(s):
    r = run(s, ALICE, "/leave annual | 2026-12-14 | 2026-12-15 | Wedding")
    assert "submitted" in r.text
    assert {uid for uid, _ in r.notify} == {ADMIN, MANAGER}
    req_id = re.search(r"#(\d+)", r.text).group(1)
    r = run(s, MANAGER, f"/approve {req_id} Congrats!")
    assert r.notify == [(ALICE, r.notify[0][1])] and "approved" in r.notify[0][1]
    assert "Available to request: 18" in run(s, ALICE, "/balance").text


def test_room_commands(s):
    assert "Added room" in run(s, ADMIN, "/addroom Board Room | 8").text
    assert "Booked Board Room" in run(s, ALICE, "/book Board Room | 2026-12-07 15:00 | 1h | Sprint review").text
    assert "taken" in run(s, BOB, "/book board room | 2026-12-07 15:30 | 30m").text
    assert "No rooms free" in run(s, BOB, "/free 2026-12-07 15:30 | 30m").text.replace("😕 ", "")
    assert "Sprint review" in run(s, BOB, "/schedule 2026-12-07").text


def test_task_commands_and_reminder_job(s, clock):
    r = run(s, MANAGER, f"/task Send payroll file | 2026-12-07 09:30 | {BOB} | high")
    assert r.notify and r.notify[0][0] == BOB
    job = next(j for m in s.modules for j in m.jobs if j.name == "task_reminders")
    notes = job.run(s)
    assert notes and notes[0][0] == BOB and "due soon" in notes[0][1]
    r = run(s, BOB, "/done 1")
    assert r.notify[0][0] == MANAGER


def test_visitor_and_inventory_commands(s):
    r = run(s, BOB, f"/walkin Mr. Raza | {ALICE} | Contoso | Demo")
    assert "Badge" in r.text and r.notify[0][0] == ALICE
    run(s, ADMIN, "/additem Toner | 2 | cartridges | 2")
    r = run(s, ALICE, "/request Toner | 1")
    assert {uid for uid, _ in r.notify} == {ADMIN, MANAGER}
    r = run(s, MANAGER, "/fulfil 1")
    assert "low" in r.text and r.notify[0][0] == ALICE
    alert = next(j for m in s.modules for j in m.jobs if j.name == "low_stock_alert").run(s)
    assert alert and alert[0][0] == ADMIN


def test_announce(s):
    r = run(s, ADMIN, "/announce Office closed Friday")
    assert {uid for uid, _ in r.notify} == {MANAGER, ALICE, BOB}
    assert "Only" in run(s, ALICE, "/announce hi").text


def test_attendance_commands(s, clock):
    assert "Checked in" in run(s, ALICE, "/checkin").text
    report = run(s, MANAGER, "/today").text
    assert "Alice" in report and "1 on time" in report
    assert "Only" in run(s, ALICE, "/today").text
