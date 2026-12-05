"""Registry of available bot modules."""
from __future__ import annotations

from ..core.errors import BotError
from . import attendance, core, inventory, leave, rooms, tasks, visitors
from .base import BotModule, Command

CORE = core.MODULE
OPTIONAL: dict[str, BotModule] = {
    m.key: m
    for m in (attendance.MODULE, leave.MODULE, rooms.MODULE, tasks.MODULE, visitors.MODULE, inventory.MODULE)
}


def select_modules(keys: tuple[str, ...] | list[str] = ()) -> list[BotModule]:
    """Return the core module plus the requested bots (all bots if none given)."""
    keys = [k.strip().lower() for k in keys if k.strip()]
    unknown = [k for k in keys if k not in OPTIONAL and k != "core"]
    if unknown:
        raise BotError(f"Unknown bot(s): {', '.join(unknown)}. Available: {', '.join(OPTIONAL)}.")
    chosen = [OPTIONAL[k] for k in OPTIONAL if not keys or k in keys]
    return [CORE, *chosen]


def command_map(modules: list[BotModule]) -> dict[str, Command]:
    return {c.name: c for m in modules for c in m.commands}
