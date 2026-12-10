"""Daily streak case, paid/token cases, shard crafting feed and drop history."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop import economy
from novadrop.catalog import (
    BPS,
    CASES,
    DAILY_CASH_MIN_WAGER_SPARKS,
    DAILY_CLAIM_WAGER_MULT_BPS,
    DAILY_TIERS,
    MIN_BET_SPARKS,
    CaseDef,
    CaseDrop,
    DailyTier,
)
from novadrop.config import Settings
from novadrop.errors import bad_request, conflict
from novadrop.models import CaseOpen, User
from novadrop.provably_fair import weighted_index
from novadrop.services.inventory import (
    grant_item,
    inventory_public,
    list_inventory,
    take_item,
)
from novadrop.services.seeds import allocate_draw, replay_daily
from novadrop.services.users import ensure_playable, lock_user, touch_round_activity
from novadrop.timeutil import local_day, next_local_midnight, to_iso, utcnow


def _tier_for_streak(streak: int) -> DailyTier:
    day = ((max(1, streak) - 1) % 7) + 1
    return DAILY_TIERS[day - 1]


def daily_view(
    user: User,
    counts: dict[str, int],
    *,
    now: datetime,
    tz: ZoneInfo,
) -> dict[str, Any]:
    today = local_day(now, tz)
    claimed_today = user.last_daily_date == today
    yesterday = today - timedelta(days=1)
    missed_one_day = today - timedelta(days=2)
    shields = counts.get("streak_shield", 0)
    shield_will_save = (
        not claimed_today
        and user.last_daily_date == missed_one_day
        and user.daily_streak > 0
        and shields > 0
    )
    if claimed_today:
        next_streak = user.daily_streak
    elif user.last_daily_date == yesterday or shield_will_save:
        next_streak = user.daily_streak + 1
    else:
        next_streak = 1
    next_at = next_local_midnight(now, tz)
    active_day = ((max(1, user.daily_streak) - 1) % 7) + 1 if claimed_today else _tier_for_streak(next_streak).day
    return {
        "can_claim": not claimed_today,
        "today": today.isoformat(),
        "next_at": to_iso(next_at),
        "seconds_until_next": max(0, int((next_at - now).total_seconds())),
        "streak": user.daily_streak,
        "best_streak": user.daily_best_streak,
        "next_streak": next_streak,
        "active_day": active_day,
        "shield_will_save": shield_will_save,
        "shields": shields,
        "cash_unlocked": user.total_wagered_sparks >= DAILY_CASH_MIN_WAGER_SPARKS,
        "cash_unlock_wager_sparks": DAILY_CASH_MIN_WAGER_SPARKS,
        "tiers": [
            {
                "day": t.day,
                "min_bonus_sparks": t.min_bonus_sparks,
                "max_bonus_sparks": t.max_bonus_sparks,
                "cash_sparks": t.cash_sparks,
                "item_id": t.item_id,
                "item_chance_bps": t.item_chance_bps,
            }
            for t in DAILY_TIERS
        ],
    }


def case_public(case: CaseDef, counts: dict[str, int]) -> dict[str, Any]:
    tokens = counts.get(case.token_item_id, 0) if case.token_item_id else 0
    return {
        "id": case.id,
        "title": case.title,
        "subtitle": case.subtitle,
        "price_sparks": case.price_sparks,
        "accent": case.accent,
        "token_item_id": case.token_item_id,
        "tokens_available": tokens,
        "effective_price_sparks": 0 if tokens > 0 else case.price_sparks,
        "drops": [
            {
                "id": d.id,
                "title": d.title,
                "kind": d.kind,
                "sparks": d.sparks,
                "weight": d.weight,
                "chance_bps": d.weight,
                "rarity": d.rarity,
                "item_id": d.item_id,
                "item_qty": d.item_qty,
            }
            for d in case.drops
        ],
    }


def serialize_opening(opening: CaseOpen, *, public_hash: str | None = None) -> dict[str, Any]:
    return {
        "id": opening.id,
        "case_id": opening.case_id,
        "source": opening.source,
        "price_sparks": opening.price_sparks,
        "drop": {
            "id": opening.drop_id,
            "title": opening.drop_title,
            "kind": opening.drop_kind,
            "rarity": opening.rarity,
            "sparks": opening.sparks_awarded,
            "item_id": opening.item_id,
            "item_qty": opening.item_qty,
        },
        "streak_day": opening.streak_day,
        "shield_used": opening.shield_used,
        "server_seed_id": opening.server_seed_id,
        "public_hash": public_hash,
        "client_seed": opening.client_seed,
        "nonce": opening.nonce,
        "roll": opening.roll,
        "created_at": to_iso(opening.created_at),
    }


async def claim_daily_case(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
) -> dict[str, Any]:
    tz = settings.timezone()
    now = utcnow()
    today: date = local_day(now, tz)
    user = await lock_user(session, user_id)
    ensure_playable(user)
    counts = await list_inventory(session, user_id)
    view = daily_view(user, counts, now=now, tz=tz)
    if not view["can_claim"]:
        raise conflict(
            "DAILY_ALREADY_CLAIMED",
            "Ежедневный кейс уже открыт сегодня.",
            next_at=view["next_at"],
        )

    shield_used = bool(view["shield_will_save"])
    if shield_used:
        consumed = await take_item(session, user_id, "streak_shield", 1)
        if not consumed:
            shield_used = False

    yesterday = today - timedelta(days=1)
    if user.last_daily_date == yesterday or (shield_used and user.daily_streak > 0):
        new_streak = user.daily_streak + 1
    else:
        new_streak = 1
    tier = _tier_for_streak(new_streak)
    lifetime_wagered = user.total_wagered_sparks

    draw = await allocate_draw(session, user)
    outcome = replay_daily(
        draw.ctx,
        streak_day=tier.day,
        lifetime_wagered_sparks=lifetime_wagered,
    )
    open_id = uuid.uuid4().hex
    bonus_sparks = int(outcome["bonus_sparks"])
    cash_sparks = int(outcome["cash_sparks"])
    snap = await economy.credit(
        session,
        user_id,
        amount=bonus_sparks,
        kind="daily_bonus",
        idem=f"daily:bonus:{open_id}",
        wager_req=economy.wager_with_multiplier(bonus_sparks, DAILY_CLAIM_WAGER_MULT_BPS),
        ref_type="case_open",
        ref_id=open_id,
        meta={"streak": new_streak, "tier_day": tier.day, "claim_date": today.isoformat()},
    )
    if cash_sparks > 0:
        snap = await economy.credit(
            session,
            user_id,
            amount=cash_sparks,
            kind="daily_cash",
            idem=f"daily:cash:{open_id}",
            wager_req=0,
            ref_type="case_open",
            ref_id=open_id,
            meta={"streak": new_streak, "tier_day": tier.day, "claim_date": today.isoformat()},
        )
    item_id = outcome["item_id"]
    item_qty = int(outcome["item_qty"])
    if isinstance(item_id, str) and item_qty > 0:
        await grant_item(session, user_id, item_id, item_qty)

    user.last_daily_date = today
    user.daily_streak = new_streak
    user.daily_best_streak = max(user.daily_best_streak, new_streak)
    user.updated_at = now
    total_sparks = bonus_sparks + cash_sparks
    drop_title = f"{total_sparks / 100:g} ⭐"
    if isinstance(item_id, str):
        drop_title = f"{drop_title} + предмет"
    opening = CaseOpen(
        id=open_id,
        user_id=user_id,
        case_id="daily",
        source="daily",
        price_sparks=0,
        drop_id=f"daily_d{tier.day}",
        drop_title=drop_title,
        drop_kind="daily",
        rarity="legendary" if tier.day == 7 else ("epic" if tier.day >= 5 else "rare"),
        sparks_awarded=total_sparks,
        item_id=item_id if isinstance(item_id, str) else None,
        item_qty=item_qty,
        streak_day=tier.day,
        shield_used=shield_used,
        server_seed_id=draw.ctx.seed_id,
        client_seed=draw.ctx.client_seed,
        nonce=draw.ctx.nonce,
        roll=int(outcome["item_roll"]),
        created_at=now,
    )
    session.add(opening)
    await session.flush()
    counts_after = await list_inventory(session, user_id)
    return {
        "opening": serialize_opening(opening, public_hash=draw.public_hash),
        "reward_breakdown": outcome,
        "daily": daily_view(user, counts_after, now=now, tz=tz),
        "inventory": inventory_public(counts_after),
        "wallet": snap.to_dict(),
    }


async def open_paid_case(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    case_id: Any,
) -> dict[str, Any]:
    if not isinstance(case_id, str) or case_id not in CASES:
        raise bad_request("UNKNOWN_CASE", "Неизвестный кейс.", cases=list(CASES))
    case = CASES[case_id]
    now = utcnow()
    user = await lock_user(session, user_id)
    ensure_playable(user)

    used_token = False
    if case.token_item_id:
        used_token = await take_item(session, user_id, case.token_item_id, 1)

    open_id = uuid.uuid4().hex
    price = 0 if used_token else case.price_sparks
    if not used_token:
        await economy.debit_for_play(
            session,
            user_id,
            amount=price,
            kind="case_debit",
            idem=f"case:debit:{open_id}",
            ref_type="case_open",
            ref_id=open_id,
            meta={"case_id": case.id},
        )

    draw = await allocate_draw(session, user)
    idx, roll, _ = weighted_index(draw.ctx, [d.weight for d in case.drops], cursor=0)
    drop: CaseDrop = case.drops[idx]
    snap = await economy.wallet_snapshot(session, user_id)
    if drop.sparks > 0:
        snap = await economy.credit(
            session,
            user_id,
            amount=drop.sparks,
            kind="case_drop",
            idem=f"case:drop:{open_id}",
            wager_req=0,
            ref_type="case_open",
            ref_id=open_id,
            meta={"case_id": case.id, "drop_id": drop.id},
        )
    if drop.kind == "item" and drop.item_id and drop.item_qty > 0:
        await grant_item(session, user_id, drop.item_id, drop.item_qty)

    net_win = max(0, drop.sparks - price)
    mult_bps = drop.sparks * BPS // price if price > 0 and drop.sparks > 0 else 0
    await session.execute(
        update(User)
        .where(User.tg_id == user_id)
        .values(
            total_won_sparks=User.total_won_sparks + drop.sparks,
            rounds_settled=User.rounds_settled + (1 if price >= MIN_BET_SPARKS else 0),
            best_win_sparks=max(user.best_win_sparks, net_win),
            best_mult_bps=max(user.best_mult_bps, mult_bps if drop.sparks > price else 0),
            updated_at=now,
        )
    )
    await session.refresh(user)
    if price >= MIN_BET_SPARKS:
        await touch_round_activity(session, user, tz=settings.timezone())

    opening = CaseOpen(
        id=open_id,
        user_id=user_id,
        case_id=case.id,
        source="token" if used_token else "paid",
        price_sparks=price,
        drop_id=drop.id,
        drop_title=drop.title,
        drop_kind=drop.kind,
        rarity=drop.rarity,
        sparks_awarded=drop.sparks,
        item_id=drop.item_id,
        item_qty=drop.item_qty if drop.kind == "item" else 0,
        server_seed_id=draw.ctx.seed_id,
        client_seed=draw.ctx.client_seed,
        nonce=draw.ctx.nonce,
        roll=roll,
        created_at=now,
    )
    session.add(opening)
    await session.flush()
    counts_after = await list_inventory(session, user_id)
    return {
        "opening": serialize_opening(opening, public_hash=draw.public_hash),
        "used_token": used_token,
        "case": case_public(case, counts_after),
        "inventory": inventory_public(counts_after),
        "wallet": snap.to_dict(),
    }


async def recent_case_opens(session: AsyncSession, user_id: int, *, limit: int = 12) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(CaseOpen)
            .where(CaseOpen.user_id == user_id)
            .order_by(CaseOpen.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [serialize_opening(row) for row in rows]


async def live_drops(session: AsyncSession, *, limit: int = 14) -> list[dict[str, Any]]:
    """Public feed of notable wins (>= 1.5x or epic+) with masked player names."""
    case_rows = (
        await session.execute(
            select(CaseOpen, User.first_name, User.username)
            .join(User, User.tg_id == CaseOpen.user_id)
            .where(
                (CaseOpen.rarity.in_(["epic", "legendary"]))
                | ((CaseOpen.price_sparks > 0) & (CaseOpen.sparks_awarded * 2 >= CaseOpen.price_sparks * 3))
            )
            .order_by(CaseOpen.created_at.desc())
            .limit(limit)
        )
    ).all()
    items: list[tuple[datetime, dict[str, Any]]] = []
    for opening, first_name, _username in case_rows:
        items.append(
            (
                opening.created_at,
                {
                    "kind": "case",
                    "player": _mask_name(first_name, opening.user_id),
                    "label": opening.drop_title,
                    "detail": f"кейс · {opening.case_id}",
                    "sparks": opening.sparks_awarded,
                    "mult_bps": (
                        opening.sparks_awarded * BPS // opening.price_sparks if opening.price_sparks else None
                    ),
                    "rarity": opening.rarity,
                    "created_at": to_iso(opening.created_at),
                },
            )
        )

    from novadrop.models import GameRound

    round_rows = (
        await session.execute(
            select(GameRound, User.first_name)
            .join(User, User.tg_id == GameRound.user_id)
            .where(GameRound.status != "active", GameRound.mult_bps >= 15_000, GameRound.payout_sparks > 0)
            .order_by(GameRound.created_at.desc())
            .limit(limit)
        )
    ).all()
    for rnd, first_name in round_rows:
        items.append(
            (
                rnd.created_at,
                {
                    "kind": rnd.game,
                    "player": _mask_name(first_name, rnd.user_id),
                    "label": f"x{rnd.mult_bps / BPS:.2f}",
                    "detail": f"{rnd.game} · ставка {rnd.bet_sparks / 100:g} ⭐",
                    "sparks": rnd.payout_sparks,
                    "mult_bps": rnd.mult_bps,
                    "rarity": "legendary" if rnd.mult_bps >= 100_000 else "epic",
                    "created_at": to_iso(rnd.created_at),
                },
            )
        )
    items.sort(key=lambda pair: pair[0], reverse=True)
    return [payload for _, payload in items[:limit]]


def _mask_name(first_name: str, tg_id: int) -> str:
    clean = first_name.strip()
    if clean:
        return f"{clean[0]}***"
    return f"#{str(tg_id)[-4:]}"


async def count_user_opens(session: AsyncSession, user_id: int) -> int:
    return int(
        await session.scalar(select(func.count(CaseOpen.id)).where(CaseOpen.user_id == user_id)) or 0
    )
