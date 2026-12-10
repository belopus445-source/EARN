"""Tasks, promo codes, leaderboards and wallet history."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop import economy
from novadrop.catalog import BONUS_WAGER_MULT_BPS, MIN_BET_SPARKS, TASKS, TaskDef
from novadrop.config import Settings
from novadrop.errors import bad_request, bot_unavailable, conflict, not_found
from novadrop.models import PromoCode, PromoRedemption, TaskClaim, User, WalletTxn
from novadrop.security import normalize_promo_code
from novadrop.services.games import parse_strict_int
from novadrop.services.users import ensure_playable, lock_user
from novadrop.timeutil import ensure_utc, local_day, to_iso, utcnow

ChannelChecker = Callable[[int], Awaitable[bool]]
TX_REF_RE = re.compile(r"[A-Za-z0-9+/=_:.-]{3,128}")


def _period_key(task: TaskDef, settings: Settings) -> str:
    if task.period == "once":
        return "once"
    return local_day(utcnow(), settings.timezone()).isoformat()


async def _claimed_map(session: AsyncSession, user_id: int) -> set[tuple[str, str]]:
    rows = await session.execute(
        select(TaskClaim.task_id, TaskClaim.period_key).where(TaskClaim.user_id == user_id)
    )
    return {(str(tid), str(pkey)) for tid, pkey in rows.all()}


def _task_progress(task: TaskDef, user: User, settings: Settings) -> int:
    today = local_day(utcnow(), settings.timezone())
    if task.id == "daily_entry":
        return 1 if user.last_seen_date == today else 0
    if task.id == "play_3":
        return min(task.target, user.daily_rounds_count if user.daily_rounds_date == today else 0)
    if task.id == "invite_1":
        return min(task.target, user.referrals_activated)
    if task.id == "subscribe_channel":
        return 1 if user.channel_verified_at is not None else 0
    return 0


async def tasks_view(session: AsyncSession, settings: Settings, user: User) -> list[dict[str, Any]]:
    claimed = await _claimed_map(session, user.tg_id)
    result: list[dict[str, Any]] = []
    for task in TASKS.values():
        if task.needs_channel and not settings.required_channel:
            continue
        pkey = _period_key(task, settings)
        is_claimed = (task.id, pkey) in claimed
        progress = _task_progress(task, user, settings)
        result.append(
            {
                "id": task.id,
                "title": task.title,
                "description": task.description,
                "reward_sparks": task.reward_sparks,
                "period": task.period,
                "target": task.target,
                "progress": progress,
                "claimed": is_claimed,
                "can_claim": (progress >= task.target or task.needs_channel) and not is_claimed,
                "needs_channel": task.needs_channel,
                "channel_url": settings.channel_link() if task.needs_channel else "",
                "min_bet_sparks": MIN_BET_SPARKS if task.id == "play_3" else None,
            }
        )
    return result


async def claim_task(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    task_id: Any,
    channel_checker: ChannelChecker | None = None,
) -> dict[str, Any]:
    if not isinstance(task_id, str) or task_id not in TASKS:
        raise not_found("TASK_NOT_FOUND", "Задание не найдено.")
    task = TASKS[task_id]
    user = await lock_user(session, user_id)
    ensure_playable(user)
    now = utcnow()
    pkey = local_day(now, settings.timezone()).isoformat() if task.period == "daily" else "once"

    existing = await session.scalar(
        select(TaskClaim.id).where(
            TaskClaim.user_id == user_id,
            TaskClaim.task_id == task.id,
            TaskClaim.period_key == pkey,
        )
    )
    if existing is not None:
        raise conflict("TASK_ALREADY_CLAIMED", "Награда за это задание уже получена.")

    if task.needs_channel:
        if not settings.required_channel:
            raise not_found("TASK_DISABLED", "Канал не подключён.")
        if user.channel_verified_at is None:
            if channel_checker is None:
                raise bot_unavailable()
            subscribed = await channel_checker(user_id)
            if not subscribed:
                raise conflict(
                    "CHANNEL_NOT_SUBSCRIBED",
                    "Подписка не найдена — подпишись и нажми ещё раз.",
                    channel_url=settings.channel_link(),
                )
            user.channel_verified_at = now
    elif _task_progress(task, user, settings) < task.target:
        raise conflict(
            "TASK_INCOMPLETE",
            "Условия задания ещё не выполнены.",
            progress=_task_progress(task, user, settings),
            target=task.target,
        )

    claim = TaskClaim(
        user_id=user_id,
        task_id=task.id,
        period_key=pkey,
        reward_sparks=task.reward_sparks,
        created_at=now,
    )
    session.add(claim)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise conflict("TASK_ALREADY_CLAIMED", "Награда за это задание уже получена.") from exc

    snap = await economy.credit(
        session,
        user_id,
        amount=task.reward_sparks,
        kind="task_reward",
        idem=f"task:{user_id}:{task.id}:{pkey}",
        wager_req=economy.wager_with_multiplier(task.reward_sparks, BONUS_WAGER_MULT_BPS),
        ref_type="task",
        ref_id=f"{task.id}:{pkey}",
    )
    return {
        "task_id": task.id,
        "reward_sparks": task.reward_sparks,
        "wallet": snap.to_dict(),
        "tasks": await tasks_view(session, settings, user),
    }


async def redeem_promo(
    session: AsyncSession,
    *,
    user_id: int,
    raw_code: Any,
) -> dict[str, Any]:
    code = normalize_promo_code(raw_code)
    now = utcnow()
    user = await lock_user(session, user_id)
    ensure_playable(user)
    promo = await session.get(PromoCode, code, with_for_update=True)
    if promo is None or not promo.is_active:
        raise not_found("PROMO_NOT_FOUND", "Промокод не найден или отключён.")
    if promo.expires_at is not None and ensure_utc(promo.expires_at) <= now:
        raise conflict("PROMO_EXPIRED", "Срок действия промокода истёк.")
    already = await session.scalar(
        select(PromoRedemption.id).where(
            PromoRedemption.code == code,
            PromoRedemption.user_id == user_id,
        )
    )
    if already is not None:
        raise conflict("PROMO_ALREADY_USED", "Ты уже активировал этот промокод.")
    if user.total_wagered_sparks < promo.min_wagered_sparks:
        raise conflict(
            "PROMO_WAGER_GATE",
            "Промокод доступен после минимального оборота.",
            min_wagered_sparks=promo.min_wagered_sparks,
            total_wagered_sparks=user.total_wagered_sparks,
        )

    bumped = await session.execute(
        update(PromoCode)
        .where(
            PromoCode.code == code,
            PromoCode.is_active.is_(True),
            PromoCode.used_count < PromoCode.max_uses,
        )
        .values(used_count=PromoCode.used_count + 1)
    )
    if bumped.rowcount != 1:
        raise conflict("PROMO_EXHAUSTED", "Лимит активаций промокода исчерпан.")

    redemption = PromoRedemption(code=code, user_id=user_id, sparks=promo.reward_sparks, created_at=now)
    session.add(redemption)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise conflict("PROMO_ALREADY_USED", "Ты уже активировал этот промокод.") from exc

    snap = await economy.credit(
        session,
        user_id,
        amount=promo.reward_sparks,
        kind="promo",
        idem=f"promo:{code}:{user_id}",
        wager_req=economy.wager_with_multiplier(promo.reward_sparks, BONUS_WAGER_MULT_BPS),
        ref_type="promo",
        ref_id=code,
    )
    return {"code": code, "reward_sparks": promo.reward_sparks, "wallet": snap.to_dict()}


async def create_promo(
    session: AsyncSession,
    *,
    actor_id: int,
    raw_code: Any,
    reward_sparks: Any,
    max_uses: Any,
    min_wagered_sparks: Any = 0,
    expires_in_hours: Any = None,
) -> PromoCode:
    code = normalize_promo_code(raw_code)
    reward = parse_strict_int(reward_sparks, field="reward_sparks", lo=100, hi=1_000_000)
    uses = parse_strict_int(max_uses, field="max_uses", lo=1, hi=100_000)
    min_wager = parse_strict_int(min_wagered_sparks, field="min_wagered_sparks", lo=0, hi=10_000_000)
    expires_at = None
    if expires_in_hours is not None:
        hours = parse_strict_int(expires_in_hours, field="expires_in_hours", lo=1, hi=24 * 90)
        expires_at = utcnow() + timedelta(hours=hours)
    existing = await session.get(PromoCode, code)
    if existing is not None:
        raise conflict("PROMO_EXISTS", "Такой промокод уже существует.")
    promo = PromoCode(
        code=code,
        reward_sparks=reward,
        max_uses=uses,
        min_wagered_sparks=min_wager,
        expires_at=expires_at,
        created_by=actor_id,
        created_at=utcnow(),
    )
    session.add(promo)
    await session.flush()
    return promo


async def leaderboard(
    session: AsyncSession,
    *,
    board: str,
    viewer: User,
    limit: int = 20,
) -> dict[str, Any]:
    if board not in {"wins", "wager", "refs"}:
        raise bad_request("BAD_BOARD", "board: wins, wager или refs.")
    bounded_limit = max(1, min(50, limit))
    if board == "wins":
        metric = User.best_win_sparks
        where = User.best_win_sparks > 0
        viewer_value = viewer.best_win_sparks
    elif board == "wager":
        metric = User.total_wagered_sparks
        where = User.total_wagered_sparks > 0
        viewer_value = viewer.total_wagered_sparks
    else:
        metric = User.referrals_activated
        where = User.referrals_activated > 0
        viewer_value = viewer.referrals_activated

    rows = (
        await session.execute(
            select(User.tg_id, User.first_name, User.username, metric.label("metric"))
            .where(where, User.is_blocked.is_(False))
            .order_by(metric.desc(), User.tg_id.asc())
            .limit(bounded_limit)
        )
    ).all()
    better = int(
        await session.scalar(
            select(func.count(User.tg_id)).where(
                User.is_blocked.is_(False),
                or_(metric > viewer_value, (metric == viewer_value) & (User.tg_id < viewer.tg_id) & where),
            )
        )
        or 0
    )
    rank = better + 1 if viewer_value > 0 else None
    entries = [
        {
            "rank": idx + 1,
            "player": _public_name(first_name, tg_id),
            "value": int(value),
            "is_me": tg_id == viewer.tg_id,
        }
        for idx, (tg_id, first_name, _username, value) in enumerate(rows)
    ]
    return {
        "board": board,
        "metric": "sparks" if board != "refs" else "activated_referrals",
        "entries": entries,
        "me": {"rank": rank, "value": int(viewer_value), "player": _public_name(viewer.first_name, viewer.tg_id)},
    }


def _public_name(first_name: str, tg_id: int) -> str:
    clean = first_name.strip()
    if clean:
        return f"{clean[0]}***{str(tg_id)[-2:]}"
    return f"Игрок #{str(tg_id)[-4:]}"


async def wallet_history(
    session: AsyncSession,
    user_id: int,
    *,
    limit: int = 25,
) -> list[dict[str, Any]]:
    txns = (
        await session.scalars(
            select(WalletTxn)
            .where(WalletTxn.user_id == user_id)
            .order_by(WalletTxn.id.desc())
            .limit(max(1, min(100, limit)))
        )
    ).all()
    return [
        {
            "id": txn.id,
            "kind": txn.kind,
            "delta_balance": txn.delta_balance,
            "delta_locked": txn.delta_locked,
            "delta_wager_req": txn.delta_wager_req,
            "balance_after": txn.balance_after,
            "reference_type": txn.reference_type,
            "reference_id": txn.reference_id,
            "created_at": to_iso(txn.created_at),
        }
        for txn in txns
    ]


def valid_tx_ref(raw: str) -> bool:
    return bool(TX_REF_RE.fullmatch(raw.strip()))
