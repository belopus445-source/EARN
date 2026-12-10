"""Operator Mini App API (/api/admin/*). Every route re-checks settings.admin_ids server-side."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop.errors import DomainError, bad_request, bot_unavailable, conflict, not_found
from novadrop.models import AuditLog, StarPayment
from novadrop.services import admin_ops, payments, payouts
from novadrop.timeutil import to_iso, utcnow
from novadrop.web.deps import authenticate_admin, read_json_object
from novadrop.web.routes import _mutate, _parse_limit, ok
from novadrop.web.state import AppState, get_state

log = logging.getLogger("novadrop.admin_api")

CHARGE_ID_RE = re.compile(r"[A-Za-z0-9_:.=-]{4,128}")


async def _safe_dm(state: AppState, user_id: int, text: str) -> bool:
    """Post-commit player notification: Telegram outages never roll back an operator decision."""
    if state.bot is None:
        return False
    try:
        async with asyncio.timeout(6.0):
            await state.bot.send_message(
                user_id,
                text,
                parse_mode=ParseMode.HTML,
                link_preview_is_disabled=True,
            )
        return True
    except (TelegramAPIError, TimeoutError) as exc:
        log.info("admin dm skipped user=%s: %s", user_id, exc.__class__.__name__)
        return False


def _fmt(sparks: int) -> str:
    from novadrop.bot.handlers import fmt_stars

    return fmt_stars(sparks)


async def admin_overview(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate_admin(request)
    async with state.session_factory() as session:
        data = await admin_ops.overview(session, state.settings)
        preview = await payouts.list_pending_payouts(session, limit=8)
    return ok(
        {
            "overview": data,
            "pending_preview": preview,
            "operator_id": auth.user_id,
            "bot": {"enabled": state.bot is not None, "username": state.bot_username},
        }
    )


async def admin_payouts(request: web.Request) -> web.Response:
    state = get_state(request.app)
    await authenticate_admin(request)
    status = request.query.get("status", "pending")
    limit = _parse_limit(request.query.get("limit"), default=25)
    async with state.session_factory() as session:
        items = await payouts.list_payouts_admin(session, status=status, limit=limit)
        count, total = await payouts.pending_payout_totals(session)
    return ok({"status": status, "items": items, "pending_totals": {"count": count, "amount_sparks": total}})


async def admin_payout_review(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate_admin(request)
    body = await read_json_object(request, allow_empty=False)
    approve = admin_ops.strict_bool(body.get("approve"), field="approve")
    tx_ref = admin_ops.clean_text(body.get("tx_ref"), field="tx_ref", max_len=128)
    note = admin_ops.clean_text(body.get("note"), field="note", max_len=240)
    raw_id = body.get("payout_id")
    executed: list[dict[str, Any]] = []

    async def handler(session: AsyncSession) -> dict[str, Any]:
        pid = await payouts.resolve_payout_id(session, raw_id)
        result = await payouts.review_payout(
            session,
            admin_id=auth.user_id,
            payout_id=pid,
            approve=approve,
            tx_ref=tx_ref,
            note=note,
        )
        executed.append(result)
        return result

    resp = await _mutate(
        request,
        auth,
        scope="admin.payouts.review",
        payload=body,
        handler=handler,
        allow_blocked=True,
    )
    if executed:
        from novadrop.bot.handlers import esc

        item = executed[0]
        p = item["payout"]
        if p["status"] == "approved":
            text = (
                f"Выплата <code>{p['id'][:10]}</code> подтверждена: <b>{_fmt(p['net_sparks'])}</b>.\n"
                f"Референс: <code>{esc(p['tx_ref'] or '')}</code>"
            )
        else:
            text = f"Заявка <code>{p['id'][:10]}</code> отклонена — {_fmt(p['amount_sparks'])} возвращены на баланс."
            if p["review_note"]:
                text += f"\nПричина: {esc(p['review_note'])}"
        await _safe_dm(state, int(item["user_id"]), text)
    return resp


async def admin_user_lookup(request: web.Request) -> web.Response:
    state = get_state(request.app)
    await authenticate_admin(request)
    tg_id = admin_ops.parse_tg_id(request.query.get("tg_id"))
    async with state.session_factory() as session:
        card = await admin_ops.user_card(session, state.settings, tg_id)
    return ok(card)


async def admin_user_grant(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate_admin(request)
    body = await read_json_object(request, allow_empty=False)
    executed: list[dict[str, Any]] = []

    async def handler(session: AsyncSession) -> dict[str, Any]:
        result = await admin_ops.grant_sparks(
            session,
            actor_id=auth.user_id,
            raw_tg_id=body.get("tg_id"),
            raw_amount_sparks=body.get("amount_sparks"),
            note=body.get("note", ""),
        )
        executed.append(result)
        return result

    resp = await _mutate(
        request,
        auth,
        scope="admin.users.grant",
        payload=body,
        handler=handler,
        allow_blocked=True,
    )
    if executed:
        item = executed[0]
        await _safe_dm(
            state,
            int(item["user_id"]),
            f"Оператор начислил <b>{_fmt(item['amount_sparks'])}</b> на баланс NOVADROP.\n"
            f"Баланс: <b>{_fmt(item['wallet']['balance_sparks'])}</b>.",
        )
    return resp


async def admin_user_block(request: web.Request) -> web.Response:
    state = get_state(request.app)
    auth = await authenticate_admin(request)
    body = await read_json_object(request, allow_empty=False)
    executed: list[dict[str, Any]] = []

    async def handler(session: AsyncSession) -> dict[str, Any]:
        result = await admin_ops.set_user_block(
            session,
            state.settings,
            actor_id=auth.user_id,
            raw_tg_id=body.get("tg_id"),
            blocked=body.get("is_blocked"),
            reason=body.get("reason", ""),
        )
        executed.append(result)
        return result

    resp = await _mutate(
        request,
        auth,
        scope="admin.users.block",
        payload=body,
        handler=handler,
        allow_blocked=True,
    )
    if executed:
        from novadrop.bot.handlers import esc

        u = executed[0]["user"]
        if u["is_blocked"]:
            text = f"Аккаунт NOVADROP ограничен оператором: {esc(u['block_reason'])}"
        else:
            text = "Ограничение аккаунта NOVADROP снято — игры и бонусы снова доступны."
        await _safe_dm(state, int(u["tg_id"]), text)
    return resp


async def admin_promos(request: web.Request) -> web.Response:
    state = get_state(request.app)
    await authenticate_admin(request)
    limit = _parse_limit(request.query.get("limit"), default=30)
    async with state.session_factory() as session:
        items = await admin_ops.list_promos(session, limit=limit)
    return ok({"items": items, "bot_username": state.bot_username})


async def admin_promo_create(request: web.Request) -> web.Response:
    auth = await authenticate_admin(request)
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await admin_ops.create_promo(
            session,
            actor_id=auth.user_id,
            raw_code=body.get("code"),
            raw_reward_sparks=body.get("reward_sparks"),
            raw_max_uses=body.get("max_uses"),
            raw_min_wagered_sparks=body.get("min_wagered_sparks", 0),
            raw_expires_in_hours=body.get("expires_in_hours"),
        )

    return await _mutate(
        request,
        auth,
        scope="admin.promos.create",
        payload=body,
        handler=handler,
        allow_blocked=True,
    )


async def admin_promo_active(request: web.Request) -> web.Response:
    auth = await authenticate_admin(request)
    body = await read_json_object(request, allow_empty=False)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await admin_ops.set_promo_active(
            session,
            actor_id=auth.user_id,
            raw_code=body.get("code"),
            active=body.get("is_active"),
        )

    return await _mutate(
        request,
        auth,
        scope="admin.promos.active",
        payload=body,
        handler=handler,
        allow_blocked=True,
    )


async def admin_seed_rotate(request: web.Request) -> web.Response:
    auth = await authenticate_admin(request)
    body = await read_json_object(request)

    async def handler(session: AsyncSession) -> dict[str, Any]:
        return await admin_ops.rotate_seed(session, actor_id=auth.user_id)

    return await _mutate(
        request,
        auth,
        scope="admin.seed.rotate",
        payload=body,
        handler=handler,
        allow_blocked=True,
    )


async def admin_star_refund(request: web.Request) -> web.Response:
    """Calls Bot API refundStarPayment outside the DB write lock; ledger reversal arrives via refunded_payment."""
    state = get_state(request.app)
    auth = await authenticate_admin(request)
    body = await read_json_object(request, allow_empty=False)
    if state.bot is None or not state.settings.bot_enabled:
        raise bot_unavailable()
    raw_charge = body.get("charge_id")
    if not isinstance(raw_charge, str) or not CHARGE_ID_RE.fullmatch(raw_charge.strip()):
        raise bad_request("BAD_CHARGE_ID", "telegram_payment_charge_id: 4–128 символов без пробелов.")
    charge_id = raw_charge.strip()
    async with state.session_factory() as session:
        payment = await payments.find_refundable_charge(session, charge_id)
        if payment is None:
            raise not_found(
                "REFUNDABLE_CHARGE_NOT_FOUND",
                "Активный платёж с таким charge_id не найден (не существует или уже возвращён).",
            )
        user_id = payment.user_id
        stars = payment.stars
        pack_id = payment.pack_id

    try:
        async with asyncio.timeout(12.0):
            accepted = await state.bot.refund_star_payment(
                user_id=user_id,
                telegram_payment_charge_id=charge_id,
            )
    except TelegramAPIError as exc:
        raise conflict("REFUND_API_ERROR", f"Bot API отклонил возврат: {exc.message[:180]}") from exc
    except TimeoutError as exc:
        raise DomainError(
            "REFUND_TIMEOUT",
            "Bot API не ответил за 12 с — проверь платёж перед повторной отправкой.",
            status=504,
        ) from exc
    if not accepted:
        raise conflict("REFUND_API_ERROR", "Bot API вернул ok=false для refundStarPayment.")

    now = utcnow()
    async with state.session_factory.begin() as session:
        session.add(
            AuditLog(
                actor_id=auth.user_id,
                action="stars_refund_requested",
                target_type="star_payment",
                target_id=charge_id,
                details_json=json.dumps({"user_id": user_id, "stars": stars, "pack_id": pack_id}),
                created_at=now,
            )
        )
        # Payment may already be reversed if Telegram delivered refunded_payment inline with the API call.
        current = await session.get(StarPayment, charge_id)
        current_status = current.status if current is not None else "unknown"
    return ok(
        {
            "requested": True,
            "charge_id": charge_id,
            "user_id": user_id,
            "stars": stars,
            "payment_status": current_status,
            "recorded_at": to_iso(now),
            "note": "Списание баланса/удержание применяется автоматически по апдейту refunded_payment.",
        }
    )


async def admin_audit(request: web.Request) -> web.Response:
    state = get_state(request.app)
    await authenticate_admin(request)
    limit = _parse_limit(request.query.get("limit"), default=30)
    target_id = request.query.get("target_id", "").strip()[:96]
    if target_id and not re.fullmatch(r"[A-Za-z0-9_.:-]{1,96}", target_id):
        raise bad_request("BAD_TARGET_ID", "target_id: недопустимые символы.")
    async with state.session_factory() as session:
        items = await admin_ops.recent_audit(session, limit=limit, target_id=target_id or None)
    return ok({"items": items, "target_id": target_id})


def register_admin_routes(app: web.Application) -> None:
    app.router.add_get("/api/admin/overview", admin_overview)
    app.router.add_get("/api/admin/payouts", admin_payouts)
    app.router.add_post("/api/admin/payouts/review", admin_payout_review)
    app.router.add_get("/api/admin/users", admin_user_lookup)
    app.router.add_post("/api/admin/users/grant", admin_user_grant)
    app.router.add_post("/api/admin/users/block", admin_user_block)
    app.router.add_get("/api/admin/promos", admin_promos)
    app.router.add_post("/api/admin/promos/create", admin_promo_create)
    app.router.add_post("/api/admin/promos/active", admin_promo_active)
    app.router.add_post("/api/admin/seed/rotate", admin_seed_rotate)
    app.router.add_post("/api/admin/stars/refund", admin_star_refund)
    app.router.add_get("/api/admin/audit", admin_audit)
