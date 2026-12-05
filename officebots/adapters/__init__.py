"""Front-ends that expose the bot commands: Telegram and an interactive CLI."""
from __future__ import annotations

import logging

from ..app import Services
from ..bots.base import Command, Job, Response
from ..core.errors import BotError

log = logging.getLogger("officebots")


def dispatch(services: Services, command: Command, user_id: int, args: str) -> Response:
    """Run a command, turning expected errors into friendly replies."""
    try:
        return command.handler(services, user_id, args.strip())
    except BotError as exc:
        return Response(f"⚠️ {exc}")
    except Exception:  # pragma: no cover - safety net
        log.exception("Command /%s failed", command.name)
        return Response("😵 Something went wrong. The error has been logged.")


def run_job(services: Services, job: Job) -> list[tuple[int, str]]:
    try:
        return job.run(services)
    except Exception:  # pragma: no cover
        log.exception("Job %s failed", job.name)
        return []
