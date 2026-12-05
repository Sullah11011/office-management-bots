# 🏢 Office Management Bots

A set of **Telegram bots for day-to-day office administration**, written in Python. Run all of them as one assistant, or run each one as its own bot with its own token.

| Bot | What it does |
|---|---|
| 🕘 **Attendance** | Check-in and check-out, late marking with a grace period, history, monthly summaries, and a daily team report sent to managers |
| 🌴 **Leave** | Leave requests (annual, sick, casual, unpaid), manager approval or rejection with notifications, annual-leave balances, overlap checks |
| 📅 **Meeting Rooms** | Room booking with clash detection, day schedules, a "which rooms are free?" search, cancellations |
| ✅ **Tasks** | Assign tasks with due dates and priorities, mark them done, automatic deadline reminders, overdue list for managers |
| 🪪 **Visitors** | Pre-register visitors, reception check-in and check-out, badge numbers, instant alert to the host |
| 📦 **Inventory** | Supply stock levels, staff requests, fulfilment that deducts stock, daily low-stock alerts |
| ⚙️ **Core** | Registration, role-based access (employee, manager, admin), `/help`, company-wide announcements |

Built-in safeguards:
- No double-booked rooms, overlapping leave, or leave beyond the employee's balance.
- Employees can't approve their own requests.
- Stock can't go negative.

## Quick start

```bash
git clone https://github.com/Sullah11011/office-management-bots.git
cd office-management-bots
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Try every bot in your terminal first (no Telegram needed, throwaway database):
python -m officebots cli --db :memory:
```

In the CLI, type the same commands you would send on Telegram. A few extra commands work only there:
- `as 200` switches to another user.
- `tick` runs the scheduled jobs (reminders and digests) immediately.
- `quit` exits.

### Run on Telegram

