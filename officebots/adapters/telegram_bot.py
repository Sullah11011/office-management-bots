"""Telegram front-end built on python-telegram-bot (v21+)."""
from __future__ import annotations

import logging
from datetime import time
from zoneinfo import ZoneInfo

from telegram import BotCommand, Update
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes

from ..app import Services
from ..bots.base import Command, Job
from . import dispatch, run_job

log = logging.getLogger("officebots.telegram")

MAX_MESSAGE = 4000  # Telegram limit is 4096 characters


def _chunks(text: str) -> list[str]:
    if len(text) <= MAX_MESSAGE:
        return [text]
    parts, current = [], ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > MAX_MESSAGE:
            parts.append(current)
            current = ""
        current += line
    return parts + [current] if current else parts


async def _send(bot, chat_id: int, text: str) -> None:
    for chunk in _chunks(text):
        try:
            await bot.send_message(chat_id=chat_id, text=chunk)
        except TelegramError as exc:
            # Usually the user never opened a private chat with the bot.
            log.warning("Could not message %s: %s", chat_id, exc)
            return


def _make_handler(services: Services, command: Command):
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user, message = update.effective_user, update.effective_message
        if user is None or message is None or message.text is None:
            return
        parts = message.text.split(maxsplit=1)
        args = parts[1] if len(parts) > 1 else ""
        response = dispatch(services, command, user.id, args)
        for chunk in _chunks(response.text):
            await message.reply_text(chunk)
        for chat_id, text in response.notify:
            await _send(context.bot, chat_id, text)

    return handler


def _make_job(services: Services, job: Job):
    async def callback(context: ContextTypes.DEFAULT_TYPE) -> None:
        for chat_id, text in run_job(services, job):
            await _send(context.bot, chat_id, text)

    return callback


def build_application(services: Services) -> Application:
    token = services.settings.telegram_token
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env and add your token from @BotFather.")

    commands = [c for m in services.modules for c in m.commands]

    async def post_init(app: Application) -> None:
        await app.bot.set_my_commands([BotCommand(c.name, c.help[:256]) for c in commands])
        log.info("Registered %d commands with Telegram", len(commands))

    app = Application.builder().token(token).post_init(post_init).build()
    for command in commands:
        app.add_handler(CommandHandler(command.name, _make_handler(services, command)))

    zone = ZoneInfo(services.settings.timezone)
    jobs = [j for m in services.modules for j in m.jobs]
    if jobs and app.job_queue is None:
        log.warning("Scheduled jobs disabled: install python-telegram-bot[job-queue] to enable reminders and digests.")
    elif app.job_queue is not None:
        for job in jobs:
            when = job.when(services.settings)
            if isinstance(when, time):
                app.job_queue.run_daily(_make_job(services, job), time=when.replace(tzinfo=zone), name=job.name)
                log.info("Job %s scheduled daily at %s", job.name, when.strftime("%H:%M"))
            else:
                app.job_queue.run_repeating(_make_job(services, job), interval=when * 60, first=30, name=job.name)
                log.info("Job %s scheduled every %d min", job.name, when)
    return app


def run(services: Services) -> None:
    app = build_application(services)
    names = ", ".join(m.title for m in services.modules)
    log.info("Starting Telegram bot with: %s", names)
    app.run_polling(allowed_updates=Update.ALL_TYPES)
