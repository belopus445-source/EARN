"""HTTP routes for the Mini App. Every mutation accepts an optional per-user Idempotency-Key."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop import __version__, economy
from novadrop.catalog import (
    BPS,
    DICE_MAX_CHANCE,
    DICE_MIN_CHANCE,
    HOUSE_EDGE_BPS,
    MAX_BET_SPARKS,
    MAX_ROUND_PAYOUT_SPARKS,
    MIN_BET_SPARKS,
    MINES_ALLOWED_COUNTS,
    MINES_GRID_SIZE,
    MINES_MAX_MULT_BPS,
    SHARDS_PER_TOKEN,
    SPARKS_PER_STAR,
    WHEEL_MODES,
    dice_multiplier_bps,
)
from novadrop.db import check_db
from novadrop.errors import bad_request
from novadrop.idempotency import run_idempotent
from novadrop.models import User
from novadrop.services import cases, games, inventory, payments, payouts, progression, seeds, users
from novadrop.timeutil import to_iso, utcnow
from novadrop.web.deps import (
    AuthContext,
    authenticate,
    idem_key,
    read_json_object,
    require_playable,
)
from novadrop.web.state import AppState, get_state

MAX_HISTORY_LIMIT = 50


def ok(data: dict[str, Any] | list[Any], *, status: int = 200) -> web.Response:
    return web.json_response({"ok": True, "data": data}, status=status)


async def _mutate(
    request: web.Request,
    auth: AuthContext,
    *,
    scope: str,
    payload: dict[str, Any],
    handler: Callable[[AsyncSession], Awaitable[dict[str, Any]]],
    allow_blocked: bool = False,
) -> web.Response:
    if not allow_blocked:
        require_playable(auth)
    state = get_state(request.app)
    result = await run_idempotent(
        state.session_factory,
        user_id=auth.user_id,
        key=idem_key(request),
        scope=scope,
        payload=payload,
        handler=handler,
    )
    return ok(result)


def _parse_limit(raw: str | None, default: int = 12) -> int:
    if not raw:
        return default
    if not raw.isdigit():
        raise bad_request("BAD_LIMIT", "limit: целое число 1..50.")
    value = int(raw)
    if not 1 <= value <= MAX_HISTORY_LIMIT:
        raise bad_request("BAD_LIMIT", "limit: целое число 1..50.")
    return value


def _limits_public() -> dict[str, Any]:
    wheel: dict[str, Any] = {}
    for mode_id, mode in WHEEL_MODES.items():
        segments = mode["segments"]
        assert isinstance(segments, tuple)
        wheel[mode_id] = {
            "title": mode["title"],
            "rtp_bps": sum(seg.mult_bps * seg.weight for seg in segments) // BPS,
            "segments": [{"mult_bps": s.mult_bps, "weight": s.weight} for s in segments],
        }
    return {
        "sparks_per_star": SPARKS_PER_STAR,
        "bps": BPS,
        "house_edge_bps": HOUSE_EDGE_BPS,
        "min_bet_sparks": MIN_BET_SPARKS,
        "max_bet_sparks": MAX_BET_SPARKS,
        "max_round_payout_sparks": MAX_ROUND_PAYOUT_SPARKS,
        "dice": {
            "min_chance": DICE_MIN_CHANCE,
            "max_chance": DICE_MAX_CHANCE,
            "min_mult_bps": dice_multiplier_bps(DICE_MAX_CHANCE),
            "max_mult_bps": dice_multiplier_bps(DICE_MIN_CHANCE),
        },
        "mines": {
            "grid_size": MINES_GRID_SIZE,
            "allowed_counts": list(MINES_ALLOWED_COUNTS),
            "max_mult_bps": MINES_MAX_MULT_BPS,
        },
        "wheel": wheel,
        "shards_per_token": SHARDS_PER_TOKEN,
    }


def _user_public(state: AppState, user: User) -> dict[str, Any]:
    ref_code = f"ref_{user.tg_id}"
    bot_name = state.bot_username
    ref_link = f"https://t.me/{bot_name}?start={ref_code}" if bot_name else ""
    return {
        "tg_id": user.tg_id,
        "display_name": user.display_name,
        "username": user.username,
        "is_premium": user.is_premium,
        "is_admin": user.tg_id in state.settings.admin_ids,
        "is_blocked": user.is_blocked,
        "block_reason": user.block_reason if user.is_blocked else "",
        "created_at": to_iso(user.created_at),
        "stats": {
            "total_wagered_sparks": user.total_wagered_sparks,
            "total_won_sparks": user.total_won_sparks,
            "total_deposited_sparks": user.total_deposited_sparks,
            "total_withdrawn_sparks": user.total_withdrawn_sparks,
            "rounds_settled": user.rounds_settled,
            "best_win_sparks": user.best_win_sparks,
            "best_mult_bps": user.best_mult_bps,
        },
        "referral": {
            "code": ref_code,
            "link": ref_link,
            "bot_username": bot_name,
            "count": user.referrals_count,
            "activated": user.referrals_activated,
            "earned_sparks": user.referral_earned_sparks,
        },
    }


async def healthz(request: web.Request) -> web.Response:
    state = get_state(request.app)
    async with state.session_factory() as session:
        await check_db(session)
    return web.json_response(
        {
            "ok": True,
            "status": "ok" if state.ready else "starting",
            "app": state.settings.app_name,
            "version": __version__,
            "bot_enabled": state.bot is not None,
            "time": to_iso(utcnow()),
        }
    )


async def public_config(request: web.Request) -> web.Response:
    state = get_state(request.app)
    return ok(
        {
            "app_name": state.settings.app_name,
            "version": __version__,
            "bot_enabled": state.bot is not None,
            "bot_username": state.bot_username,
            "channel_url": state.settings.channel_link(),
            "dev_auth": state.settings.allow_dev_auth,
            "limits": _limits_public(),
        }
    )


async def bootstrap(request: web.Request) -> web.Response:
    state = get_state(request.app)
    settings = state.settings
    auth = await authenticate(request, bucket="read")
    now = utcnow()
    tz = settings.timezone()
    async with state.session_factory.begin() as session:
        user = await users.lock_user(session, auth.user_id)
        counts = await inventory.list_inventory(session, user.tg_id)
        mines_payload = await games.mines_state(session, settings, user_id=user.tg_id)
        fairness = await seeds.fairness_overview(session, user)
        snap = await economy.wallet_snapshot(session, user.tg_id)
        data = {
            "app_name": settings.app_name,
            "server_time": to_iso(now),
            "bot": {"enabled": state.bot is not None, "username": state.bot_username},
            "user": _user_public(state, user),
            "wallet": snap.to_dict(),
            "daily": cases.daily_view(user, counts, now=now, tz=tz),
            "cases": [cases.case_public(case, counts) for case in cases.CASES.values()],
            "inventory": inventory.inventory_public(counts),
            "tasks": await progression.tasks_view(session, settings, user),
            "packs": payments.packs_public(),
            "payouts": {
                "rules": payouts.payout_rules(user, settings),
                "items": await payouts.list_user_payouts(session, user.tg_id, limit=8),
            },
            "active_mines": mines_payload["round"],
            "recent": {
                "rounds": await games.recent_rounds(session, user.tg_id, limit=10),
                "cases": await cases.recent_case_opens(session, user.tg_id, limit=10),
                "ledger": await progression.wallet_history(session, user.tg_id, limit=20),
            },
            "live_drops": await cases.live_drops(session, limit=14),
            "fairness": fairness,
            "limits": _limits_public(),
            "start_param": auth.verified.start_param,
            "start_promo": users.extract_promo_from_start(auth.verified.start_param),
            "channel_url": settings.channel_link(),
        }
    return ok(data)


async def claim_daily(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="bonus")
    body = await read_json_object(request)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await cases.claim_daily_case(session, state.settings, user_id=auth.user_id)

    return await _mutate(request, auth, scope="cases.daily", payload=body, handler=handler)


async def open_case(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="case")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await cases.open_paid_case(
            session,
            state.settings,
            user_id=auth.user_id,
            case_id=body.get("case_id"),
        )

    return await _mutate(request, auth, scope="cases.open", payload=body, handler=handler)


async def craft_key(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="bonus")
    body = await read_json_object(request)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        crafted = await inventory.craft_supernova_key(session, auth.user_id)
        snap = await economy.wallet_snapshot(session, auth.user_id)
        user = await users.lock_user(session, auth.user_id)
        counts = await inventory.list_inventory(session, auth.user_id)
        return {
            **crafted,
            "wallet": snap.to_dict(),
            "cases": [cases.case_public(case, counts) for case in cases.CASES.values()],
            "daily": cases.daily_view(user, counts, now=utcnow(), tz=state.settings.timezone()),
        }

    return await _mutate(request, auth, scope="inventory.craft", payload=body, handler=handler)


async def play_dice(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="game")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await games.play_dice(
            session,
            state.settings,
            user_id=auth.user_id,
            bet_sparks=body.get("bet_sparks"),
            chance=body.get("chance"),
            direction=body.get("direction", "under"),
        )

    return await _mutate(request, auth, scope="games.dice", payload=body, handler=handler)


async def play_wheel(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="game")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await games.play_wheel(
            session,
            state.settings,
            user_id=auth.user_id,
            bet_sparks=body.get("bet_sparks"),
            mode=body.get("mode"),
        )

    return await _mutate(request, auth, scope="games.wheel", payload=body, handler=handler)


async def mines_start(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="game")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await games.mines_start(
            session,
            state.settings,
            user_id=auth.user_id,
            bet_sparks=body.get("bet_sparks"),
            mines_count=body.get("mines_count"),
        )

    return await _mutate(request, auth, scope="mines.start", payload=body, handler=handler)


async def mines_reveal(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="mines")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await games.mines_reveal(
            session,
            state.settings,
            user_id=auth.user_id,
            round_id=body.get("round_id"),
            tile=body.get("tile"),
        )

    return await _mutate(request, auth, scope="mines.reveal", payload=body, handler=handler)


async def mines_cashout(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="mines")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await games.mines_cashout(
            session,
            state.settings,
            user_id=auth.user_id,
            round_id=body.get("round_id"),
        )

    return await _mutate(request, auth, scope="mines.cashout", payload=body, handler=handler)


async def mines_state(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="read")
    require_playable(auth)
    round_id = request.query.get("round_id") or None
    if round_id is not None and len(round_id) != 32:
        raise bad_request("BAD_ROUND_ID", "Некорректный id раунда.")
    async with state.session_factory.begin() as session:
        result = await games.mines_state(
            session,
            state.settings,
            user_id=auth.user_id,
            round_id=round_id,
        )
    return ok(result)


async def tasks_claim(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="bonus")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await progression.claim_task(
            session,
            state.settings,
            user_id=auth.user_id,
            task_id=body.get("task_id"),
            channel_checker=state.channel_checker,
        )

    return await _mutate(request, auth, scope="tasks.claim", payload=body, handler=handler)


async def promo_redeem(request: web.Request) -> web.Response:
    auth = await authenticate(request, bucket="bonus")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await progression.redeem_promo(
            session,
            user_id=auth.user_id,
            raw_code=body.get("code"),
        )

    return await _mutate(request, auth, scope="promo.redeem", payload=body, handler=handler)


async def leaderboard(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="read")
    board = request.query.get("board", "wins")
    async with state.session_factory() as session:
        user = await session.get(User, auth.user_id)
        assert user is not None
        data = await progression.leaderboard(session, board=board, viewer=user, limit=20)
    return ok(data)


async def live_drops(request: web.Request) -> web.Response:
    state = get_state(request.app)
    await authenticate(request, bucket="read")
    async with state.session_factory() as session:
        items = await cases.live_drops(session, limit=14)
    return ok({"items": items})


async def wallet_invoice(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="wallet")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await payments.create_stars_invoice(
            session,
            state.settings,
            bot=state.bot,
            user_id=auth.user_id,
            pack_id=body.get("pack_id"),
        )

    return await _mutate(request, auth, scope="wallet.invoice", payload=body, handler=handler)


async def history(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="read")
    limit = _parse_limit(request.query.get("limit"), default=20)
    async with state.session_factory() as session:
        return ok(
            {
                "ledger": await progression.wallet_history(session, auth.user_id, limit=limit),
                "rounds": await games.recent_rounds(session, auth.user_id, limit=min(limit, 15)),
                "cases": await cases.recent_case_opens(session, auth.user_id, limit=min(limit, 15)),
                "payouts": await payouts.list_user_payouts(session, auth.user_id, limit=10),
            }
        )


async def payout_request(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="wallet")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        result = await payouts.request_payout(
            session,
            state.settings,
            user_id=auth.user_id,
            amount_sparks=body.get("amount_sparks"),
            method=body.get("method"),
            destination=body.get("destination"),
        )
        if state.bot is not None and state.settings.admin_ids:
            from novadrop.bot.handlers import fmt_stars, notify_admins

            p = result["payout"]
            from novadrop.bot.handlers import BotServices, esc

            services = BotServices(settings=state.settings, session_factory=state.session_factory)
            await notify_admins(
                state.bot,
                services,
                f"Заявка из Mini App #{p['id'][:10]} · user <code>{auth.user_id}</code>: "
                f"{fmt_stars(p['net_sparks'])} ({esc(p['method'])} → {esc(p['destination'])}). /payouts",
            )
        return result

    return await _mutate(request, auth, scope="payouts.request", payload=body, handler=handler)


async def payout_cancel(request: web.Request) -> web.Response:
    auth = await authenticate(request, bucket="wallet")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await payouts.cancel_payout(
            session,
            user_id=auth.user_id,
            payout_id=body.get("payout_id"),
        )

    return await _mutate(request, auth, scope="payouts.cancel", payload=body, handler=handler)


async def fairness_get(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="fairness")
    async with state.session_factory.begin() as session:
        user = await users.lock_user(session, auth.user_id)
        data = await seeds.fairness_overview(session, user)
    return ok(data)


async def fairness_client_seed(request: web.Request) -> web.Response:
    auth = await authenticate(request, bucket="fairness")
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        user = await users.lock_user(session, auth.user_id)
        changed = await users.change_client_seed(session, user, body.get("client_seed"))
        return {**changed, "fairness": await seeds.fairness_overview(session, user)}

    return await _mutate(request, auth, scope="fairness.client_seed", payload=body, handler=handler)


async def fairness_verify(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate(request, bucket="fairness")
    kind = request.query.get("kind", "")
    object_id = request.query.get("id", "")
    if not re.fullmatch(r"[0-9a-fA-F]{32}", object_id):
        raise bad_request("BAD_OBJECT_ID", "id объекта: 32 hex-символа.")
    async with state.session_factory() as session:
        result = await seeds.verify_player_artifact(
            session,
            user_id=auth.user_id,
            kind=kind,
            object_id=object_id.lower(),
        )
    return ok(result)


def register_routes(app: web.Application) -> None:
    app.router.add_get("/healthz", healthz)
    app.router.add_get("/api/config", public_config)
    app.router.add_post("/api/bootstrap", bootstrap)
    app.router.add_post("/api/cases/daily", claim_daily)
    app.router.add_post("/api/cases/open", open_case)
    app.router.add_post("/api/inventory/craft", craft_key)
    app.router.add_post("/api/games/dice", play_dice)
    app.router.add_post("/api/games/wheel", play_wheel)
    app.router.add_post("/api/games/mines/start", mines_start)
    app.router.add_post("/api/games/mines/reveal", mines_reveal)
    app.router.add_post("/api/games/mines/cashout", mines_cashout)
    app.router.add_get("/api/games/mines/state", mines_state)
    app.router.add_post("/api/tasks/claim", tasks_claim)
    app.router.add_post("/api/promo/redeem", promo_redeem)
    app.router.add_get("/api/leaderboard", leaderboard)
    app.router.add_get("/api/live-drops", live_drops)
    app.router.add_get("/api/history", history)
    app.router.add_post("/api/wallet/invoice", wallet_invoice)
    app.router.add_post("/api/payouts/request", payout_request)
    app.router.add_post("/api/payouts/cancel", payout_cancel)
    app.router.add_get("/api/fairness", fairness_get)
    app.router.add_post("/api/fairness/client-seed", fairness_client_seed)
    app.router.add_get("/api/fairness/verify", fairness_verify)

    from novadrop.web.routes_admin import register_admin_routes

    register_admin_routes(app)