1. Open [@BotFather](https://t.me/BotFather), send `/newbot`, and copy the token.
2. Find your numeric Telegram id, for example via [@userinfobot](https://t.me/userinfobot).
3. Configure:
   ```bash
   cp .env.example .env
   # set TELEGRAM_BOT_TOKEN and ADMIN_IDS=<your id>
   ```
4. Start:
   ```bash
   python -m officebots telegram                      # all bots in one
   python -m officebots telegram --bots leave,rooms   # only some
   ```
5. In Telegram, send `/start` to the bot, then `/register Your Name | Department`.

> Each person must open a private chat with the bot once. Otherwise it can't send them notifications.

### Run each bot separately

To have a dedicated **@AcmeLeaveBot**, **@AcmeRoomsBot** and so on, create one token per bot in BotFather. Then run one process per bot, all sharing the same database:

```bash
TELEGRAM_BOT_TOKEN=<leave token> python -m officebots telegram --bots leave
TELEGRAM_BOT_TOKEN=<rooms token> python -m officebots telegram --bots rooms
```

### Docker

```bash
cp .env.example .env   # fill it in
docker compose up -d --build
```

Data is stored in `./data/office.db`.

## Commands

Fields in `[brackets]` are optional. Separate fields with `|`. Dates can be `YYYY-MM-DD`, `today` or `tomorrow`. Times use 24-hour `HH:MM`. Durations look like `30m`, `1h` or `1h30m`.

<details open><summary><b>General</b></summary>

| Command | Who | Description |
|---|---|---|
| `/start`, `/help` | all | Welcome message and list of commands (staff commands are hidden from employees) |
| `/register <name> \| [department]` | all | Register or update your profile |
| `/whoami` | all | Your profile and role |
| `/users` | manager+ | List everyone with their ids |
| `/setrole <id> <employee\|manager\|admin>` | admin | Change someone's role |
| `/announce <message>` | manager+ | Send a message to everyone |
</details>

<details><summary><b>Attendance</b></summary>

| Command | Who | Description |
|---|---|---|
| `/checkin` / `/checkout` | all | Mark arrival or departure; checkout shows hours worked |
| `/attendance [days]` | all | Your recent records |
| `/summary [YYYY-MM]` | all | Monthly totals: present, late, hours, leave days |
| `/today [date]` | manager+ | Team report: on time, late, on leave, absent |

Automatic: a daily report goes to managers and admins at `DAILY_DIGEST_TIME` on working days.
</details>

<details><summary><b>Leave</b></summary>

| Command | Who | Description |
|---|---|---|
| `/leave <type> \| <start> \| [end] \| [reason]` | all | Request leave. Managers are notified. |
| `/leaves`, `/balance` | all | Your requests and your annual balance |
| `/cancelleave <id>` | all | Cancel a pending leave, or approved leave that hasn't started |
| `/pendingleaves` | manager+ | Requests waiting for review |
| `/approve <id> [note]`, `/reject <id> [note]` | manager+ | Review a request. The employee is notified. |
</details>

<details><summary><b>Meeting rooms</b></summary>

| Command | Who | Description |
|---|---|---|
| `/rooms` | all | List rooms |
| `/book <room> \| <date HH:MM> \| <duration> \| [title]` | all | Book a room. Rejected if it clashes with another booking. |
| `/free <date HH:MM> \| [duration]` | all | Rooms available at that time |
| `/schedule [date] \| [room]` | all | Bookings for a day |
| `/mybookings`, `/cancelbooking <id>` | all | Your bookings |
| `/addroom <name> \| <capacity>` | admin | Add a room |
</details>

<details><summary><b>Tasks</b></summary>

| Command | Who | Description |
|---|---|---|
| `/task <title> \| [due] \| [assignee id] \| [low\|medium\|high]` | all* | Create a task. *Only managers and admins can assign to other people. |
| `/tasks [all]` | all | Your tasks |
| `/done <id>` | all | Complete a task. The creator is notified. |
| `/overdue` | manager+ | All overdue tasks |

Automatic: the assignee gets one reminder when a task is due within `REMINDER_WINDOW_MINUTES`.
</details>

<details><summary><b>Visitors</b></summary>

| Command | Who | Description |
|---|---|---|
| `/visitor <name> \| [expected time] \| [company] \| [purpose]` | all | Pre-register your guest |
| `/walkin <name> \| <host id> \| [company] \| [purpose]` | all | Front desk registers and checks in a visitor in one step |
| `/vcheckin <id>` / `/vcheckout <id>` | all | Check-in issues a badge and alerts the host |
| `/visitors` | all | Who's on site and who's expected today |
</details>

<details><summary><b>Inventory</b></summary>

| Command | Who | Description |
|---|---|---|
| `/stock`, `/lowstock` | all | Stock levels |
| `/request <item> \| <qty>` | all | Request supplies. Managers are notified. |
| `/additem <name> \| <qty> \| [unit] \| [reorder level]` | manager+ | Add an item |
| `/restock <name> \| <qty>` | manager+ | Add stock |
| `/supplyrequests`, `/fulfil <id>`, `/rejectsupply <id> [reason]` | manager+ | Handle requests |

Automatic: a daily low-stock alert goes to admins.
</details>

## Configuration (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | — | Token from @BotFather |
| `ADMIN_IDS` | — | Comma-separated Telegram ids that become admins. If empty, the **first person to register** becomes admin. |
| `ENABLED_BOTS` | all | e.g. `attendance,leave,rooms` |
| `OFFICEBOTS_DB` | `data/office.db` | SQLite file |
| `OFFICEBOTS_TIMEZONE` | `Asia/Karachi` | Office time zone |
| `WORK_START` / `LATE_GRACE_MINUTES` | `09:00` / `15` | Arrivals after start + grace are marked late |
| `WORK_DAYS` | `mon,tue,wed,thu,fri` | Working days, used for leave counting and digests (add `sat` for a 6-day week) |
| `ANNUAL_LEAVE_DAYS` | `20` | Yearly annual-leave allowance |
| `REMINDER_INTERVAL_MINUTES` / `REMINDER_WINDOW_MINUTES` | `15` / `60` | How often to check for task reminders, and how far ahead |
| `DAILY_DIGEST_TIME` | `10:00` | When the attendance report and low-stock alert go out |

## Architecture

```
officebots/
├── core/          config, SQLite schema, clock, parsing helpers, errors
├── services/      business logic, one class per area, no Telegram code (fully unit-tested)
├── bots/          platform-neutral commands and scheduled jobs, one module per bot
├── adapters/      front-ends: telegram_bot.py (python-telegram-bot v21+) and cli.py
├── app.py         wires settings, database and services together
└── __main__.py    python -m officebots {telegram|cli|list}
```

Command handlers return a `Response(text, notify=[(user_id, message), ...])`. Each adapter only decides how to deliver it. This means the same bots could be connected to Slack, WhatsApp or a web dashboard by writing one new adapter.

### Adding a new bot

1. Put the logic in `officebots/services/<name>.py` and expose it from `app.py`.
2. Create `officebots/bots/<name>.py` with a `MODULE = BotModule(...)` that lists its `Command`s (and `Job`s if it needs a schedule).
3. Register the module in `officebots/bots/__init__.py`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## License

MIT
