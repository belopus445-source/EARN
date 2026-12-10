"""Atomic wallet mutations backed by an append-only ledger.

Concurrency contract:
- SQLite opens BEGIN IMMEDIATE (see db.py), serializing short wallet transactions.
- PostgreSQL locks the user row via SELECT ... FOR UPDATE before guarded UPDATE ... RETURNING.
Because the user row is locked first, clamped deltas (min/max) are computed as exact integers
in Python — no reliance on least/greatest, which SQLite 3.40 lacks.
Services flush; commit/rollback ownership stays at the request/command boundary.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop.catalog import BPS
from novadrop.errors import DomainError, conflict, forbidden, insufficient_funds
from novadrop.models import User, WalletTxn
from novadrop.timeutil import utcnow

MAX_CREDIT_SPARKS = 100_000_000  # 1,000,000 Stars per single credit — corruption ceiling
MAX_BALANCE_SPARKS = 10_000_000_000  # 100,000,000 Stars wallet ceiling


@dataclass(frozen=True, slots=True)
class WalletSnapshot:
    balance_sparks: int
    locked_sparks: int
    wager_remaining_sparks: int
    debt_sparks: int

    def to_dict(self) -> dict[str, int]:
        return {
            "balance_sparks": self.balance_sparks,
            "locked_sparks": self.locked_sparks,
            "wager_remaining_sparks": self.wager_remaining_sparks,
            "debt_sparks": self.debt_sparks,
        }


async def _lock_user(session: AsyncSession, user_id: int) -> User:
    user = await session.get(User, user_id, with_for_update=True)
    if user is None:
        raise conflict("USER_NOT_READY", "Пользователь ещё не синхронизирован.")
    return user


async def _apply_guarded(
    session: AsyncSession,
    *,
    user: User,
    delta_balance: int,
    delta_locked: int = 0,
    delta_wager_req: int = 0,
    delta_debt: int = 0,
    extra_values: dict[str, Any] | None = None,
    extra_where: Any = None,
    allow_blocked: bool = False,
    required_spend: int = 0,
) -> WalletSnapshot:
    new_balance = User.balance_sparks + delta_balance
    new_locked = User.locked_sparks + delta_locked
    new_wager = User.wager_remaining_sparks + delta_wager_req
    new_debt = User.debt_sparks + delta_debt

    values: dict[str, Any] = {
        "balance_sparks": new_balance,
        "locked_sparks": new_locked,
        "wager_remaining_sparks": new_wager,
        "debt_sparks": new_debt,
        "updated_at": utcnow(),
    }
    if extra_values:
        values.update(extra_values)

    stmt = (
        update(User)
        .where(User.tg_id == user.tg_id)
        .where(new_balance >= 0, new_balance <= MAX_BALANCE_SPARKS)
        .where(new_locked >= 0)
        .where(new_wager >= 0)
        .where(new_debt >= 0)
        .values(**values)
        .returning(
            User.balance_sparks,
            User.locked_sparks,
            User.wager_remaining_sparks,
            User.debt_sparks,
        )
    )
    if not allow_blocked:
        stmt = stmt.where(User.is_blocked.is_(False))
    if extra_where is not None:
        stmt = stmt.where(extra_where)

    await session.flush()
    row = (await session.execute(stmt)).first()
    if row is None:
        if user.is_blocked and not allow_blocked:
            raise forbidden("USER_BLOCKED", "Аккаунт ограничен оператором.")
        if required_spend > 0 and user.balance_sparks < required_spend:
            raise insufficient_funds(required_spend, user.balance_sparks)
        if delta_locked < 0 and user.locked_sparks + delta_locked < 0:
            raise conflict("LOCKED_FUNDS_RACE", "Сумма уже разблокирована другой операцией.")
        raise conflict("WALLET_GUARD", "Операция не прошла проверку кошелька — проверь условия и баланс.")

    snap = WalletSnapshot(*row)
    await session.refresh(user)
    return snap


async def _append_txn(
    session: AsyncSession,
    *,
    user_id: int,
    idem: str,
    kind: str,
    delta_balance: int,
    delta_locked: int,
    delta_wager_req: int,
    delta_debt: int,
    snap: WalletSnapshot,
    ref_type: str = "",
    ref_id: str = "",
    meta: dict[str, Any] | None = None,
) -> WalletTxn:
    txn = WalletTxn(
        user_id=user_id,
        idempotency_key=idem[:160],
        kind=kind,
        delta_balance=delta_balance,
        delta_locked=delta_locked,
        delta_wager_req=delta_wager_req,
        delta_debt=delta_debt,
        balance_after=snap.balance_sparks,
        locked_after=snap.locked_sparks,
        wager_after=snap.wager_remaining_sparks,
        debt_after=snap.debt_sparks,
        reference_type=ref_type[:40],
        reference_id=ref_id[:96],
        meta_json=json.dumps(meta or {}, ensure_ascii=False, separators=(",", ":"))[:4000],
        created_at=utcnow(),
    )
    session.add(txn)
    try:
        await session.flush()
    except IntegrityError as exc:
        # Aborts the enclosing transaction; unique idempotency_key means this op already ran.
        raise conflict("DUPLICATE_LEDGER_OP", "Операция кошелька уже проведена.", key=idem) from exc
    return txn


def wager_with_multiplier(amount: int, mult_bps: int) -> int:
    return max(0, amount * mult_bps // BPS)


async def credit(
    session: AsyncSession,
    user_id: int,
    *,
    amount: int,
    kind: str,
    idem: str | None = None,
    wager_req: int = 0,
    ref_type: str = "",
    ref_id: str = "",
    meta: dict[str, Any] | None = None,
    allow_blocked: bool = True,
) -> WalletSnapshot:
    if isinstance(amount, bool) or not isinstance(amount, int) or not 0 <= amount <= MAX_CREDIT_SPARKS:
        raise DomainError("BAD_CREDIT_AMOUNT", "Недопустимая сумма начисления.", status=400)
    if wager_req < 0 or wager_req > MAX_CREDIT_SPARKS * 10:
        raise DomainError("BAD_WAGER_REQ", "Недопустимое условие оборота.", status=400)
    user = await _lock_user(session, user_id)
    if amount == 0 and wager_req == 0:
        return WalletSnapshot(
            user.balance_sparks,
            user.locked_sparks,
            user.wager_remaining_sparks,
            user.debt_sparks,
        )
    key = idem or f"{kind}:{ref_id}:{uuid.uuid4().hex[:12]}"
    snap = await _apply_guarded(
        session,
        user=user,
        delta_balance=amount,
        delta_wager_req=wager_req,
        allow_blocked=allow_blocked,
    )
    await _append_txn(
        session,
        user_id=user_id,
        idem=key,
        kind=kind,
        delta_balance=amount,
        delta_locked=0,
        delta_wager_req=wager_req,
        delta_debt=0,
        snap=snap,
        ref_type=ref_type,
        ref_id=ref_id,
        meta=meta,
    )
    return snap


async def debit_for_play(
    session: AsyncSession,
    user_id: int,
    *,
    amount: int,
    kind: str,
    idem: str,
    ref_type: str,
    ref_id: str,
    meta: dict[str, Any] | None = None,
) -> WalletSnapshot:
    if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < amount <= MAX_CREDIT_SPARKS:
        raise DomainError("BAD_BET", "Недопустимая сумма ставки.", status=400)
    user = await _lock_user(session, user_id)
    if user.is_blocked:
        raise forbidden("USER_BLOCKED", "Аккаунт ограничен оператором.")
    if user.debt_sparks > 0:
        raise conflict(
            "DEBT_ACTIVE",
            "Есть удержание после возврата Stars — пополни баланс для погашения.",
            debt_sparks=user.debt_sparks,
        )
    if user.balance_sparks < amount:
        raise insufficient_funds(amount, user.balance_sparks)

    cleared = min(amount, user.wager_remaining_sparks)
    snap = await _apply_guarded(
        session,
        user=user,
        delta_balance=-amount,
        delta_wager_req=-cleared,
        extra_values={"total_wagered_sparks": User.total_wagered_sparks + amount},
        extra_where=User.debt_sparks == 0,
        required_spend=amount,
    )
    await _append_txn(
        session,
        user_id=user_id,
        idem=idem,
        kind=kind,
        delta_balance=-amount,
        delta_locked=0,
        delta_wager_req=-cleared,
        delta_debt=0,
        snap=snap,
        ref_type=ref_type,
        ref_id=ref_id,
        meta=meta,
    )
    return snap


async def settle_payout(
    session: AsyncSession,
    user_id: int,
    *,
    bet_sparks: int,
    payout_sparks: int,
    mult_bps: int,
    kind: str,
    idem: str,
    ref_type: str,
    ref_id: str,
    meta: dict[str, Any] | None = None,
) -> WalletSnapshot:
    if payout_sparks < 0:
        raise ValueError("negative payout")
    user = await _lock_user(session, user_id)
    net_win = max(0, payout_sparks - bet_sparks)
    extra = {
        "total_won_sparks": User.total_won_sparks + payout_sparks,
        "rounds_settled": User.rounds_settled + 1,
        "best_win_sparks": max(user.best_win_sparks, net_win),
        "best_mult_bps": max(user.best_mult_bps, mult_bps if payout_sparks > bet_sparks else 0),
    }
    snap = await _apply_guarded(
        session,
        user=user,
        delta_balance=payout_sparks,
        extra_values=extra,
        allow_blocked=True,
    )
    if payout_sparks > 0:
        await _append_txn(
            session,
            user_id=user_id,
            idem=idem,
            kind=kind,
            delta_balance=payout_sparks,
            delta_locked=0,
            delta_wager_req=0,
            delta_debt=0,
            snap=snap,
            ref_type=ref_type,
            ref_id=ref_id,
            meta=meta,
        )
    return snap


async def hold_for_payout(
    session: AsyncSession,
    user_id: int,
    *,
    amount: int,
    idem: str,
    payout_id: str,
) -> WalletSnapshot:
    user = await _lock_user(session, user_id)
    if user.is_blocked:
        raise forbidden("USER_BLOCKED", "Аккаунт ограничен оператором.")
    if user.balance_sparks < amount:
        raise insufficient_funds(amount, user.balance_sparks)
    if user.debt_sparks > 0:
        raise conflict("DEBT_ACTIVE", "Выплаты закрыты до погашения удержания.", debt_sparks=user.debt_sparks)
    if user.wager_remaining_sparks > 0:
        raise conflict(
            "WAGER_INCOMPLETE",
            "Не выполнен минимальный оборот перед выплатой.",
            wager_remaining_sparks=user.wager_remaining_sparks,
        )
    snap = await _apply_guarded(
        session,
        user=user,
        delta_balance=-amount,
        delta_locked=amount,
        extra_where=(User.debt_sparks == 0) & (User.wager_remaining_sparks == 0),
        required_spend=amount,
    )
    await _append_txn(
        session,
        user_id=user_id,
        idem=idem,
        kind="payout_hold",
        delta_balance=-amount,
        delta_locked=amount,
        delta_wager_req=0,
        delta_debt=0,
        snap=snap,
        ref_type="payout",
        ref_id=payout_id,
    )
    return snap


async def release_or_burn_hold(
    session: AsyncSession,
    user_id: int,
    *,
    amount: int,
    approve: bool,
    payout_id: str,
) -> WalletSnapshot:
    user = await _lock_user(session, user_id)
    if approve:
        snap = await _apply_guarded(
            session,
            user=user,
            delta_balance=0,
            delta_locked=-amount,
            extra_values={"total_withdrawn_sparks": User.total_withdrawn_sparks + amount},
            allow_blocked=True,
        )
        kind, d_bal = "payout_paid", 0
    else:
        snap = await _apply_guarded(
            session,
            user=user,
            delta_balance=amount,
            delta_locked=-amount,
            allow_blocked=True,
        )
        kind, d_bal = "payout_release", amount
    await _append_txn(
        session,
        user_id=user_id,
        idem=f"payout:{'approve' if approve else 'release'}:{payout_id}",
        kind=kind,
        delta_balance=d_bal,
        delta_locked=-amount,
        delta_wager_req=0,
        delta_debt=0,
        snap=snap,
        ref_type="payout",
        ref_id=payout_id,
    )
    return snap


async def topup_with_debt_offset(
    session: AsyncSession,
    user_id: int,
    *,
    base_sparks: int,
    wager_req: int,
    charge_id: str,
    pack_id: str,
) -> tuple[WalletSnapshot, int]:
    """Credit Stars top-up; any active refund debt is repaid first from base_sparks."""
    user = await _lock_user(session, user_id)
    repaid = min(base_sparks, user.debt_sparks)
    snap = await _apply_guarded(
        session,
        user=user,
        delta_balance=base_sparks - repaid,
        delta_debt=-repaid,
        delta_wager_req=wager_req,
        extra_values={"total_deposited_sparks": User.total_deposited_sparks + base_sparks},
        allow_blocked=True,
    )
    await _append_txn(
        session,
        user_id=user_id,
        idem=f"topup:{charge_id}",
        kind="topup",
        delta_balance=base_sparks - repaid,
        delta_locked=0,
        delta_wager_req=wager_req,
        delta_debt=-repaid,
        snap=snap,
        ref_type="star_payment",
        ref_id=charge_id,
        meta={"pack_id": pack_id, "gross_base_sparks": base_sparks, "debt_repaid_sparks": repaid},
    )
    return snap, repaid


async def record_refund_reversal(
    session: AsyncSession,
    user_id: int,
    *,
    total_sparks: int,
    charge_id: str,
) -> tuple[WalletSnapshot, int]:
    """Reverse a refunded charge up to available balance; any shortfall becomes debt_sparks."""
    if total_sparks <= 0:
        raise ValueError("total_sparks must be positive")
    user = await _lock_user(session, user_id)
    taken = min(total_sparks, user.balance_sparks)
    shortfall = total_sparks - taken
    snap = await _apply_guarded(
        session,
        user=user,
        delta_balance=-taken,
        delta_debt=shortfall,
        extra_values={"total_deposited_sparks": max(0, user.total_deposited_sparks - total_sparks)},
        allow_blocked=True,
    )
    await _append_txn(
        session,
        user_id=user_id,
        idem=f"refund:{charge_id}",
        kind="refund_debit",
        delta_balance=-taken,
        delta_locked=0,
        delta_wager_req=0,
        delta_debt=shortfall,
        snap=snap,
        ref_type="star_payment",
        ref_id=charge_id,
        meta={"reversed_sparks": taken, "deficit_sparks": shortfall, "charge_total_sparks": total_sparks},
    )
    return snap, shortfall


async def wallet_snapshot(session: AsyncSession, user_id: int) -> WalletSnapshot:
    stmt = select(
        User.balance_sparks,
        User.locked_sparks,
        User.wager_remaining_sparks,
        User.debt_sparks,
    ).where(User.tg_id == user_id)
    row = (await session.execute(stmt)).first()
    if row is None:
        return WalletSnapshot(0, 0, 0, 0)
    return WalletSnapshot(*row)
