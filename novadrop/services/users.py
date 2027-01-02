"""User lifecycle, referral binding/activation, daily counters and client seed management."""

from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop import economy
from novadrop.catalog import (
    BONUS_WAGER_MULT_BPS,
    REF_ACTIVATION_BONUS_SPARKS,
    REF_ACTIVATION_WAGER_SPARKS,
)
from novadrop.errors import conflict, forbidden
from novadrop.models import AuditLog, GameRound, User
from novadrop.security import validate_client_seed
from novadrop.timeutil import local_day, utcnow

REF_START_RE = re.compile(r"ref_(\d{1,19})(?:_[A-Za-z0-9_-]{1,24})?")
REF_BIND_WINDOW = timedelta(days=7)


def parse_ref_id(start_param: str) -> int | None:
    if not start_param:
        return None
    match = REF_START_RE.fullmatch(start_param.strip())
    if not match:
        return None
    value = int(match.group(1))
    return value if 1 <= value <= 2**63 - 1 else None


def extract_promo_from_start(start_param: str) -> str | None:
    if start_param.startswith("promo_"):
        candidate = start_param[6:].upper()
        if re.fullmatch(r"[A-Z0-9]{4,24}", candidate):
            return candidate
    return None


async def lock_user(session: AsyncSession, tg_id: int) -> User:
    user = await session.get(User, tg_id, with_for_update=True)
    if user is None:
        raise conflict("USER_NOT_READY", "Пользователь ещё не создан — обнови сессию.")
    return user


def ensure_playable(user: User) -> None:
    if user.is_blocked:
        raise forbidden("USER_BLOCKED", "Аккаунт ограничен оператором.")


async def upsert_user(
    session: AsyncSession,
    *,
    tg_id: int,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    language_code: str = "ru",
    is_premium: bool = False,
    start_param: str = "",
    tz: ZoneInfo,
    now: datetime | None = None,
) -> tuple[User, bool]:
    ts = now or utcnow()
    user = await session.get(User, tg_id, with_for_update=True)
    created = user is None
    if user is None:
        user = User(
            tg_id=tg_id,
            username=username[:64],
            first_name=first_name[:128],
            last_name=last_name[:128],
            language_code=(language_code or "ru")[:16],
            is_premium=is_premium,
            client_seed=secrets.token_hex(12),
            created_at=ts,
            updated_at=ts,
            last_seen_at=ts,
            last_seen_date=local_day(ts, tz),
        )
        session.add(user)
        await session.flush()
    else:
        if username:
            user.username = username[:64]
        if first_name:
            user.first_name = first_name[:128]
        if last_name or not user.first_name:
            user.last_name = last_name[:128]
        if language_code:
            user.language_code = language_code[:16]
        user.is_premium = is_premium
        user.last_seen_at = ts
        user.last_seen_date = local_day(ts, tz)
        user.updated_at = ts

    ref_id = parse_ref_id(start_param)
    if ref_id is not None:
        await try_bind_referrer(session, user, ref_id, now=ts)
    await session.flush()
    return user, created


async def try_bind_referrer(
    session: AsyncSession,
    user: User,
    referrer_id: int,
    *,
    now: datetime | None = None,
) -> bool:
    if referrer_id == user.tg_id or user.referrer_id is not None:
        return False
    if user.total_deposited_sparks > 0 or user.total_wagered_sparks > 0:
        return False
    ts = now or utcnow()
    if ts - user.created_at > REF_BIND_WINDOW:
        return False
    referrer = await session.get(User, referrer_id, with_for_update=True)
    if referrer is None or referrer.is_blocked or referrer.referrer_id == user.tg_id:
        return False

    bound = await session.execute(
        update(User)
        .where(User.tg_id == user.tg_id, User.referrer_id.is_(None))
        .values(referrer_id=referrer_id, referral_bound_at=ts, updated_at=ts)
    )
    if bound.rowcount != 1:
        return False
    await session.execute(
        update(User)
        .where(User.tg_id == referrer_id)
        .values(referrals_count=User.referrals_count + 1, updated_at=ts)
    )
    # Bulk UPDATE with synchronize_session='evaluate' already syncs ORM attributes;
    # refresh both rows so callers observe exact DB counters without double increments.
    await session.refresh(user)
    await session.refresh(referrer)
    return True


