from datetime import date, datetime

import pytest

from officebots.app import build_services
from officebots.core.config import Settings
from officebots.core.db import Database
from officebots.core.errors import BotError

from .conftest import ADMIN, ALICE, BOB, MANAGER


# ---------- users ----------

def test_roles_and_permissions(s):
    assert s.users.get(ADMIN)["role"] == "admin"
    assert s.users.get(MANAGER)["role"] == "manager"
    assert s.users.get(ALICE)["role"] == "employee"
    with pytest.raises(BotError):
        s.users.set_role(ALICE, BOB, "admin")
    with pytest.raises(BotError):
        s.users.set_role(ADMIN, ADMIN, "employee")
    with pytest.raises(BotError):
        s.users.require(999)


def test_first_user_becomes_admin_without_admin_ids(clock):
    svc = build_services(Settings(db_path=":memory:"), db=Database(":memory:"), clock=clock)
    assert svc.users.register(1, "First")["role"] == "admin"
    assert svc.users.register(2, "Second")["role"] == "employee"


# ---------- attendance ----------

def test_check_in_on_time_and_late(s, clock):
    assert s.attendance.check_in(ALICE)["status"] == "on_time"  # 08:50
    clock.set(hour=9, minute=16)
    assert s.attendance.check_in(BOB)["status"] == "late"  # after 09:15 grace
    with pytest.raises(BotError):
        s.attendance.check_in(ALICE)


def test_check_out_hours(s, clock):
    with pytest.raises(BotError):
        s.attendance.check_out(ALICE)
    s.attendance.check_in(ALICE)
    clock.set(hour=17, minute=50)
    _, hours = s.attendance.check_out(ALICE)
    assert hours == 9.0
    with pytest.raises(BotError):
        s.attendance.check_out(ALICE)


def test_daily_report_statuses(s, clock):
    s.leave.request(BOB, "sick", date(2026, 12, 7), date(2026, 12, 7))
    req = s.leave.mine(BOB)[0]
    s.leave.review(MANAGER, req["id"], True)
    s.attendance.check_in(ALICE)
    report = {r["user_id"]: r["status"] for r in s.attendance.daily_report()}
    assert report[ALICE] == "on_time"
    assert report[BOB] == "on_leave"
    assert report[MANAGER] == "absent"


def test_monthly_summary(s, clock):
    s.attendance.check_in(ALICE)
    clock.set(hour=17, minute=0)
    s.attendance.check_out(ALICE)
    summary = s.attendance.monthly_summary(ALICE, 2026, 12)
    assert summary["days_present"] == 1 and summary["hours"] == 8.2


# ---------- leave ----------

def test_leave_request_and_balance(s):
    req = s.leave.request(ALICE, "annual", date(2026, 12, 14), date(2026, 12, 18), "Family trip")
    assert req["days"] == 5 and req["status"] == "pending"
    bal = s.leave.balance(ALICE, 2026)
    assert bal["pending"] == 5 and bal["available"] == 15
    s.leave.review(MANAGER, req["id"], True, "Enjoy!")
    bal = s.leave.balance(ALICE, 2026)
    assert bal["used"] == 5 and bal["pending"] == 0 and bal["available"] == 15


def test_leave_validation(s):
    with pytest.raises(BotError):  # overlap
        s.leave.request(ALICE, "annual", date(2026, 12, 14), date(2026, 12, 15))
        s.leave.request(ALICE, "casual", date(2026, 12, 15), date(2026, 12, 16))
    with pytest.raises(BotError):
        s.leave.request(ALICE, "holiday", date(2026, 12, 21), date(2026, 12, 21))
    with pytest.raises(BotError):  # past non-sick
        s.leave.request(ALICE, "annual", date(2026, 12, 1), date(2026, 12, 1))
    with pytest.raises(BotError):  # weekend only
        s.leave.request(ALICE, "annual", date(2026, 12, 19), date(2026, 12, 20))
    with pytest.raises(BotError):  # exceeds allowance
        s.leave.request(BOB, "annual", date(2027, 1, 4), date(2027, 2, 5))


def test_leave_review_rules(s):
    req = s.leave.request(MANAGER, "casual", date(2026, 12, 9), date(2026, 12, 9))
    with pytest.raises(BotError):
        s.leave.review(ALICE, req["id"], True)  # employees can't approve
    with pytest.raises(BotError):
        s.leave.review(MANAGER, req["id"], True)  # no self-approval
    s.leave.review(ADMIN, req["id"], False, "Release week")
    with pytest.raises(BotError):
        s.leave.review(ADMIN, req["id"], True)  # already reviewed


def test_leave_cancel(s):
    req = s.leave.request(ALICE, "casual", date(2026, 12, 10), date(2026, 12, 10))
    assert s.leave.cancel(ALICE, req["id"])["status"] == "cancelled"
    with pytest.raises(BotError):
        s.leave.cancel(BOB, req["id"])


# ---------- rooms ----------

