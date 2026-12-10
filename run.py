#!/usr/bin/env python3
"""NOVADROP single-process entrypoint: aiohttp API + Mini App statics + aiogram bot."""

from __future__ import annotations

from pathlib import Path

from aiohttp import web

from novadrop.config import Settings, load_dotenv, settings_from_env
from novadrop.db import create_engine_and_session
from novadrop.web.app import create_app

ROOT = Path(__file__).resolve().parent


def build_application(settings: Settings) -> web.Application:
    engine, sf = create_engine_and_session(
        settings.database_url,
        sqlite_busy_timeout_ms=settings.sqlite_busy_timeout_ms,
    )
    bot = None
    dp = None
    services = None
    if settings.bot_enabled:
        from aiogram.exceptions import TokenValidationError

        from novadrop.bot.runner import create_bot, create_dispatcher

        try:
            bot = create_bot(settings)
        except TokenValidationError as exc:
            raise SystemExit(f"BOT_TOKEN has invalid format: {exc}") from exc
        dp, services = create_dispatcher(settings, sf)

    return create_app(
        settings,
        engine=engine,
        session_factory=sf,
        bot=bot,
        dispatcher=dp,
        bot_services=services,
        webapp_dir=ROOT / "webapp",
    )


def main() -> None:
    load_dotenv(ROOT / ".env")
    settings = settings_from_env()
    settings.configure_logging()
    app = build_application(settings)
    web.run_app(
        app,
        host=settings.host,
        port=settings.port,
        access_log=None,
        print=lambda line: print(line, flush=True),
    )


if __name__ == "__main__":
    main()
