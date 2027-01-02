"""Shared operator operations for the Mini App admin panel and aiogram admin commands.

All functions are flush-only: transaction boundaries and request idempotency live at the caller.
Privilege checks are env-driven (`settings.admin_ids`) and enforced again at every HTTP route.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop import economy
from novadrop.config import Settings
from novadrop.errors import bad_request, conflict, not_found
from novadrop.models import AuditLog, GameRound, PromoCode, StarPayment, User
from novadrop.security import normalize_promo_code
from novadrop.services import payments, payouts, progression, seeds
from novadrop.services.games import parse_strict_int
from novadrop.timeutil import ensure_utc, to_iso, utcnow

MIN_GRANT_SPARKS = 100
MAX_GRANT_SPARKS = 1_000_000
PROMO_STATUSES = ("active", "paused", "exhausted", "expired")


def parse_tg_id(raw: Any, *, field: str = "tg_id") -> int:
    if isinstance(raw, bool):
        raise bad_request("BAD_TG_ID", f"{field}: числовой Telegram ID пользователя.")
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, str) and raw.strip().isdigit():
        value = int(raw.strip())
    else:
        raise bad_request("BAD_TG_ID", f"{field}: числовой Telegram ID пользователя.")
    if not 1 <= value <= 2**63 - 1:
        raise bad_request("BAD_TG_ID", f"{field}: вне диапазона Telegram ID.")
    return value


def strict_bool(raw: Any, *, field: str) -> bool:
    if type(raw) is not bool:
        raise bad_request("BAD_BOOLEAN", f"{field}: ожидается true или false.")
    return raw


def clean_text(raw: Any, *, field: str, max_len: int, default: str = "") -> str:
    if raw is None:
        return default
    if not isinstance(raw, str):
        raise bad_request("BAD_TEXT", f"{field}: ожидается строка.")
    return raw.strip()[:max_len]


async def _lock_existing_user(session: AsyncSession, raw_tg_id: Any) -> User:
    tg_id = parse_tg_id(raw_tg_id)
    user = await session.get(User, tg_id, with_for_update=True)
    if user is None:
        raise not_found(
            "USER_NOT_FOUND",
            "Игрок с таким ID ещё не запускал бота или Mini App — попроси нажать /start.",
        )
    return user


def serialize_operator_user(settings: Settings, user: User) -> dict[str, Any]:
    return {
        "tg_id": user.tg_id,
        "display_name": user.display_name,
        "username": user.username,
        "first_name": user.first_name,
        "language_code": user.language_code,
        "is_premium": user.is_premium,
        "is_admin": user.tg_id in settings.admin_ids,
        "is_blocked": user.is_blocked,
        "block_reason": user.block_reason if user.is_blocked else "",
        "wallet": {
            "balance_sparks": user.balance_sparks,
            "locked_sparks": user.locked_sparks,
            "wager_remaining_sparks": user.wager_remaining_sparks,
            "debt_sparks": user.debt_sparks,
        },
        "stats": {
            "total_wagered_sparks": user.total_wagered_sparks,
            "total_won_sparks": user.total_won_sparks,
            "total_deposited_sparks": user.total_deposited_sparks,
            "total_withdrawn_sparks": user.total_withdrawn_sparks,
            "net_game_sparks": user.total_won_sparks - user.total_wagered_sparks,
            "rounds_settled": user.rounds_settled,
            "best_win_sparks": user.best_win_sparks,
            "best_mult_bps": user.best_mult_bps,
        },
        "referral": {
            "referrer_id": user.referrer_id,
            "activated_at": to_iso(user.referral_activated_at),
            "count": user.referrals_count,
            "activated": user.referrals_activated,
            "earned_sparks": user.referral_earned_sparks,
        },
        "daily_streak": user.daily_streak,
        "daily_best_streak": user.daily_best_streak,
        "client_seed": user.client_seed,
        "nonce": user.nonce,
        "created_at": to_iso(user.created_at),
        "last_seen_at": to_iso(user.last_seen_at),
    }


async def overview(session: AsyncSession, settings: Settings) -> dict[str, Any]:
    now = utcnow()
    users_total = int(await session.scalar(select(func.count(User.tg_id))) or 0)
    active_24h = int(
        await session.scalar(
            select(func.count(User.tg_id)).where(User.last_seen_at >= now - timedelta(hours=24))
        )
        or 0
    )
    blocked_count = int(
        await session.scalar(select(func.count(User.tg_id)).where(User.is_blocked.is_(True))) or 0
    )
    row = (
        await session.execute(
            select(
                func.coalesce(func.sum(User.balance_sparks), 0),
                func.coalesce(func.sum(User.locked_sparks), 0),
                func.coalesce(func.sum(User.total_wagered_sparks), 0),
                func.coalesce(func.sum(User.total_won_sparks), 0),
                func.coalesce(func.sum(User.total_deposited_sparks), 0),
                func.coalesce(func.sum(User.total_withdrawn_sparks), 0),
                func.coalesce(func.sum(User.debt_sparks), 0),
            )
        )
    ).one()
    balance, locked, wagered, won, deposited, withdrawn, debt = (int(x) for x in row)
    pending_count, pending_sum = await payouts.pending_payout_totals(session)
    stars_credited = int(
        await session.scalar(
            select(func.coalesce(func.sum(StarPayment.stars), 0)).where(StarPayment.status == "credited")
        )
        or 0
    )
    stars_refunded = int(
        await session.scalar(
            select(func.coalesce(func.sum(StarPayment.stars), 0)).where(StarPayment.status != "credited")
        )
        or 0
    )
    active_mines = int(
        await session.scalar(
            select(func.count(GameRound.id)).where(
                GameRound.game == "mines", GameRound.status == "active"
            )
        )
        or 0
    )
    active_seed = await seeds.get_active_seed(session)
    return {
        "server_time": to_iso(now),
        "users_total": users_total,
        "active_24h": active_24h,
        "blocked_count": blocked_count,
        "balance_sparks": balance,
        "locked_sparks": locked,
        "liabilities_sparks": balance + locked,
        "debt_sparks": debt,
        "wagered_sparks": wagered,
        "won_sparks": won,
        "ggr_sparks": wagered - won,
        "deposited_sparks": deposited,
        "withdrawn_sparks": withdrawn,
        "net_cash_sparks": deposited - withdrawn - balance - locked,
        "pending_payouts_count": pending_count,
        "pending_payouts_sparks": pending_sum,
        "stars_credited_xtr": stars_credited,
        "stars_refunded_xtr": stars_refunded,
        "active_mines_count": active_mines,
        "active_seed": {
            "seed_id": active_seed.id,
            "public_hash": active_seed.public_hash,
            "created_at": to_iso(active_seed.created_at),
        },
        "mines_round_ttl_sec": settings.mines_round_ttl_sec,
        "grant_limits_sparks": {"min": MIN_GRANT_SPARKS, "max": MAX_GRANT_SPARKS},
    }


async def user_card(session: AsyncSession, settings: Settings, raw_tg_id: Any) -> dict[str, Any]:
    user = await _lock_existing_user(session, raw_tg_id)
    recent_payouts = await payouts.list_user_payouts(session, user.tg_id, limit=6)
    pays = (
        await session.scalars(
            select(StarPayment)
            .where(StarPayment.user_id == user.tg_id)
            .order_by(StarPayment.created_at.desc())
            .limit(6)
        )
    ).all()
    return {
        "user": serialize_operator_user(settings, user),
        "payouts": recent_payouts,
        "star_payments": [payments.serialize_payment(p) for p in pays],
    }


async def grant_sparks(
    session: AsyncSession,
    *,
    actor_id: int,
    raw_tg_id: Any,
    raw_amount_sparks: Any,
    note: Any = "",
) -> dict[str, Any]:
    amount = parse_strict_int(
        raw_amount_sparks,
        field="amount_sparks",
        lo=MIN_GRANT_SPARKS,
        hi=MAX_GRANT_SPARKS,
    )
    clean_note = clean_text(note, field="note", max_len=200)
    target = await _lock_existing_user(session, raw_tg_id)
    op_id = uuid.uuid4().hex[:16]
    snap = await economy.credit(
        session,
        target.tg_id,
        amount=amount,
        kind="admin_grant",
        idem=f"grant:{target.tg_id}:{op_id}",
        wager_req=0,
        ref_type="admin",
        ref_id=str(actor_id),
        meta={"note": clean_note, "op_id": op_id},
    )
    session.add(
        AuditLog(
            actor_id=actor_id,
            action="admin_grant",
            target_type="user",
            target_id=str(target.tg_id),
            details_json=json.dumps({"amount_sparks": amount, "note": clean_note, "op_id": op_id}),
            created_at=utcnow(),
        )
    )
    await session.flush()
    return {"user_id": target.tg_id, "amount_sparks": amount, "wallet": snap.to_dict()}


async def set_user_block(
    session: AsyncSession,
    settings: Settings,
    *,
    actor_id: int,
    raw_tg_id: Any,
    blocked: Any,
    reason: Any = "",
) -> dict[str, Any]:
    flag = strict_bool(blocked, field="is_blocked")
    clean_reason = clean_text(reason, field="reason", max_len=240) or "Ограничение оператора"
    target = await _lock_existing_user(session, raw_tg_id)
    if flag and target.tg_id in settings.admin_ids:
        raise conflict("CANNOT_BLOCK_ADMIN", "Администратора заблокировать нельзя.")
    target.is_blocked = flag
    target.block_reason = clean_reason if flag else ""
    target.updated_at = utcnow()
    session.add(
        AuditLog(
            actor_id=actor_id,
            action="user_block" if flag else "user_unblock",
            target_type="user",
            target_id=str(target.tg_id),
            details_json=json.dumps({"reason": target.block_reason}),
            created_at=utcnow(),
        )
    )
    await session.flush()
    return {"user": serialize_operator_user(settings, target)}


def serialize_promo(promo: PromoCode, *, now: datetime | None = None) -> dict[str, Any]:
    ts = ensure_utc(now) if now is not None else utcnow()
    expires = ensure_utc(promo.expires_at) if promo.expires_at is not None else None
    if expires is not None and expires <= ts:
        status = "expired"
    elif promo.used_count >= promo.max_uses:
        status = "exhausted"
    elif not promo.is_active:
        status = "paused"
    else:
        status = "active"
    return {
        "code": promo.code,
        "reward_sparks": promo.reward_sparks,
        "max_uses": promo.max_uses,
        "used_count": promo.used_count,
        "min_wagered_sparks": promo.min_wagered_sparks,
        "is_active": promo.is_active,
        "status": status,
        "expires_at": to_iso(promo.expires_at),
        "created_by": promo.created_by,
        "created_at": to_iso(promo.created_at),
        "start_param": f"promo_{promo.code}",
    }


async def create_promo(
    session: AsyncSession,
    *,
    actor_id: int,
    raw_code: Any,
    raw_reward_sparks: Any,
    raw_max_uses: Any,
    raw_min_wagered_sparks: Any = 0,
    raw_expires_in_hours: Any = None,
) -> dict[str, Any]:
    min_wager = 0 if raw_min_wagered_sparks is None else raw_min_wagered_sparks
    hours = None if raw_expires_in_hours in (None, "", 0) else raw_expires_in_hours
    if hours is not None and isinstance(hours, bool):
        raise bad_request("BAD_NUMBER", "expires_in_hours: целое число 1..2160 или пусто.")
    promo = await progression.create_promo(
        session,
        actor_id=actor_id,
        raw_code=raw_code,
        reward_sparks=raw_reward_sparks,
        max_uses=raw_max_uses,
        min_wagered_sparks=min_wager,
        expires_in_hours=hours,
    )
    session.add(
        AuditLog(
            actor_id=actor_id,
            action="promo_create",
            target_type="promo",
            target_id=promo.code,
            details_json=json.dumps(
                {
                    "reward_sparks": promo.reward_sparks,
                    "max_uses": promo.max_uses,
                    "min_wagered_sparks": promo.min_wagered_sparks,
                    "expires_at": to_iso(promo.expires_at),
                }
            ),
            created_at=utcnow(),
        )
    )
    await session.flush()
    return {"promo": serialize_promo(promo)}


async def list_promos(session: AsyncSession, *, limit: int = 30) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(PromoCode)
            .order_by(PromoCode.created_at.desc(), PromoCode.code.asc())
            .limit(max(1, min(50, limit)))
        )
    ).all()
    now = utcnow()
    return [serialize_promo(row, now=now) for row in rows]


async def set_promo_active(
    session: AsyncSession,
    *,
    actor_id: int,
    raw_code: Any,
    active: Any,
) -> dict[str, Any]:
    code = normalize_promo_code(raw_code)
    flag = strict_bool(active, field="is_active")
    promo = await session.get(PromoCode, code, with_for_update=True)
    if promo is None:
        raise not_found("PROMO_NOT_FOUND", "Промокод не найден.")
    promo.is_active = flag
    session.add(
        AuditLog(
            actor_id=actor_id,
            action="promo_toggle",
            target_type="promo",
            target_id=code,
            details_json=json.dumps({"is_active": flag}),
            created_at=utcnow(),
        )
    )
    await session.flush()
    return {"promo": serialize_promo(promo)}


async def rotate_seed(session: AsyncSession, *, actor_id: int) -> dict[str, Any]:
    result = await seeds.rotate_seed(session, actor_id=actor_id)
    active_mines = int(
        await session.scalar(
            select(func.count(GameRound.id)).where(
                GameRound.game == "mines", GameRound.status == "active"
            )
        )
        or 0
    )
    return {**result, "active_mines_count": active_mines}


async def recent_audit(
    session: AsyncSession,
    *,
    limit: int = 30,
    target_id: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(max(1, min(100, limit)))
    if target_id:
        stmt = stmt.where(AuditLog.target_id == target_id[:96])
    rows = (await session.scalars(stmt)).all()
    items: list[dict[str, Any]] = []
    for row in rows:
        try:
            details = json.loads(row.details_json or "{}")
            if not isinstance(details, dict):
                details = {"value": str(details)[:200]}
        except (TypeError, ValueError):
            details = {}
        items.append(
            {
                "id": row.id,
                "actor_id": row.actor_id,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "details": details,
                "created_at": to_iso(row.created_at),
            }
        )
    return items
