"""Shared per-process application state (typed AppKeys avoid stringly-typed lookups)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from aiogram import Bot
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from novadrop.config import Settings
from novadrop.security import SlidingWindowRateLimiter
from novadrop.services.progression import ChannelChecker
from novadrop.timeutil import utcnow


@dataclass(slots=True)
class AppState:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    limiter: SlidingWindowRateLimiter
    webapp_dir: Path
    bot: Bot | None = None
    bot_username: str = ""
    channel_checker: ChannelChecker | None = None
    started_at: datetime = field(default_factory=utcnow)
    ready: bool = False


STATE_KEY: web.AppKey[AppState] = web.AppKey("novadrop_state", AppState)


def get_state(app: web.Application) -> AppState:
    return app[STATE_KEY]