def test_room_booking_conflicts(s):
    s.rooms.add_room(ADMIN, "Board Room", 10)
    with pytest.raises(BotError):
        s.rooms.add_room(ALICE, "Focus", 2)
    start = datetime(2026, 12, 7, 10, 0)
    s.rooms.book(ALICE, "board room", start, 60, "Standup")
    with pytest.raises(BotError):
        s.rooms.book(BOB, "Board Room", datetime(2026, 12, 7, 10, 30), 30)
    # Back-to-back is fine
    s.rooms.book(BOB, "Board Room", datetime(2026, 12, 7, 11, 0), 30)
    with pytest.raises(BotError):
        s.rooms.book(BOB, "Board Room", datetime(2026, 12, 7, 8, 0), 30)  # past
    assert len(s.rooms.schedule(date(2026, 12, 7))) == 2
    assert s.rooms.available(start, 60) == []


def test_room_cancel_permissions(s):
    s.rooms.add_room(ADMIN, "Huddle", 4)
    b = s.rooms.book(ALICE, "Huddle", datetime(2026, 12, 7, 14, 0), 30)
    with pytest.raises(BotError):
        s.rooms.cancel(BOB, b["id"])
    assert s.rooms.cancel(ADMIN, b["id"])["status"] == "cancelled"
    assert s.rooms.available(datetime(2026, 12, 7, 14, 0), 30)[0]["name"] == "Huddle"


# ---------- tasks ----------

def test_task_assignment_rules(s):
    own = s.tasks.create(ALICE, "Update docs")
    assert own["assignee_id"] == ALICE
    with pytest.raises(BotError):
        s.tasks.create(ALICE, "Do my work", assignee_id=BOB)
    t = s.tasks.create(MANAGER, "Prepare Q4 report", assignee_id=BOB, priority="high")
    assert t["assignee_id"] == BOB and t["priority"] == "high"
    with pytest.raises(BotError):
        s.tasks.complete(ALICE, t["id"])
    assert s.tasks.complete(BOB, t["id"])["status"] == "done"


def test_task_reminders_sent_once(s, clock):
    t = s.tasks.create(MANAGER, "Submit invoice", assignee_id=BOB, due_at=datetime(2026, 12, 7, 12, 0))
    assert s.tasks.due_reminders(60) == []
    clock.set(hour=11, minute=15)
    rows = s.tasks.due_reminders(60)
    assert [r["id"] for r in rows] == [t["id"]]
    assert s.tasks.due_reminders(60) == []
    clock.set(hour=13)
    assert [r["id"] for r in s.tasks.overdue()] == [t["id"]]


# ---------- visitors ----------

def test_visitor_flow(s):
    v = s.visitors.register(ALICE, "Mr. Khan", datetime(2026, 12, 7, 11, 0), "Acme", "Interview")
    assert [x["id"] for x in s.visitors.expected(date(2026, 12, 7))] == [v["id"]]
    v = s.visitors.check_in(BOB, v["id"])
    assert v["badge"].startswith("V-1207-")
    assert len(s.visitors.on_site()) == 1
    with pytest.raises(BotError):
        s.visitors.check_in(BOB, v["id"])
    s.visitors.check_out(BOB, v["id"])
    assert s.visitors.on_site() == []


def test_walk_in(s):
    v = s.visitors.walk_in(BOB, "Courier", ALICE, "TCS", "Delivery")
    assert v["checked_in_at"] and v["host_id"] == ALICE
    with pytest.raises(BotError):
        s.visitors.walk_in(BOB, "Ghost", 999)


# ---------- inventory ----------

def test_inventory_request_and_fulfil(s):
    s.inventory.add_item(ADMIN, "A4 Paper", 10, "reams", 3)
    with pytest.raises(BotError):
        s.inventory.add_item(ALICE, "Pens", 50)
    req = s.inventory.request(ALICE, "a4 paper", 8)
    s.inventory.fulfil(MANAGER, req["id"])
    assert s.inventory.find("A4 Paper")["quantity"] == 2
    assert [i["name"] for i in s.inventory.low_stock()] == ["A4 Paper"]
    big = s.inventory.request(BOB, "A4 Paper", 5)
    with pytest.raises(BotError):
        s.inventory.fulfil(MANAGER, big["id"])
    assert s.inventory.find("A4 Paper")["quantity"] == 2  # rolled back
    s.inventory.restock(ADMIN, "A4 Paper", 20)
    s.inventory.fulfil(MANAGER, big["id"])
    assert s.inventory.find("A4 Paper")["quantity"] == 17
    with pytest.raises(BotError):
        s.inventory.reject(MANAGER, big["id"])  # already fulfilled


def test_six_day_work_week(clock):
    settings = Settings(db_path=":memory:", work_days=frozenset(range(6)))  # Mon–Sat
    svc = build_services(settings, db=Database(":memory:"), clock=clock)
    svc.users.register(1, "Owner")
    req = svc.leave.request(1, "casual", date(2026, 12, 12), date(2026, 12, 13))  # Sat–Sun
    assert req["days"] == 1
