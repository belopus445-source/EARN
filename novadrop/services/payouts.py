"""Payout lifecycle: balance hold -> operator review -> approve (tx ref) or reject/cancel (release).

Bot API XTR cannot push Stars to arbitrary users; external settlement (TON / manual) records
its transaction reference here, while Stars top-up reversals use Bot.refund_star_payment.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop import economy
from novadrop.catalog import (
    MAX_PAYOUT_SPARKS,
    MIN_PAYOUT_SPARKS,
    PAYOUT_COOLDOWN_SEC,
    PAYOUT_DAILY_USER_CAP_SPARKS,
    PAYOUT_FEE_BPS,
    PAYOUT_METHODS,
    PAYOUT_MIN_FEE_SPARKS,
    payout_quote,
)
from novadrop.config import Settings
from novadrop.errors import bad_request, conflict, not_found
from novadrop.models import AuditLog, PayoutRequest, User
from novadrop.security import validate_destination
from novadrop.services.games import parse_strict_int
from novadrop.services.progression import valid_tx_ref
from novadrop.services.users import ensure_playable, lock_user
from novadrop.timeutil import ensure_utc, local_day, to_iso, utcnow


def serialize_payout(payout: PayoutRequest) -> dict[str, Any]:
    return {
        "id": payout.id,
        "amount_sparks": payout.amount_sparks,
        "fee_sparks": payout.fee_sparks,
        "net_sparks": payout.net_sparks,
        "method": payout.method,
        "destination": payout.destination,
        "status": payout.status,
        "created_at": to_iso(payout.created_at),
        "reviewed_at": to_iso(payout.reviewed_at),
        "review_note": payout.review_note,
        "tx_ref": payout.tx_ref,
    }


def payout_rules(user: User, settings: Settings) -> dict[str, Any]:
    now = utcnow()
    today = local_day(now, settings.timezone())
    used_today = user.payout_day_sparks if user.payout_day == today else 0
    cooldown_left = 0
    if user.last_payout_at is not None:
        elapsed = (now - ensure_utc(user.last_payout_at)).total_seconds()
        cooldown_left = max(0, int(PAYOUT_COOLDOWN_SEC - elapsed) + (1 if elapsed < PAYOUT_COOLDOWN_SEC else 0))
    return {
        "min_sparks": MIN_PAYOUT_SPARKS,
        "max_sparks": MAX_PAYOUT_SPARKS,
        "fee_bps": PAYOUT_FEE_BPS,
        "min_fee_sparks": PAYOUT_MIN_FEE_SPARKS,
        "daily_cap_sparks": PAYOUT_DAILY_USER_CAP_SPARKS,
        "daily_used_sparks": used_today,
        "daily_remaining_sparks": max(0, PAYOUT_DAILY_USER_CAP_SPARKS - used_today),
        "cooldown_sec": cooldown_left,
        "methods": list(PAYOUT_METHODS),
        "eligible": (
            not user.is_blocked
            and user.debt_sparks == 0
            and user.wager_remaining_sparks == 0
            and cooldown_left == 0
        ),
        "blockers": {
            "wager_remaining_sparks": user.wager_remaining_sparks,
            "debt_sparks": user.debt_sparks,
            "cooldown_sec": cooldown_left,
        },
    }


async def request_payout(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    amount_sparks: Any,
    method: Any,
    destination: Any,
) -> dict[str, Any]:
    amount = parse_strict_int(
        amount_sparks,
        field="amount_sparks",
        lo=MIN_PAYOUT_SPARKS,
        hi=MAX_PAYOUT_SPARKS,
    )
    if not isinstance(method, str) or method not in PAYOUT_METHODS:
        raise bad_request("BAD_PAYOUT_METHOD", "method: ton или manual.", methods=list(PAYOUT_METHODS))
    target = validate_destination(method, destination)

    user = await lock_user(session, user_id)
    ensure_playable(user)
    now = utcnow()
    today = local_day(now, settings.timezone())

    pending_id = await session.scalar(
        select(PayoutRequest.id).where(
            PayoutRequest.user_id == user_id,
            PayoutRequest.status == "pending",
        )
    )
    if pending_id is not None:
        raise conflict(
            "PAYOUT_ALREADY_PENDING",
            "У тебя уже есть заявка на проверке — дождись решения или отмени её.",
            payout_id=pending_id,
        )
    if user.last_payout_at is not None:
        elapsed = (now - ensure_utc(user.last_payout_at)).total_seconds()
        if elapsed < PAYOUT_COOLDOWN_SEC:
            raise conflict(
                "PAYOUT_COOLDOWN",
                "Пауза между заявками на выплату.",
                retry_after_sec=max(1, int(PAYOUT_COOLDOWN_SEC - elapsed) + 1),
            )
    used_today = user.payout_day_sparks if user.payout_day == today else 0
    if used_today + amount > PAYOUT_DAILY_USER_CAP_SPARKS:
        raise conflict(
            "PAYOUT_DAILY_CAP",
            "Превышен дневной лимит заявок на выплату.",
            daily_remaining_sparks=max(0, PAYOUT_DAILY_USER_CAP_SPARKS - used_today),
        )

    fee, net = payout_quote(amount)
    payout_id = uuid.uuid4().hex
    snap = await economy.hold_for_payout(
        session,
        user_id,
        amount=amount,
        idem=f"payout:hold:{payout_id}",
        payout_id=payout_id,
    )
    user.last_payout_at = now
    user.payout_day = today
    user.payout_day_sparks = used_today + amount
    user.updated_at = now
    payout = PayoutRequest(
        id=payout_id,
        user_id=user_id,
        amount_sparks=amount,
        fee_sparks=fee,
        net_sparks=net,
        method=method,
        destination=target,
        status="pending",
        created_at=now,
        updated_at=now,
    )
    session.add(payout)
    session.add(
        AuditLog(
            actor_id=user_id,
            action="payout_requested",
            target_type="payout",
            target_id=payout_id,
            details_json=json.dumps({"amount_sparks": amount, "net_sparks": net, "method": method}),
            created_at=now,
        )
    )
    await session.flush()
    return {
        "payout": serialize_payout(payout),
        "wallet": snap.to_dict(),
        "rules": payout_rules(user, settings),
    }


async def cancel_payout(
    session: AsyncSession,
    *,
    user_id: int,
    payout_id: Any,
) -> dict[str, Any]:
    if not isinstance(payout_id, str) or len(payout_id) != 32:
        raise bad_request("BAD_PAYOUT_ID", "Некорректный id заявки.")
    await lock_user(session, user_id)
    payout = await session.scalar(
        select(PayoutRequest)
        .where(PayoutRequest.id == payout_id, PayoutRequest.user_id == user_id)
        .with_for_update()
    )
    if payout is None:
        raise not_found("PAYOUT_NOT_FOUND", "Заявка не найдена.")
    if payout.status == "cancelled":
        snap = await economy.wallet_snapshot(session, user_id)
        return {"payout": serialize_payout(payout), "wallet": snap.to_dict(), "already_cancelled": True}
    if payout.status != "pending":
        raise conflict("PAYOUT_NOT_CANCELLABLE", "Заявка уже обработана оператором.", status=payout.status)
    now = utcnow()
    snap = await economy.release_or_burn_hold(
        session,
        user_id,
        amount=payout.amount_sparks,
        approve=False,
        payout_id=payout.id,
    )
    payout.status = "cancelled"
    payout.reviewed_at = now
    payout.review_note = "Отменено пользователем"
    payout.updated_at = now
    await session.flush()
    return {"payout": serialize_payout(payout), "wallet": snap.to_dict()}


async def list_user_payouts(
    session: AsyncSession,
    user_id: int,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(PayoutRequest)
            .where(PayoutRequest.user_id == user_id)
            .order_by(PayoutRequest.created_at.desc())
            .limit(max(1, min(50, limit)))
        )
    ).all()
    return [serialize_payout(row) for row in rows]


ADMIN_PAYOUT_STATUSES = ("pending", "approved", "rejected", "cancelled", "all")


def _admin_payout_payload(
    payout: PayoutRequest,
    username: str | None,
    first_name: str | None,
    debt: int,
    balance: int,
    locked: int,
    wager_left: int,
    blocked: bool,
) -> dict[str, Any]:
    return {
        **serialize_payout(payout),
        "user_id": payout.user_id,
        "user_label": f"{first_name or ''} @{username}".strip() if username else (first_name or str(payout.user_id)),
        "user_debt_sparks": int(debt),
        "user_balance_sparks": int(balance),
        "user_locked_sparks": int(locked),
        "user_wager_remaining_sparks": int(wager_left),
        "user_is_blocked": bool(blocked),
    }


async def list_payouts_admin(
    session: AsyncSession,
    *,
    status: str = "pending",
    limit: int = 25,
) -> list[dict[str, Any]]:
    if status not in ADMIN_PAYOUT_STATUSES:
        raise bad_request("BAD_PAYOUT_STATUS", "status: pending, approved, rejected, cancelled или all.")
    stmt = (
        select(
            PayoutRequest,
            User.username,
            User.first_name,
            User.debt_sparks,
            User.balance_sparks,
            User.locked_sparks,
            User.wager_remaining_sparks,
            User.is_blocked,
        )
        .join(User, User.tg_id == PayoutRequest.user_id)
        .limit(max(1, min(50, limit)))
    )
    if status == "pending":
        stmt = stmt.where(PayoutRequest.status == "pending").order_by(PayoutRequest.created_at.asc())
    elif status == "all":
        stmt = stmt.order_by(PayoutRequest.created_at.desc())
    else:
        stmt = stmt.where(PayoutRequest.status == status).order_by(PayoutRequest.created_at.desc())
    rows = (await session.execute(stmt)).all()
    return [_admin_payout_payload(*row) for row in rows]


async def list_pending_payouts(session: AsyncSession, *, limit: int = 15) -> list[dict[str, Any]]:
    return await list_payouts_admin(session, status="pending", limit=limit)


async def resolve_payout_id(session: AsyncSession, token: Any) -> str:
    if not isinstance(token, str):
        raise bad_request("BAD_PAYOUT_ID", "ID заявки: 6–32 hex-символа.")
    clean = token.strip()
    if re.fullmatch(r"[0-9a-fA-F]{32}", clean):
        pid = clean.lower()
        if await session.get(PayoutRequest, pid) is None:
            raise not_found("PAYOUT_NOT_FOUND", "Заявка не найдена.")
        return pid
    if not re.fullmatch(r"[0-9a-fA-F]{6,31}", clean):
        raise bad_request("BAD_PAYOUT_ID", "ID заявки: 6–32 hex-символа.")
    matches = (
        await session.scalars(
            select(PayoutRequest.id).where(PayoutRequest.id.like(f"{clean.lower()}%")).limit(3)
        )
    ).all()
    if len(matches) == 0:
        raise not_found("PAYOUT_NOT_FOUND", "Заявка с таким префиксом не найдена.")
    if len(matches) != 1:
        raise conflict("AMBIGUOUS_PAYOUT_ID", f"Префикс {clean} совпал с {len(matches)} заявками — укажи точнее.")
    return matches[0]


async def review_payout(
    session: AsyncSession,
    *,
    admin_id: int,
    payout_id: str,
    approve: bool,
    tx_ref: str = "",
    note: str = "",
) -> dict[str, Any]:
    payout = await session.get(PayoutRequest, payout_id, with_for_update=True)
    if payout is None:
        raise not_found("PAYOUT_NOT_FOUND", "Заявка не найдена.")
    if payout.status != "pending":
        raise conflict("PAYOUT_ALREADY_REVIEWED", "Заявка уже закрыта.", status=payout.status)
    user = await lock_user(session, payout.user_id)
    clean_tx = tx_ref.strip()[:128]
    clean_note = note.strip()[:240]
    if approve:
        if not valid_tx_ref(clean_tx):
            raise bad_request("TX_REF_REQUIRED", "Для подтверждения нужен tx hash / референс перевода.")
        if user.debt_sparks > 0:
            raise conflict(
                "DEBT_ACTIVE",
                "У пользователя удержание после возврата Stars — сначала отклони заявку для возврата hold.",
                debt_sparks=user.debt_sparks,
            )
    now = utcnow()
    snap = await economy.release_or_burn_hold(
        session,
        user.tg_id,
        amount=payout.amount_sparks,
        approve=approve,
        payout_id=payout.id,
    )
    payout.status = "approved" if approve else "rejected"
    payout.reviewed_by = admin_id
    payout.reviewed_at = now
    payout.tx_ref = clean_tx if approve else ""
    payout.review_note = clean_note or ("Выплачено" if approve else "Отклонено оператором")
    payout.updated_at = now
    session.add(
        AuditLog(
            actor_id=admin_id,
            action="payout_approve" if approve else "payout_reject",
            target_type="payout",
            target_id=payout.id,
            details_json=json.dumps(
                {"user_id": user.tg_id, "amount_sparks": payout.amount_sparks, "tx_ref": payout.tx_ref}
            ),
            created_at=now,
        )
    )
    await session.flush()
    return {
        "payout": serialize_payout(payout),
        "user_id": user.tg_id,
        "wallet": snap.to_dict(),
    }


async def pending_payout_totals(session: AsyncSession) -> tuple[int, int]:
    row = (
        await session.execute(
            select(func.count(PayoutRequest.id), func.coalesce(func.sum(PayoutRequest.amount_sparks), 0)).where(
                PayoutRequest.status == "pending"
            )
        )
    ).one()
    return int(row[0]), int(row[1])
