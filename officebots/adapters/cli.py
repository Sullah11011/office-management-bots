"""Interactive command-line front-end — try every bot without Telegram.

Type the same commands you'd send on Telegram. Extra CLI-only commands:
  as <user id>   switch which user you are acting as
  tick           run all scheduled jobs now (reminders, digests)
  quit / exit    leave
"""
from __future__ import annotations

from ..app import Services
from ..bots import command_map
from . import dispatch, run_job


def _show(response_text: str, notify: list[tuple[int, str]], services: Services) -> None:
    print(response_text)
    for uid, text in notify:
        indented = text.replace("\n", "\n      ")
        print(f"   📨 → {services.users.name(uid)} [{uid}]: {indented}")


def run(services: Services, user_id: int = 1, script: list[str] | None = None) -> None:
    commands = command_map(services.modules)
    current = user_id
    print("Office Management Bots — CLI mode. Type /help, 'as <id>' to switch user, 'tick' to run jobs, 'quit' to exit.")
    lines = iter(script) if script is not None else None

    while True:
        if lines is not None:
            line = next(lines, None)
            if line is None:
                break
            print(f"[{current}]> {line}")
        else:
            try:
                line = input(f"[{current}]> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line in ("quit", "exit"):
            break
        if line.startswith("as "):
            try:
                current = int(line[3:].strip())
                print(f"Now acting as user {current} ({services.users.name(current)}).")
            except ValueError:
                print("Usage: as <numeric user id>")
            continue
        if line == "tick":
            for module in services.modules:
                for job in module.jobs:
                    notes = run_job(services, job)
                    _show(f"⏱ {job.name}: {len(notes)} message(s)", notes, services)
            continue
        if not line.startswith("/"):
            print("Commands start with / — try /help")
            continue
        name, _, args = line[1:].partition(" ")
        command = commands.get(name.split("@")[0].lower())
        if command is None:
            print(f"Unknown command /{name}. Try /help")
            continue
        response = dispatch(services, command, current, args)
        _show(response.text, response.notify, services)
