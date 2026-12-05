"""Entry point: python -m officebots {telegram|cli|list} [--bots ...] [--db PATH]"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace

from .app import build_services
from .bots import OPTIONAL, select_modules
from .core.config import Settings
from .core.errors import BotError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="officebots", description="Office management bots for Telegram")
    parser.add_argument("mode", choices=["telegram", "cli", "list"], help="run on Telegram, try in the terminal, or list bots")
    parser.add_argument("--bots", default=None, help=f"comma-separated subset of: {','.join(OPTIONAL)} (default: all)")
    parser.add_argument("--db", default=None, help="SQLite database path (overrides OFFICEBOTS_DB); ':memory:' for a throwaway demo")
    parser.add_argument("--user", type=int, default=1, help="CLI mode: user id to start as")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.mode == "list":
        for module in OPTIONAL.values():
            print(f"{module.key:<11} {module.title} — {module.description}")
        return 0

    settings = Settings.from_env()
    if args.db:
        settings = replace(settings, db_path=args.db)
    keys = args.bots.split(",") if args.bots else list(settings.enabled_bots)
    try:
        modules = select_modules(keys)
    except BotError as exc:
        print(exc, file=sys.stderr)
        return 2

    services = build_services(settings)
    services.modules = modules

    if args.mode == "cli":
        from .adapters import cli
        cli.run(services, user_id=args.user)
    else:
        from .adapters import telegram_bot
        telegram_bot.run(services)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
