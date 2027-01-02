"""Server seed commitments, nonce allocation, rotation and independent round verification."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop.catalog import (
    BPS,
    CASES,
    DAILY_CASH_MIN_WAGER_SPARKS,
    DAILY_TIERS,
    apply_multiplier,
    mines_multiplier_bps,
)
from novadrop.errors import bad_request, conflict, not_found
from novadrop.models import AuditLog, CaseOpen, GameRound, ServerSeed, User
from novadrop.provably_fair import (
    ALGORITHM_SPEC,
    SeedContext,
    mines_cells,
    new_server_seed,
    replay_dice,
    replay_wheel,
    seed_commitment,
    uniform_below,
    weighted_index,
)
from novadrop.timeutil import to_iso, utcnow


@dataclass(frozen=True, slots=True)
class AllocatedDraw:
    ctx: SeedContext
    public_hash: str


async def get_active_seed(session: AsyncSession) -> ServerSeed:
    seed = await session.scalar(
        select(ServerSeed)
        .where(ServerSeed.is_active.is_(True))
        .order_by(ServerSeed.id.desc())
        .limit(1)
        .with_for_update()
    )
    if seed is not None:
        return seed
    seed_hex, public_hash = new_server_seed()
    seed = ServerSeed(seed_hex=seed_hex, public_hash=public_hash, is_active=True, created_at=utcnow())
    session.add(seed)
    await session.flush()
    return seed


async def allocate_draw(session: AsyncSession, user: User) -> AllocatedDraw:
    seed = await get_active_seed(session)
    user.nonce += 1
    await session.flush()
    return AllocatedDraw(
        ctx=SeedContext(
            server_seed_hex=seed.seed_hex,
            seed_id=seed.id,
            client_seed=user.client_seed,
            nonce=user.nonce,
        ),
        public_hash=seed.public_hash,
    )


async def rotate_seed(session: AsyncSession, *, actor_id: int) -> dict[str, Any]:
    active = await get_active_seed(session)
    active_rounds = int(
        await session.scalar(
            select(func.count(GameRound.id)).where(
                GameRound.server_seed_id == active.id,
                GameRound.status == "active",
            )
        )
        or 0
    )
    if active_rounds > 0:
        raise conflict(
            "ACTIVE_ROUNDS_ON_SEED",
            "На текущем seed есть незавершённые раунды Mines — дождись sweep/TTL.",
            active_rounds=active_rounds,
        )
    now = utcnow()
    await session.execute(
        update(ServerSeed)
        .where(ServerSeed.id == active.id, ServerSeed.is_active.is_(True))
        .values(is_active=False, rotated_at=now)
    )
    seed_hex, public_hash = new_server_seed()
    fresh = ServerSeed(seed_hex=seed_hex, public_hash=public_hash, is_active=True, created_at=now)
    session.add(fresh)
    await session.flush()
    session.add(
        AuditLog(
            actor_id=actor_id,
            action="seed_rotate",
            target_type="server_seed",
            target_id=str(active.id),
            details_json=json.dumps(
                {"revealed_seed_id": active.id, "revealed_hash": active.public_hash, "new_seed_id": fresh.id}
            ),
            created_at=now,
        )
    )
    await session.flush()
    return {
        "revealed": {
            "seed_id": active.id,
            "public_hash": active.public_hash,
            "server_seed_hex": active.seed_hex,
            "rotated_at": to_iso(now),
        },
        "active": {
            "seed_id": fresh.id,
            "public_hash": fresh.public_hash,
            "created_at": to_iso(fresh.created_at),
        },
    }


async def fairness_overview(session: AsyncSession, user: User) -> dict[str, Any]:
    active = await get_active_seed(session)
    revealed = (
        await session.scalars(
            select(ServerSeed)
            .where(ServerSeed.is_active.is_(False))
            .order_by(ServerSeed.rotated_at.desc(), ServerSeed.id.desc())
            .limit(5)
        )
    ).all()
    return {
        "active": {
            "seed_id": active.id,
            "public_hash": active.public_hash,
            "created_at": to_iso(active.created_at),
        },
        "revealed_seeds": [
            {
                "seed_id": item.id,
                "public_hash": item.public_hash,
                "server_seed_hex": item.seed_hex,
                "rotated_at": to_iso(item.rotated_at),
            }
            for item in revealed
        ],
        "player": {"client_seed": user.client_seed, "nonce": user.nonce},
        "algorithm": ALGORITHM_SPEC,
    }


def replay_daily(
    ctx: SeedContext,
    *,
    streak_day: int,
    lifetime_wagered_sparks: int,
) -> dict[str, Any]:
    tier = next((t for t in DAILY_TIERS if t.day == streak_day), None)
    if tier is None:
        raise ValueError(f"unknown daily tier {streak_day}")
    span = tier.max_bonus_sparks - tier.min_bonus_sparks + 1
    bonus_offset, _ = uniform_below(ctx, span, cursor=1)
    item_roll, _ = uniform_below(ctx, BPS, cursor=2)
    base_bonus = tier.min_bonus_sparks + bonus_offset
    cash_unlocked = lifetime_wagered_sparks >= DAILY_CASH_MIN_WAGER_SPARKS
    cash_sparks = tier.cash_sparks if cash_unlocked else 0
    bonus_sparks = base_bonus + (0 if cash_unlocked else tier.cash_sparks)
    item_won = bool(tier.item_id and item_roll < tier.item_chance_bps)
    return {
        "streak_day": streak_day,
        "base_bonus_sparks": base_bonus,
        "bonus_sparks": bonus_sparks,
        "cash_sparks": cash_sparks,
        "total_sparks": bonus_sparks + cash_sparks,
        "item_roll": item_roll,
        "item_id": tier.item_id if item_won else None,
        "item_qty": 1 if item_won else 0,
    }


def _mask_cells(mask: int) -> list[int]:
    return [cell for cell in range(25) if mask & (1 << cell)]


async def verify_player_artifact(
    session: AsyncSession,
    *,
    user_id: int,
    kind: str,
    object_id: str,
) -> dict[str, Any]:
    if kind == "round":
        rnd = await session.scalar(
            select(GameRound).where(GameRound.id == object_id, GameRound.user_id == user_id)
        )
        if rnd is None:
            raise not_found("ROUND_NOT_FOUND", "Раунд не найден.")
        if rnd.status == "active":
            raise conflict("ROUND_STILL_ACTIVE", "Раунд Mines ещё активен — проверка после завершения.")
        seed = await session.get(ServerSeed, rnd.server_seed_id)
        assert seed is not None
        if seed.is_active:
            raise conflict(
                "SEED_NOT_REVEALED",
                "Server seed ещё активен. Хэш опубликован заранее — раскрытие после ротации.",
                public_hash=seed.public_hash,
                seed_id=seed.id,
            )
        if seed_commitment(seed.seed_hex) != seed.public_hash:
            raise conflict("SEED_HASH_MISMATCH", "Раскрытый seed не совпадает с commitment.")
        ctx = SeedContext(seed.seed_hex, seed.id, rnd.client_seed, rnd.nonce)
        params = json.loads(rnd.params_json)
        stored = json.loads(rnd.result_json)
        if rnd.game == "dice":
            expected: dict[str, Any] = replay_dice(
                ctx,
                bet_sparks=rnd.bet_sparks,
                chance=int(params["chance"]),
                direction=str(params["direction"]),
            )
            matched = (
                int(expected["roll"]) == int(stored["roll"])
                and int(expected["payout_sparks"]) == rnd.payout_sparks
            )
        elif rnd.game == "wheel":
            expected = replay_wheel(ctx, bet_sparks=rnd.bet_sparks, mode=str(params["mode"]))
            matched = (
                int(expected["segment_index"]) == int(stored["segment_index"])
                and int(expected["payout_sparks"]) == rnd.payout_sparks
            )
        elif rnd.game == "mines":
            mines_count = int(params["mines_count"])
            mines = mines_cells(ctx, mines_count)
            mask = 0
            for cell in mines:
                mask |= 1 << cell
            safe_cells = _mask_cells(rnd.revealed_mask & ~mask)
            hit_mask = rnd.revealed_mask & mask
            mult = mines_multiplier_bps(mines_count, rnd.safe_picks)
            if rnd.status in {"cashed", "expired_cashout"}:
                expected_payout = apply_multiplier(rnd.bet_sparks, mult)
                matched = (
                    hit_mask == 0
                    and rnd.safe_picks >= 1
                    and len(safe_cells) == rnd.safe_picks
                    and expected_payout == rnd.payout_sparks
                )
            else:
                busted = stored.get("busted_tile")
                matched = (
                    rnd.payout_sparks == 0
                    and (hit_mask == (1 << busted) if isinstance(busted, int) else hit_mask == 0)
                    and len(safe_cells) == rnd.safe_picks
                )
            expected = {
                "mines": mines,
                "safe_cells": safe_cells,
                "mult_bps": mult if rnd.safe_picks else 0,
                "payout_sparks": apply_multiplier(rnd.bet_sparks, mult) if rnd.safe_picks else 0,
            }
            matched = matched and mask == rnd.mines_mask and mines == stored.get("mines")
        else:
            raise bad_request("UNKNOWN_GAME", "Неизвестная игра.")
        return {
            "kind": kind,
            "id": rnd.id,
            "verified": matched,
            "game": rnd.game,
            "seed_id": seed.id,
            "public_hash": seed.public_hash,
            "server_seed_hex": seed.seed_hex,
            "client_seed": rnd.client_seed,
            "nonce": rnd.nonce,
            "params": params,
            "expected": expected,
            "stored": stored,
            "payout_sparks": rnd.payout_sparks,
        }

    if kind == "case":
        opening = await session.scalar(
            select(CaseOpen).where(CaseOpen.id == object_id, CaseOpen.user_id == user_id)
        )
        if opening is None:
            raise not_found("CASE_OPEN_NOT_FOUND", "Открытие кейса не найдено.")
        seed = await session.get(ServerSeed, opening.server_seed_id)
        assert seed is not None
        if seed.is_active:
            raise conflict(
                "SEED_NOT_REVEALED",
                "Server seed ещё активен — проверка доступна после ротации.",
                public_hash=seed.public_hash,
                seed_id=seed.id,
            )
        if seed_commitment(seed.seed_hex) != seed.public_hash:
            raise conflict("SEED_HASH_MISMATCH", "Раскрытый seed не совпадает с commitment.")
        ctx = SeedContext(seed.seed_hex, seed.id, opening.client_seed, opening.nonce)
        if opening.source == "daily":
            # Reconstruct whether day-tier cash part was converted to bonus from stored total.
            expected_daily = replay_daily(
                ctx,
                streak_day=int(opening.streak_day or 1),
                lifetime_wagered_sparks=DAILY_CASH_MIN_WAGER_SPARKS,
            )
            converted = replay_daily(
                ctx,
                streak_day=int(opening.streak_day or 1),
                lifetime_wagered_sparks=0,
            )
            valid_totals = {expected_daily["total_sparks"], converted["total_sparks"]}
            matched = (
                opening.roll == expected_daily["item_roll"]
                and opening.sparks_awarded in valid_totals
                and (expected_daily["item_id"] or None) == opening.item_id
            )
            expected = {"unlocked_cash": expected_daily, "converted_to_bonus": converted}
        else:
            case = CASES.get(opening.case_id)
            if case is None:
                raise bad_request("UNKNOWN_CASE", "Неизвестный кейс.")
            idx, roll, _ = weighted_index(ctx, [d.weight for d in case.drops], 0)
            drop = case.drops[idx]
            expected = {"drop_id": drop.id, "roll": roll, "sparks": drop.sparks}
            matched = (
                drop.id == opening.drop_id
                and roll == opening.roll
                and drop.sparks == opening.sparks_awarded
            )
        return {
            "kind": kind,
            "id": opening.id,
            "verified": matched,
            "case_id": opening.case_id,
            "seed_id": seed.id,
            "public_hash": seed.public_hash,
            "server_seed_hex": seed.seed_hex,
            "client_seed": opening.client_seed,
            "nonce": opening.nonce,
            "expected": expected,
            "stored": {
                "drop_id": opening.drop_id,
                "roll": opening.roll,
                "sparks_awarded": opening.sparks_awarded,
                "item_id": opening.item_id,
            },
        }

    raise bad_request("UNKNOWN_KIND", "kind должен быть round или case.")
