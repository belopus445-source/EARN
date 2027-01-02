"""Server-authoritative mini-games: Comet (dice), Orbit (wheel) and Mines (5x5).

Inputs are validated at the boundary; every bet is integer sparks. Client never sends outcomes.
Mines positions stay server-only until cashout/bust/expiry.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from novadrop import economy
from novadrop.catalog import (
    BPS,
    DICE_MAX_CHANCE,
    DICE_MIN_CHANCE,
    MAX_BET_SPARKS,
    MAX_ROUND_PAYOUT_SPARKS,
    MIN_BET_SPARKS,
    MINES_ALLOWED_COUNTS,
    MINES_GRID_SIZE,
    MINES_MAX_MULT_BPS,
    WHEEL_MODES,
    apply_multiplier,
    dice_multiplier_bps,
    mines_multiplier_bps,
)
from novadrop.config import Settings
from novadrop.errors import DomainError, bad_request, conflict, not_found
from novadrop.models import GameRound, ServerSeed, User
from novadrop.provably_fair import mines_cells, replay_dice, replay_wheel
from novadrop.services.seeds import allocate_draw
from novadrop.services.users import ensure_playable, lock_user, touch_round_activity
from novadrop.timeutil import ensure_utc, to_iso, utcnow


def parse_strict_int(value: Any, *, field: str, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise bad_request("BAD_NUMBER", f"{field}: ожидается целое число.")
    if not lo <= value <= hi:
        raise bad_request("OUT_OF_RANGE", f"{field}: допустимо от {lo} до {hi}.", field=field, min=lo, max=hi)
    return value


def validate_bet(raw: Any, *, max_mult_bps: int) -> int:
    bet = parse_strict_int(raw, field="bet_sparks", lo=MIN_BET_SPARKS, hi=MAX_BET_SPARKS)
    if bet * max_mult_bps // BPS > MAX_ROUND_PAYOUT_SPARKS:
        raise bad_request(
            "BET_EXCEEDS_PAYOUT_CAP",
            "Ставка слишком крупная для потолка выплаты раунда.",
            max_bet_sparks=MAX_ROUND_PAYOUT_SPARKS * BPS // max_mult_bps,
        )
    return bet


def _mask_to_cells(mask: int) -> list[int]:
    return [cell for cell in range(MINES_GRID_SIZE) if mask & (1 << cell)]


def serialize_round(rnd: GameRound, *, public_hash: str | None = None) -> dict[str, Any]:
    params = json.loads(rnd.params_json)
    stored = json.loads(rnd.result_json)
    base: dict[str, Any] = {
        "id": rnd.id,
        "game": rnd.game,
        "status": rnd.status,
        "bet_sparks": rnd.bet_sparks,
        "payout_sparks": rnd.payout_sparks,
        "mult_bps": rnd.mult_bps,
        "server_seed_id": rnd.server_seed_id,
        "public_hash": public_hash,
        "client_seed": rnd.client_seed,
        "nonce": rnd.nonce,
        "params": params,
        "created_at": to_iso(rnd.created_at),
        "settled_at": to_iso(rnd.settled_at),
    }
    if rnd.game in {"dice", "wheel"}:
        base["result"] = stored
        return base

    mines_count = int(params["mines_count"])
    safe_cells = _mask_to_cells(rnd.revealed_mask & ~rnd.mines_mask)
    next_pick = min(rnd.safe_picks + 1, MINES_GRID_SIZE - mines_count)
    next_mult = mines_multiplier_bps(mines_count, next_pick)
    current_mult = mines_multiplier_bps(mines_count, rnd.safe_picks) if rnd.safe_picks else 0
    finished = rnd.status != "active"
    base["mines"] = {
        "grid_size": MINES_GRID_SIZE,
        "mines_count": mines_count,
        "safe_picks": rnd.safe_picks,
        "max_safe_picks": MINES_GRID_SIZE - mines_count,
        "revealed_safe": safe_cells,
        "current_mult_bps": current_mult,
        "current_payout_sparks": apply_multiplier(rnd.bet_sparks, current_mult) if current_mult else 0,
        "next_mult_bps": next_mult if not finished and rnd.safe_picks < MINES_GRID_SIZE - mines_count else None,
        "can_cashout": not finished and rnd.safe_picks >= 1,
        "expires_at": to_iso(rnd.expires_at),
        "mines": stored.get("mines") if finished else None,
        "busted_tile": stored.get("busted_tile") if finished else None,
    }
    return base


async def _public_hash_for(session: AsyncSession, seed_id: int) -> str | None:
    return await session.scalar(select(ServerSeed.public_hash).where(ServerSeed.id == seed_id))


async def play_dice(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    bet_sparks: Any,
    chance: Any,
    direction: Any,
) -> dict[str, Any]:
    chance_int = parse_strict_int(chance, field="chance", lo=DICE_MIN_CHANCE, hi=DICE_MAX_CHANCE)
    if direction not in {"under", "over"}:
        raise bad_request("BAD_DIRECTION", "direction: under или over.")
    mult = dice_multiplier_bps(chance_int)
    bet = validate_bet(bet_sparks, max_mult_bps=mult)

    user = await lock_user(session, user_id)
    ensure_playable(user)
    round_id = uuid.uuid4().hex
    snap = await economy.debit_for_play(
        session,
        user_id,
        amount=bet,
        kind="bet_debit",
        idem=f"bet:{round_id}",
        ref_type="round",
        ref_id=round_id,
        meta={"game": "dice", "chance": chance_int, "direction": direction},
    )
    draw = await allocate_draw(session, user)
    outcome = replay_dice(draw.ctx, bet_sparks=bet, chance=chance_int, direction=str(direction))
    now = utcnow()
    payout = int(outcome["payout_sparks"])
    rnd = GameRound(
        id=round_id,
        user_id=user_id,
        game="dice",
        status="settled",
        bet_sparks=bet,
        payout_sparks=payout,
        mult_bps=int(outcome["mult_bps"]),
        params_json=json.dumps({"chance": chance_int, "direction": direction}),
        result_json=json.dumps(outcome),
        server_seed_id=draw.ctx.seed_id,
        client_seed=draw.ctx.client_seed,
        nonce=draw.ctx.nonce,
        created_at=now,
        updated_at=now,
        settled_at=now,
    )
    session.add(rnd)
    snap = await economy.settle_payout(
        session,
        user_id,
        bet_sparks=bet,
        payout_sparks=payout,
        mult_bps=int(outcome["mult_bps"]),
        kind="round_payout",
        idem=f"pay:{round_id}",
        ref_type="round",
        ref_id=round_id,
        meta={"game": "dice"},
    )
    await touch_round_activity(session, user, tz=settings.timezone())
    await session.flush()
    return {
        "round": serialize_round(rnd, public_hash=draw.public_hash),
        "wallet": snap.to_dict(),
    }


async def play_wheel(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    bet_sparks: Any,
    mode: Any,
) -> dict[str, Any]:
    if not isinstance(mode, str) or mode not in WHEEL_MODES:
        raise bad_request("BAD_WHEEL_MODE", "Неизвестный режим колеса.", modes=list(WHEEL_MODES))
    segments = WHEEL_MODES[mode]["segments"]
    assert isinstance(segments, tuple)
    max_mult = max(seg.mult_bps for seg in segments)
    bet = validate_bet(bet_sparks, max_mult_bps=max_mult)

    user = await lock_user(session, user_id)
    ensure_playable(user)
    round_id = uuid.uuid4().hex
    await economy.debit_for_play(
        session,
        user_id,
        amount=bet,
        kind="bet_debit",
        idem=f"bet:{round_id}",
        ref_type="round",
        ref_id=round_id,
        meta={"game": "wheel", "mode": mode},
    )
    draw = await allocate_draw(session, user)
    outcome = replay_wheel(draw.ctx, bet_sparks=bet, mode=mode)
    now = utcnow()
    payout = int(outcome["payout_sparks"])
    rnd = GameRound(
        id=round_id,
        user_id=user_id,
        game="wheel",
        status="settled",
        bet_sparks=bet,
        payout_sparks=payout,
        mult_bps=int(outcome["mult_bps"]),
        params_json=json.dumps({"mode": mode}),
        result_json=json.dumps(outcome),
        server_seed_id=draw.ctx.seed_id,
        client_seed=draw.ctx.client_seed,
        nonce=draw.ctx.nonce,
        created_at=now,
        updated_at=now,
        settled_at=now,
    )
    session.add(rnd)
    snap = await economy.settle_payout(
        session,
        user_id,
        bet_sparks=bet,
        payout_sparks=payout,
        mult_bps=int(outcome["mult_bps"]),
        kind="round_payout",
        idem=f"pay:{round_id}",
        ref_type="round",
        ref_id=round_id,
        meta={"game": "wheel", "mode": mode},
    )
    await touch_round_activity(session, user, tz=settings.timezone())
    await session.flush()
    return {
        "round": serialize_round(rnd, public_hash=draw.public_hash),
        "wallet": snap.to_dict(),
    }


def _mines_list(mask: int) -> list[int]:
    return _mask_to_cells(mask)


async def _expire_mines_if_needed(
    session: AsyncSession,
    settings: Settings,
    rnd: GameRound,
    user: User,
    *,
    now: datetime,
) -> economy.WalletSnapshot | None:
    if rnd.status != "active" or rnd.expires_at is None or ensure_utc(rnd.expires_at) > now:
        return None
    return await _finish_mines(session, settings, rnd, user, busted_tile=None, expired=True, now=now)


async def _finish_mines(
    session: AsyncSession,
    settings: Settings,
    rnd: GameRound,
    user: User,
    *,
    busted_tile: int | None,
    expired: bool,
    now: datetime,
) -> economy.WalletSnapshot:
    params = json.loads(rnd.params_json)
    mines_count = int(params["mines_count"])
    mines = _mines_list(rnd.mines_mask)
    safe_cells = _mask_to_cells(rnd.revealed_mask & ~rnd.mines_mask)
    if busted_tile is not None:
        status = "expired_bust" if expired else "busted"
        mult, payout = 0, 0
    elif rnd.safe_picks >= 1:
        status = "expired_cashout" if expired else "cashed"
        mult = mines_multiplier_bps(mines_count, rnd.safe_picks)
        payout = apply_multiplier(rnd.bet_sparks, mult)
    else:
        status = "expired_bust" if expired else "busted"
        mult, payout = 0, 0

    rnd.status = status
    rnd.payout_sparks = payout
    rnd.mult_bps = mult
    rnd.settled_at = now
    rnd.updated_at = now
    rnd.result_json = json.dumps(
        {
            "mines": mines,
            "revealed_safe": safe_cells,
            "busted_tile": busted_tile,
            "auto": expired or (busted_tile is None and rnd.safe_picks == MINES_GRID_SIZE - mines_count),
        }
    )
    await session.flush()
    snap = await economy.settle_payout(
        session,
        user.tg_id,
        bet_sparks=rnd.bet_sparks,
        payout_sparks=payout,
        mult_bps=mult,
        kind="round_payout",
        idem=f"pay:{rnd.id}",
        ref_type="round",
        ref_id=rnd.id,
        meta={"game": "mines", "status": status, "safe_picks": rnd.safe_picks},
    )
    await touch_round_activity(session, user, tz=settings.timezone())
    return snap


async def mines_start(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    bet_sparks: Any,
    mines_count: Any,
) -> dict[str, Any]:
    count = parse_strict_int(
        mines_count,
        field="mines_count",
        lo=min(MINES_ALLOWED_COUNTS),
        hi=max(MINES_ALLOWED_COUNTS),
    )
    if count not in MINES_ALLOWED_COUNTS:
        raise bad_request("BAD_MINES_COUNT", "Доступно мин: 1, 3, 5 или 10.", allowed=list(MINES_ALLOWED_COUNTS))
    bet = validate_bet(bet_sparks, max_mult_bps=MINES_MAX_MULT_BPS)

    user = await lock_user(session, user_id)
    ensure_playable(user)
    now = utcnow()
    existing = await session.scalar(
        select(GameRound)
        .where(GameRound.user_id == user_id, GameRound.game == "mines", GameRound.status == "active")
        .order_by(GameRound.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if existing is not None:
        snap = await _expire_mines_if_needed(session, settings, existing, user, now=now)
        if existing.status == "active":
            raise conflict(
                "MINES_ALREADY_ACTIVE",
                "Сначала заверши текущую партию Mines.",
                active_round_id=existing.id,
            )

    round_id = uuid.uuid4().hex
    await economy.debit_for_play(
        session,
        user_id,
        amount=bet,
        kind="bet_debit",
        idem=f"bet:{round_id}",
        ref_type="round",
        ref_id=round_id,
        meta={"game": "mines", "mines_count": count},
    )
    draw = await allocate_draw(session, user)
    cells = mines_cells(draw.ctx, count)
    mask = 0
    for cell in cells:
        mask |= 1 << cell
    expires_at = now + timedelta(seconds=settings.mines_round_ttl_sec)
    rnd = GameRound(
        id=round_id,
        user_id=user_id,
        game="mines",
        status="active",
        bet_sparks=bet,
        payout_sparks=0,
        mult_bps=0,
        params_json=json.dumps({"mines_count": count}),
        result_json="{}",
        mines_mask=mask,
        revealed_mask=0,
        safe_picks=0,
        server_seed_id=draw.ctx.seed_id,
        client_seed=draw.ctx.client_seed,
        nonce=draw.ctx.nonce,
        created_at=now,
        updated_at=now,
        expires_at=expires_at,
    )
    session.add(rnd)
    await session.flush()
    snap = await economy.wallet_snapshot(session, user_id)
    return {
        "round": serialize_round(rnd, public_hash=draw.public_hash),
        "wallet": snap.to_dict(),
    }


async def _load_mines_round(
    session: AsyncSession,
    user_id: int,
    round_id: str | None,
) -> GameRound:
    stmt: Select[tuple[GameRound]]
    if round_id:
        stmt = select(GameRound).where(GameRound.id == round_id, GameRound.user_id == user_id)
    else:
        stmt = (
            select(GameRound)
            .where(GameRound.user_id == user_id, GameRound.game == "mines", GameRound.status == "active")
            .order_by(GameRound.created_at.desc())
            .limit(1)
        )
    rnd = await session.scalar(stmt.with_for_update())
    if rnd is None:
        raise not_found("MINES_NOT_FOUND", "Активная партия Mines не найдена.")
    if rnd.game != "mines":
        raise bad_request("NOT_MINES_ROUND", "Этот раунд не относится к Mines.")
    return rnd


async def mines_state(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    round_id: str | None = None,
) -> dict[str, Any]:
    user = await lock_user(session, user_id)
    try:
        rnd = await _load_mines_round(session, user_id, round_id)
    except DomainError as exc:
        if round_id is None and exc.code == "MINES_NOT_FOUND":
            snap = await economy.wallet_snapshot(session, user_id)
            return {"round": None, "wallet": snap.to_dict()}
        raise
    snap = await _expire_mines_if_needed(session, settings, rnd, user, now=utcnow())
    if snap is None:
        snap = await economy.wallet_snapshot(session, user_id)
    public_hash = await _public_hash_for(session, rnd.server_seed_id)
    return {"round": serialize_round(rnd, public_hash=public_hash), "wallet": snap.to_dict()}


async def mines_reveal(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    round_id: Any,
    tile: Any,
) -> dict[str, Any]:
    if not isinstance(round_id, str) or len(round_id) != 32:
        raise bad_request("BAD_ROUND_ID", "Некорректный id раунда.")
    cell = parse_strict_int(tile, field="tile", lo=0, hi=MINES_GRID_SIZE - 1)
    user = await lock_user(session, user_id)
    ensure_playable(user)
    rnd = await _load_mines_round(session, user_id, round_id)
    now = utcnow()
    bit = 1 << cell
    was_revealed = bool(rnd.revealed_mask & bit)
    stored_before = json.loads(rnd.result_json)

    snap = await _expire_mines_if_needed(session, settings, rnd, user, now=now)
    if snap is not None:
        public_hash = await _public_hash_for(session, rnd.server_seed_id)
        return {
            "round": serialize_round(rnd, public_hash=public_hash),
            "wallet": snap.to_dict(),
            "expired": True,
        }

    if rnd.status != "active":
        if was_revealed or stored_before.get("busted_tile") == cell:
            snap = await economy.wallet_snapshot(session, user_id)
            public_hash = await _public_hash_for(session, rnd.server_seed_id)
            return {
                "round": serialize_round(rnd, public_hash=public_hash),
                "wallet": snap.to_dict(),
                "already_revealed": True,
            }
        raise conflict("ROUND_FINISHED", "Партия Mines уже завершена.", status=rnd.status)

    if was_revealed:
        snap = await economy.wallet_snapshot(session, user_id)
        public_hash = await _public_hash_for(session, rnd.server_seed_id)
        return {
            "round": serialize_round(rnd, public_hash=public_hash),
            "wallet": snap.to_dict(),
            "already_revealed": True,
        }

    rnd.revealed_mask |= bit
    rnd.updated_at = now
    if rnd.mines_mask & bit:
        await session.flush()
        snap = await _finish_mines(session, settings, rnd, user, busted_tile=cell, expired=False, now=now)
    else:
        rnd.safe_picks += 1
        params = json.loads(rnd.params_json)
        max_safe = MINES_GRID_SIZE - int(params["mines_count"])
        if rnd.safe_picks >= max_safe:
            await session.flush()
            snap = await _finish_mines(session, settings, rnd, user, busted_tile=None, expired=False, now=now)
        else:
            rnd.result_json = json.dumps({"revealed_safe": _mask_to_cells(rnd.revealed_mask & ~rnd.mines_mask)})
            await session.flush()
            snap = await economy.wallet_snapshot(session, user_id)

    public_hash = await _public_hash_for(session, rnd.server_seed_id)
    return {"round": serialize_round(rnd, public_hash=public_hash), "wallet": snap.to_dict()}


async def mines_cashout(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    round_id: Any,
) -> dict[str, Any]:
    if not isinstance(round_id, str) or len(round_id) != 32:
        raise bad_request("BAD_ROUND_ID", "Некорректный id раунда.")
    user = await lock_user(session, user_id)
    ensure_playable(user)
    rnd = await _load_mines_round(session, user_id, round_id)
    now = utcnow()
    snap = await _expire_mines_if_needed(session, settings, rnd, user, now=now)
    if snap is not None:
        public_hash = await _public_hash_for(session, rnd.server_seed_id)
        return {"round": serialize_round(rnd, public_hash=public_hash), "wallet": snap.to_dict(), "expired": True}

    if rnd.status in {"cashed", "expired_cashout"}:
        snap = await economy.wallet_snapshot(session, user_id)
        public_hash = await _public_hash_for(session, rnd.server_seed_id)
        return {
            "round": serialize_round(rnd, public_hash=public_hash),
            "wallet": snap.to_dict(),
            "already_cashed": True,
        }
    if rnd.status != "active":
        raise conflict("ROUND_NOT_CASHABLE", "Эту партию уже нельзя забрать.", status=rnd.status)
    if rnd.safe_picks < 1:
        raise conflict("OPEN_TILE_FIRST", "Открой хотя бы одну безопасную клетку перед кэшаутом.")

    await session.flush()
    snap = await _finish_mines(session, settings, rnd, user, busted_tile=None, expired=False, now=now)
    public_hash = await _public_hash_for(session, rnd.server_seed_id)
    return {"round": serialize_round(rnd, public_hash=public_hash), "wallet": snap.to_dict()}


async def sweep_expired_mines(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    batch_size: int = 100,
) -> int:
    now = utcnow()
    async with session_factory() as scan:
        ids = (
            await scan.scalars(
                select(GameRound.id)
                .where(GameRound.status == "active", GameRound.expires_at <= now)
                .order_by(GameRound.expires_at.asc())
                .limit(batch_size)
            )
        ).all()
    processed = 0
    for round_id in ids:
        async with session_factory.begin() as session:
            rnd = await session.get(GameRound, round_id, with_for_update=True)
            if rnd is None or rnd.status != "active":
                continue
            user = await lock_user(session, rnd.user_id)
            snap = await _expire_mines_if_needed(session, settings, rnd, user, now=utcnow())
            if snap is not None:
                processed += 1
    return processed


async def recent_rounds(session: AsyncSession, user_id: int, *, limit: int = 12) -> list[dict[str, Any]]:
    rounds = (
        await session.scalars(
            select(GameRound)
            .where(GameRound.user_id == user_id, GameRound.status != "active")
            .order_by(GameRound.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [serialize_round(rnd) for rnd in rounds]


async def active_mines_count(session: AsyncSession, user_id: int) -> int:
    return int(
        await session.scalar(
            select(func.count(GameRound.id)).where(
                GameRound.user_id == user_id,
                GameRound.game == "mines",
                GameRound.status == "active",
            )
        )
        or 0
    )
