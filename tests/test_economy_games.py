from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from conftest import create_user, make_settings
from sqlalchemy import func, select

from novadrop import economy
from novadrop.catalog import apply_multiplier, mines_multiplier_bps
from novadrop.errors import DomainError
from novadrop.models import GameRound, User, WalletTxn
from novadrop.services import games, seeds, users
from novadrop.timeutil import utcnow


async def _balances(sf, tg_id: int) -> tuple[int, int, int, int]:
    async with sf() as s:
        row = (
            await s.execute(
                select(
                    User.balance_sparks,
                    User.locked_sparks,
                    User.wager_remaining_sparks,
                    User.debt_sparks,
                ).where(User.tg_id == tg_id)
            )
        ).one()
        return tuple(int(x) for x in row)  # type: ignore[return-value]


async def test_insufficient_funds_rolls_back_and_rejects_bool(db, settings) -> None:
    await create_user(db, settings, 101, balance_sparks=500, wager_sparks=1500)
    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await economy.debit_for_play(
                s, 101, amount=600, kind="bet_debit", idem="bet:x", ref_type="round", ref_id="x"
            )
    assert exc.value.code == "INSUFFICIENT_FUNDS"
    assert await _balances(db, 101) == (500, 0, 1500, 0)
    async with db() as s:
        assert await s.scalar(select(func.count(WalletTxn.id))) == 1  # only seed credit

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await games.play_dice(s, settings, user_id=101, bet_sparks=True, chance=50, direction="under")
    assert exc.value.code == "BAD_NUMBER"


async def test_concurrent_debits_never_go_negative_and_ledger_matches(db, settings) -> None:
    await create_user(db, settings, 102, balance_sparks=6500, wager_sparks=20_000)

    async def attempt(i: int) -> str:
        try:
            async with db.begin() as s:
                await economy.debit_for_play(
                    s,
                    102,
                    amount=1000,
                    kind="bet_debit",
                    idem=f"bet:conc:{i}",
                    ref_type="round",
                    ref_id=f"conc_{i}",
                )
                return "ok"
        except DomainError as exc:
            return exc.code

    results = await asyncio.gather(*(attempt(i) for i in range(10)))
    ok_count = results.count("ok")
    insuff = results.count("INSUFFICIENT_FUNDS")
    assert ok_count == 6, results
    assert insuff == 4, results

    bal, locked, wager, debt = await _balances(db, 102)
    assert (bal, locked, debt) == (500, 0, 0)
    assert wager == 20_000 - ok_count * 1000
    async with db() as s:
        debits = (
            await s.scalars(select(WalletTxn).where(WalletTxn.user_id == 102, WalletTxn.kind == "bet_debit"))
        ).all()
        txns = (await s.scalars(select(WalletTxn).where(WalletTxn.user_id == 102).order_by(WalletTxn.id))).all()
    assert len(debits) == ok_count
    assert sum(t.delta_balance for t in txns) == bal
    running = 0
    for t in txns:
        running += t.delta_balance
        assert t.balance_after == running


async def test_mines_lifecycle_double_cashout_and_fairness_verification(db, settings) -> None:
    await create_user(db, settings, 103, balance_sparks=20_000)
    async with db.begin() as s:
        started = await games.mines_start(s, settings, user_id=103, bet_sparks=1000, mines_count=3)
    rid = started["round"]["id"]
    assert started["round"]["mines"]["mines"] is None
    assert started["wallet"]["balance_sparks"] == 19_000

    # Second start while active -> conflict, no extra debit.
    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await games.mines_start(s, settings, user_id=103, bet_sparks=1000, mines_count=3)
    assert exc.value.code == "MINES_ALREADY_ACTIVE"

    async with db() as s:
        rnd_db = await s.get(GameRound, rid)
        safe_cell = next(c for c in range(25) if not (rnd_db.mines_mask & (1 << c)))
        mine_cell = next(c for c in range(25) if rnd_db.mines_mask & (1 << c))

    async with db.begin() as s:
        step = await games.mines_reveal(s, settings, user_id=103, round_id=rid, tile=safe_cell)
    assert step["round"]["status"] == "active"
    assert step["round"]["mines"]["safe_picks"] == 1
    assert step["round"]["mines"]["mines"] is None

    # Idempotent same-tile retry.
    async with db.begin() as s:
        again = await games.mines_reveal(s, settings, user_id=103, round_id=rid, tile=safe_cell)
    assert again["already_revealed"] is True

    # Client seed change blocked mid-round; seed rotation blocked while active Mines exists.
    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            user = await users.lock_user(s, 103)
            await users.change_client_seed(s, user, "new-client-seed-1")
    assert exc.value.code == "MINES_ACTIVE"
    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await seeds.rotate_seed(s, actor_id=9001)
    assert exc.value.code == "ACTIVE_ROUNDS_ON_SEED"

    expected_mult = mines_multiplier_bps(3, 1)
    expected_pay = apply_multiplier(1000, expected_mult)
    async with db.begin() as s:
        cashed = await games.mines_cashout(s, settings, user_id=103, round_id=rid)
    assert cashed["round"]["status"] == "cashed"
    assert cashed["round"]["payout_sparks"] == expected_pay
    assert len(cashed["round"]["mines"]["mines"]) == 3
    assert cashed["wallet"]["balance_sparks"] == 19_000 + expected_pay

    async with db.begin() as s:
        replay = await games.mines_cashout(s, settings, user_id=103, round_id=rid)
    assert replay["already_cashed"] is True
    assert replay["wallet"]["balance_sparks"] == 19_000 + expected_pay

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await games.mines_reveal(s, settings, user_id=103, round_id=rid, tile=mine_cell)
    assert exc.value.code == "ROUND_FINISHED"

    # Dice + wheel + rotation -> independent verification passes.
    async with db.begin() as s:
        await games.play_dice(s, settings, user_id=103, bet_sparks=500, chance=50, direction="under")
        await games.play_wheel(s, settings, user_id=103, bet_sparks=500, mode="balanced")
    async with db.begin() as s:
        rotation = await seeds.rotate_seed(s, actor_id=9001)
    assert rotation["revealed"]["seed_id"] != rotation["active"]["seed_id"]

    async with db() as s:
        rounds = await games.recent_rounds(s, 103, limit=10)
        assert len(rounds) == 3
        for r in rounds:
            verdict = await seeds.verify_player_artifact(s, user_id=103, kind="round", object_id=r["id"])
            assert verdict["verified"] is True, verdict

    # Active-seed round cannot be verified until its seed rotates.
    async with db.begin() as s:
        await games.play_dice(s, settings, user_id=103, bet_sparks=100, chance=50, direction="over")
    async with db() as s:
        fresh = (await games.recent_rounds(s, 103, limit=1))[0]
    with pytest.raises(DomainError) as exc:
        async with db() as s:
            await seeds.verify_player_artifact(s, user_id=103, kind="round", object_id=fresh["id"])
    assert exc.value.code == "SEED_NOT_REVEALED"


