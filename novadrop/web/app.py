"""aiohttp application factory, middlewares, static hosting and background maintenance."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher
from aiohttp import ClientConnectionError, web
from sqlalchemy.exc import OperationalError as SQLAlchemyOperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from novadrop.config import Settings
from novadrop.db import create_engine_and_session, init_db
from novadrop.errors import DomainError, not_found, rate_limited
from novadrop.idempotency import prune_idempotency_records
from novadrop.security import SlidingWindowRateLimiter
from novadrop.services.games import sweep_expired_mines
from novadrop.services.seeds import get_active_seed
from novadrop.web.deps import client_ip
from novadrop.web.routes import register_routes
from novadrop.web.state import STATE_KEY, AppState

log = logging.getLogger("novadrop.web")

SWEEP_INTERVAL_SEC = 15.0
PRUNE_EVERY_SWEEPS = 240  # ~1 hour at 15s interval
IP_RATE_LIMIT = 150
IP_RATE_WINDOW_SEC = 10.0
MAX_BODY_BYTES = 64 * 1024

STATIC_FILES: dict[str, str] = {
    "index.html": "text/html; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "styles.css": "text/css; charset=utf-8",
    "favicon.svg": "image/svg+xml",
}

CSP = (
    "default-src 'self'; "
    "script-src 'self' https://telegram.org; "
    # Inline style custom props are used for CSSOM wheel rotation/progress; scripts stay strict.
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'self' https://*.telegram.org https://web.telegram.org https://t.me "
    "https://*.arena.ai https://arena.ai https://*.e2b.app "
    "http://localhost:* https://localhost:* http://127.0.0.1:*"
)


@web.middleware
async def boundary_middleware(
    request: web.Request,
    handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
) -> web.StreamResponse:
    request_id = uuid.uuid4().hex[:12]
    state = request.app.get(STATE_KEY)
    try:
        if state is not None and request.path.startswith("/api/"):
            ip = client_ip(request)
            retry = state.limiter.check(
                f"ip:{ip}",
                limit=IP_RATE_LIMIT,
                window_sec=IP_RATE_WINDOW_SEC,
            )
            if retry:
                raise rate_limited(retry)
        response = await handler(request)
    except DomainError as exc:
        headers = {"Retry-After": str(exc.details["retry_after_sec"])} if exc.status == 429 else None
        response = web.json_response(exc.to_dict(), status=exc.status, headers=headers)
    except SQLAlchemyOperationalError:
        log.warning("db operational error req=%s path=%s", request_id, request.path)
        response = web.json_response(
            {
                "ok": False,
                "error": {
                    "code": "DB_BUSY",
                    "message": "База занята парой миллисекунд — повтори действие.",
                    "details": {"request_id": request_id},
                },
            },
            status=503,
        )
    except (ClientConnectionError, asyncio.CancelledError):
        raise
    except web.HTTPException as exc:
        if exc.status == 413 or (exc.status >= 400 and request.path.startswith("/api/")):
            code = "BODY_TOO_LARGE" if exc.status == 413 else f"HTTP_{exc.status}"
            message = "Тело запроса больше 64 КиБ." if exc.status == 413 else (exc.reason or "Ошибка HTTP.")
            response = web.json_response(
                {"ok": False, "error": {"code": code, "message": message}},
                status=exc.status,
                headers=exc.headers if exc.status != 413 else None,
            )
        else:
            # aiohttp 3.11 deprecates returning HTTPException; decorate and re-raise it.
            _apply_security_headers(exc, request_id=request_id, path=request.path)
            raise
    except Exception:
        log.exception("unhandled error req=%s %s %s", request_id, request.method, request.path)
        response = web.json_response(
            {
                "ok": False,
                "error": {
                    "code": "INTERNAL",
                    "message": "Внутренняя ошибка сервера.",
                    "details": {"request_id": request_id},
                },
            },
            status=500,
        )

    _apply_security_headers(response, request_id=request_id, path=request.path)
    return response


def _apply_security_headers(response: web.StreamResponse, *, request_id: str, path: str) -> None:
    response.headers["X-Request-Id"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    # X-Frame-Options is intentionally absent: SAMEORIGIN blocks web.telegram.org WebViews;
    # embedding is restricted to Telegram origins via CSP frame-ancestors below.
    response.headers["Content-Security-Policy"] = CSP
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if path.startswith("/api/") or path in {"/", "/index.html"}:
        response.headers["Cache-Control"] = "no-store"


def _default_webapp_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "webapp"


def make_static_handler(filename: str) -> Callable[[web.Request], Awaitable[web.StreamResponse]]:
    async def serve(request: web.Request) -> web.StreamResponse:
        state = request.app[STATE_KEY]
        target = (state.webapp_dir / filename).resolve()
        if target.parent != state.webapp_dir.resolve() or not target.is_file():
            raise not_found("ASSET_NOT_FOUND", "Файл не найден.")
        content_type = STATIC_FILES[filename]
        body = target.read_bytes()
        return web.Response(
            body=body,
            content_type=content_type.split(";", 1)[0],
            charset="utf-8" if "charset=utf-8" in content_type else None,
            headers={"Cache-Control": "no-cache"},
        )

    return serve


async def _noop_lifecycle(_app: web.Application) -> AsyncIterator[None]:
    yield


def create_app(
    settings: Settings,
    *,
    engine: AsyncEngine | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    bot: Bot | None = None,
    dispatcher: Dispatcher | None = None,
    bot_services: Any = None,
    webapp_dir: Path | None = None,
    run_background: bool = True,
    prime_bot: bool = True,
) -> web.Application:
    if engine is None or session_factory is None:
        engine, session_factory = create_engine_and_session(
            settings.database_url,
            sqlite_busy_timeout_ms=settings.sqlite_busy_timeout_ms,
        )
    state = AppState(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        limiter=SlidingWindowRateLimiter(max_keys=50_000),
        webapp_dir=(webapp_dir or _default_webapp_dir()).resolve(),
        bot=bot,
    )

    app = web.Application(
        middlewares=[boundary_middleware],
        client_max_size=MAX_BODY_BYTES,
    )
    app[STATE_KEY] = state
    register_routes(app)
    app.router.add_get("/", make_static_handler("index.html"))
    app.router.add_get("/index.html", make_static_handler("index.html"))
    app.router.add_get("/static/app.js", make_static_handler("app.js"))
    app.router.add_get("/static/styles.css", make_static_handler("styles.css"))
    app.router.add_get("/favicon.svg", make_static_handler("favicon.svg"))
    app.router.add_get("/favicon.ico", make_static_handler("favicon.svg"))

    if bot is not None and dispatcher is not None and settings.bot_mode == "webhook":
        from novadrop.bot.runner import make_webhook_handler

        app.router.add_post(settings.webhook_path, make_webhook_handler(bot, dispatcher, settings))

    if not run_background:
        app.cleanup_ctx.append(_noop_lifecycle)
        return app

    async def lifecycle(app_ref: web.Application) -> AsyncIterator[None]:
        st = app_ref[STATE_KEY]
        stop_event = asyncio.Event()
        tasks: list[asyncio.Task[Any]] = []

        await init_db(st.engine)
        async with st.session_factory.begin() as session:
            await get_active_seed(session)

        if st.bot is not None:
            from novadrop.bot.handlers import make_channel_checker
            from novadrop.bot.runner import prime_bot_identity, register_webhook, run_polling

            if st.settings.required_channel:
                st.channel_checker = await make_channel_checker(st.bot, st.settings)
            if prime_bot and bot_services is not None:
                st.bot_username = await prime_bot_identity(st.bot, bot_services)
            if dispatcher is not None:
                if st.settings.bot_mode == "webhook":
                    if prime_bot:
                        try:
                            async with asyncio.timeout(8.0):
                                await register_webhook(st.bot, st.settings)
                        except Exception as exc:
                            log.error("webhook registration failed: %s", str(exc)[:200])
                elif st.settings.bot_mode == "polling" and bot_services is not None:
                    tasks.append(
                        asyncio.create_task(
                            run_polling(st.bot, dispatcher, bot_services, stop_event),
                            name="novadrop-bot-polling",
                        )
                    )

        async def maintenance_loop() -> None:
            tick = 0
            while not stop_event.is_set():
                try:
                    async with asyncio.timeout(20.0):
                        swept = await sweep_expired_mines(st.session_factory, st.settings)
                        if swept:
                            log.info("mines sweep settled %d expired rounds", swept)
                        tick += 1
                        if tick % PRUNE_EVERY_SWEEPS == 0:
                            async with st.session_factory.begin() as session:
                                removed = await prune_idempotency_records(session)
                                if removed:
                                    log.info("pruned %d expired idempotency records", removed)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    log.exception("maintenance tick failed")
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=SWEEP_INTERVAL_SEC)
                except TimeoutError:
                    continue

        tasks.append(asyncio.create_task(maintenance_loop(), name="novadrop-maintenance"))
        st.ready = True
        log.info(
            "%s ready db=%s bot=%s dev_auth=%s",
            st.settings.app_name,
            st.settings.database_url.split("://", 1)[0],
            st.settings.bot_mode if st.bot else "disabled",
            st.settings.allow_dev_auth,
        )
        try:
            yield
        finally:
            st.ready = False
            stop_event.set()
            for task in tasks:
                task.cancel()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, Exception) and not isinstance(result, asyncio.CancelledError):
                    log.warning("background task stopped with: %r", result)
            if st.bot is not None:
                await st.bot.session.close()
            await st.engine.dispose()

    app.cleanup_ctx.append(lifecycle)
    return app