async def maybe_activate_referral(session: AsyncSession, user: User) -> bool:
    """One-time activation bonus to the inviter once referee reaches real play threshold."""
    if user.referrer_id is None or user.referral_activated_at is not None:
        return False
    if user.total_wagered_sparks < REF_ACTIVATION_WAGER_SPARKS:
        return False
    now = utcnow()
    claimed = await session.execute(
        update(User)
        .where(User.tg_id == user.tg_id, User.referral_activated_at.is_(None))
        .values(referral_activated_at=now, updated_at=now)
    )
    if claimed.rowcount != 1:
        return False
    user.referral_activated_at = now

    referrer = await session.get(User, user.referrer_id, with_for_update=True)
    if referrer is None:
        return True
    await session.execute(
        update(User)
        .where(User.tg_id == referrer.tg_id)
        .values(
            referrals_activated=User.referrals_activated + 1,
            referral_earned_sparks=User.referral_earned_sparks + REF_ACTIVATION_BONUS_SPARKS,
            updated_at=now,
        )
    )
    await economy.credit(
        session,
        referrer.tg_id,
        amount=REF_ACTIVATION_BONUS_SPARKS,
        kind="ref_activation",
        idem=f"ref:act:{user.tg_id}",
        wager_req=economy.wager_with_multiplier(REF_ACTIVATION_BONUS_SPARKS, BONUS_WAGER_MULT_BPS),
        ref_type="referral",
        ref_id=str(user.tg_id),
    )
    await session.refresh(referrer)
    await session.refresh(user)
    return True


async def credit_referrer_deposit_share(
    session: AsyncSession,
    referee: User,
    *,
    base_sparks: int,
    bonus_bps: int,
    charge_id: str,
) -> int:
    if referee.referrer_id is None or base_sparks <= 0 or bonus_bps <= 0:
        return 0
    share = base_sparks * bonus_bps // 10_000
    if share <= 0:
        return 0
    referrer = await session.get(User, referee.referrer_id, with_for_update=True)
    if referrer is None or referrer.is_blocked:
        return 0
    now = utcnow()
    await session.execute(
        update(User)
        .where(User.tg_id == referrer.tg_id)
        .values(referral_earned_sparks=User.referral_earned_sparks + share, updated_at=now)
    )
    await economy.credit(
        session,
        referrer.tg_id,
        amount=share,
        kind="ref_deposit",
        idem=f"ref:dep:{charge_id}",
        wager_req=economy.wager_with_multiplier(share, BONUS_WAGER_MULT_BPS),
        ref_type="star_payment",
        ref_id=charge_id,
        meta={"referee_id": referee.tg_id},
    )
    await session.refresh(referrer)
    return share


async def touch_round_activity(session: AsyncSession, user: User, *, tz: ZoneInfo) -> None:
    """Count qualifying settled plays per local day for the play_3 task."""
    now = utcnow()
    today = local_day(now, tz)
    if user.daily_rounds_date != today:
        user.daily_rounds_date = today
        user.daily_rounds_count = 1
    else:
        user.daily_rounds_count += 1
    user.last_seen_date = today
    user.updated_at = now
    await session.flush()
    await maybe_activate_referral(session, user)


async def change_client_seed(session: AsyncSession, user: User, raw_seed: Any) -> dict[str, Any]:
    ensure_playable(user)
    seed_value = validate_client_seed(raw_seed)
    active = await session.scalar(
        select(func.count(GameRound.id)).where(
            GameRound.user_id == user.tg_id,
            GameRound.status == "active",
            GameRound.game == "mines",
        )
    )
    if int(active or 0) > 0:
        raise conflict("MINES_ACTIVE", "Заверши текущую партию Mines перед сменой client seed.")
    if seed_value != user.client_seed:
        user.client_seed = seed_value
        user.nonce = 0
        user.updated_at = utcnow()
        session.add(
            AuditLog(
                actor_id=user.tg_id,
                action="client_seed_change",
                target_type="user",
                target_id=str(user.tg_id),
                details_json=json.dumps({"client_seed": seed_value}),
                created_at=utcnow(),
            )
        )
        await session.flush()
    return {"client_seed": user.client_seed, "nonce": user.nonce}