async def test_mines_bust_and_expiry_sweep_paths(db, settings) -> None:
    await create_user(db, settings, 104, balance_sparks=10_000)
    short = make_settings(settings, mines_round_ttl_sec=60)

    # Direct mine hit busts immediately.
    async with db.begin() as s:
        r1 = (await games.mines_start(s, short, user_id=104, bet_sparks=500, mines_count=5))["round"]
        row = await s.get(GameRound, r1["id"])
        mine = next(c for c in range(25) if row.mines_mask & (1 << c))
        bust = await games.mines_reveal(s, short, user_id=104, round_id=r1["id"], tile=mine)
    assert bust["round"]["status"] == "busted"
    assert bust["round"]["payout_sparks"] == 0

    # Expiry with >=1 safe pick auto-cashes out at exact multiplier.
    async with db.begin() as s:
        r2 = (await games.mines_start(s, short, user_id=104, bet_sparks=500, mines_count=1))["round"]
        row = await s.get(GameRound, r2["id"])
        safe = next(c for c in range(25) if not row.mines_mask & (1 << c))
        await games.mines_reveal(s, short, user_id=104, round_id=r2["id"], tile=safe)
        row.expires_at = utcnow() - timedelta(seconds=1)
        await s.flush()

    swept = await games.sweep_expired_mines(db, short)
    assert swept == 1
    async with db() as s:
        row = await s.get(GameRound, r2["id"])
        assert row.status == "expired_cashout"
        assert row.payout_sparks == apply_multiplier(500, mines_multiplier_bps(1, 1))

    # Expiry with zero picks forfeits stake; seed rotation refuses while 0-pick active round exists,
    # then succeeds after sweep.
    async with db.begin() as s:
        r3 = (await games.mines_start(s, short, user_id=104, bet_sparks=500, mines_count=10))["round"]
        row = await s.get(GameRound, r3["id"])
        row.expires_at = utcnow() - timedelta(seconds=2)
        await s.flush()
    assert await games.sweep_expired_mines(db, short) == 1
    async with db() as s:
        row = await s.get(GameRound, r3["id"])
        assert row.status == "expired_bust"
        assert row.payout_sparks == 0

    async with db.begin() as s:
        rotated = await seeds.rotate_seed(s, actor_id=9001)
    assert rotated["active"]["seed_id"] > rotated["revealed"]["seed_id"]
    async with db() as s:
        for rid in (r1["id"], r2["id"], r3["id"]):
            verdict = await seeds.verify_player_artifact(s, user_id=104, kind="round", object_id=rid)
            assert verdict["verified"] is True


async def test_full_safe_board_auto_cashes(db, settings) -> None:
    await create_user(db, settings, 105, balance_sparks=5_000)
    async with db.begin() as s:
        rnd = (await games.mines_start(s, settings, user_id=105, bet_sparks=200, mines_count=1))["round"]
        row = await s.get(GameRound, rnd["id"])
        mine_cell = (row.mines_mask.bit_length() - 1)
        for cell in range(25):
            if cell == mine_cell:
                continue
            step = await games.mines_reveal(s, settings, user_id=105, round_id=rnd["id"], tile=cell)
        assert step["round"]["status"] == "cashed"
        assert step["round"]["mines"]["safe_picks"] == 24
        assert step["round"]["payout_sparks"] == apply_multiplier(200, mines_multiplier_bps(1, 24))
