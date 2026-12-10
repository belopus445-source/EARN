"""Bot construction plus polling / secret-checked webhook execution."""

from __future__ import annotations

import asyncio
import hmac
import logging
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError, TelegramRetryAfter
from aiogram.types import BotCommand, Update
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from novadrop.bot.handlers import BotServices, build_router, configure_menu_button
from novadrop.config import Settings

log = logging.getLogger("novadrop.bot.runner")

ALLOWED_UPDATES = ["message", "pre_checkout_query", "callback_query"]


def create_bot(settings: Settings) -> Bot:
    if not settings.bot_enabled:
        raise RuntimeError("bot is disabled")
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
    )


def create_dispatcher(settings: Settings, sf: async_sessionmaker[AsyncSession]) -> tuple[Dispatcher, BotServices]:
    services = BotServices(settings=settings, session_factory=sf)
    dp = Dispatcher()
    dp.include_router(build_router(services))
    return dp, services


async def prime_bot_identity(
    bot: Bot,
    services: BotServices,
    *,
    timeout_sec: float = 8.0,
) -> str:
    try:
        async with asyncio.timeout(timeout_sec):
            me = await bot.get_me()
            services.bot_username = me.username or ""
            await bot.set_my_commands(
                [
                    BotCommand(command="app", description="Открыть NOVADROP"),
                    BotCommand(command="balance", description="Баланс и оборот"),
                    BotCommand(command="promo", description="Активировать промокод"),
                    BotCommand(command="payout", description="Заявка на выплату"),
                    BotCommand(command="fair", description="Проверка честности"),
                    BotCommand(command="help", description="Команды"),
                ]
            )
            await configure_menu_button(bot, services.settings)
            return services.bot_username
    except Exception as exc:
        # Offline dev sandboxes cannot reach api.telegram.org; web server still serves API/UI.
        log.warning("bot identity/commands not primed (%s): %s", exc.__class__.__name__, str(exc)[:160])
        return ""


async def run_polling(
    bot: Bot,
    dp: Dispatcher,
    services: BotServices,
    stop_event: asyncio.Event,
) -> None:
    backoff = 2.0
    while not stop_event.is_set():
        try:
            await bot.delete_webhook(drop_pending_updates=False)
            polling_task = asyncio.create_task(
                dp.start_polling(
                    bot,
                    allowed_updates=ALLOWED_UPDATES,
                    handle_signals=False,
                ),
                name="novadrop-aiogram-polling",
            )
            stop_task = asyncio.create_task(stop_event.wait(), name="novadrop-bot-stop")
            done, _pending = await asyncio.wait(
                {polling_task, stop_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if stop_task in done:
                await dp.stop_polling()
                try:
                    await asyncio.wait_for(polling_task, timeout=10)
                except (TimeoutError, asyncio.CancelledError):
                    polling_task.cancel()
                return
            stop_task.cancel()
            exc = polling_task.exception()
            if exc:
                raise exc
            return
        except asyncio.CancelledError:
            raise
        except TelegramRetryAfter as exc:
            log.warning("polling flood wait %.1fs", exc.retry_after)
            await asyncio.sleep(min(60.0, float(exc.retry_after)))
        except (TelegramNetworkError, OSError, TimeoutError) as exc:
            log.warning("polling network error (%s), retry in %.1fs", exc.__class__.__name__, backoff)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                return
            except TimeoutError:
                backoff = min(30.0, backoff * 1.7)
        except Exception:
            if stop_event.is_set():
                return
            log.exception("polling crashed; retry in %.1fs", backoff)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                return
            except TimeoutError:
                backoff = min(30.0, backoff * 1.7)


def make_webhook_handler(
    bot: Bot,
    dp: Dispatcher,
    settings: Settings,
) -> Any:
    secret = settings.effective_webhook_secret

    async def handle(request: web.Request) -> web.Response:
        if secret:
            received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if not hmac.compare_digest(received.encode("utf-8"), secret.encode("utf-8")):
                return web.json_response({"ok": False}, status=401)
        try:
            payload = await request.json()
            update = Update.model_validate(payload)
        except Exception:
            return web.json_response({"ok": False, "error": "bad update"}, status=400)
        try:
            async with asyncio.timeout(9.0):
                await dp.feed_update(bot, update)
        except TimeoutError:
            log.warning("webhook update %s exceeded 9s budget", update.update_id)
        except Exception:
            log.exception("webhook feed_update failed update_id=%s", update.update_id)
        return web.json_response({"ok": True})

    return handle


async def register_webhook(bot: Bot, settings: Settings) -> None:
    url = f"{settings.public_url}{settings.webhook_path}"
    await bot.set_webhook(
        url=url,
        secret_token=settings.effective_webhook_secret or None,
        allowed_updates=ALLOWED_UPDATES,
        drop_pending_updates=False,
        max_connections=40,
    )
    log.info("webhook registered at %s", url)
