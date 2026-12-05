"""Platform-neutral command definitions.

A command handler receives the service container, the caller's user id and the
raw argument string, and returns a Response. Adapters (Telegram, CLI) turn the
Response into messages: `text` goes back to the caller, `notify` entries are
sent to other users (e.g. telling a manager about a new leave request).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time
from typing import TYPE_CHECKING, Callable, Union

if TYPE_CHECKING:
    from ..app import Services
    from ..core.config import Settings

Notification = tuple[int, str]


@dataclass
class Response:
    text: str
    notify: list[Notification] = field(default_factory=list)


Handler = Callable[["Services", int, str], Response]


@dataclass(frozen=True)
class Command:
    name: str
    usage: str
    help: str
    handler: Handler
    staff_only: bool = False


@dataclass(frozen=True)
class Job:
    """A scheduled job. `when` returns minutes (repeat interval) or a time (run daily)."""

    name: str
    when: Callable[["Settings"], Union[int, time]]
    run: Callable[["Services"], list[Notification]]


@dataclass(frozen=True)
class BotModule:
    key: str
    title: str
    description: str
    commands: tuple[Command, ...]
    jobs: tuple[Job, ...] = ()


def notify_many(user_ids: list[int], text: str, exclude: int | None = None) -> list[Notification]:
    return [(uid, text) for uid in user_ids if uid != exclude]
