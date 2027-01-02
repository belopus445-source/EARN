from __future__ import annotations

from datetime import timedelta

import pytest
from conftest import create_user, make_settings

from novadrop.catalog import CASES, DAILY_CASH_MIN_WAGER_SPARKS, REF_ACTIVATION_BONUS_SPARKS
from novadrop.errors import DomainError
from novadrop.services import cases, games, inventory, progression, seeds, users
from novadrop.timeutil import local_day, utcnow


async def test_daily_streak_shield_and_day7_cash_gate(db, settings) -> None:
    await create_user(db, settings, 201)
    tz = settings.timezone()

    async with db.begin() as s:
        d1 = await cases.claim_daily_case(s, settings, user_id=201)
    assert d1["daily"]["streak"] == 1
    assert d1["reward_breakdown"]["cash_sparks"] == 0

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await cases.claim_daily_case(s, settings, user_id=201)
    assert exc.value.code == "DAILY_ALREADY_CLAIMED"

    # Day 2 continues streak.
    async with db.begin() as s:
        u = await users.lock_user(s, 201)
        u.last_daily_date = local_day(utcnow(), tz) - timedelta(days=1)
        await s.flush()
        d2 = await cases.claim_daily_case(s, settings, user_id=201)
    assert d2["daily"]["streak"] == 2

    # Miss one day with a shield -> shield consumed, streak preserved to 3.
    async with db.begin() as s:
        u = await users.lock_user(s, 201)
        u.last_daily_date = local_day(utcnow(), tz) - timedelta(days=2)
        await inventory.grant_item(s, 201, "streak_shield", 1)
        await s.flush()
        d3 = await cases.claim_daily_case(s, settings, user_id=201)
    assert d3["daily"]["streak"] == 3
    assert d3["opening"]["shield_used"] is True
    assert d3["daily"]["shields"] == 0

    # Advance to day 7 without lifetime wager: cash part converts into bonus + guaranteed shard.
    async with db.begin() as s:
        u = await users.lock_user(s, 201)
        u.last_daily_date = local_day(utcnow(), tz) - timedelta(days=1)
        u.daily_streak = 6
        u.total_wagered_sparks = 0
        await s.flush()
        d7_farm = await cases.claim_daily_case(s, settings, user_id=201)
    assert d7_farm["reward_breakdown"]["streak_day"] == 7
    assert d7_farm["reward_breakdown"]["cash_sparks"] == 0
    assert d7_farm["reward_breakdown"]["item_id"] == "nova_shard"

    # Verified player with >=50 Stars lifetime wager receives day-7 cash part separately.
    await create_user(db, settings, 202)
    async with db.begin() as s:
        u = await users.lock_user(s, 202)
        u.last_daily_date = local_day(utcnow(), tz) - timedelta(days=1)
        u.daily_streak = 6
        u.total_wagered_sparks = DAILY_CASH_MIN_WAGER_SPARKS
        await s.flush()
        d7_real = await cases.claim_daily_case(s, settings, user_id=202)
    assert d7_real["reward_breakdown"]["cash_sparks"] == 200
    assert d7_real["daily"]["streak"] == 7

    # Miss >=3 days resets streak.
    async with db.begin() as s:
        u = await users.lock_user(s, 202)
        u.last_daily_date = local_day(utcnow(), tz) - timedelta(days=4)
        await s.flush()
        reset = await cases.claim_daily_case(s, settings, user_id=202)
    assert reset["daily"]["streak"] == 1

    async with db.begin() as s:
        await seeds.rotate_seed(s, actor_id=9001)
    async with db() as s:
        for op in await cases.recent_case_opens(s, 201, limit=10):
            verdict = await seeds.verify_player_artifact(s, user_id=201, kind="case", object_id=op["id"])
            assert verdict["verified"] is True


async def test_paid_case_token_craft_and_verification(db, settings) -> None:
    await create_user(db, settings, 203, balance_sparks=CASES["spark"].price_sparks)
    async with db.begin() as s:
        opened = await cases.open_paid_case(s, settings, user_id=203, case_id="spark")
    assert opened["used_token"] is False
    assert opened["opening"]["price_sparks"] == 1500
    assert opened["wallet"]["balance_sparks"] == opened["opening"]["drop"]["sparks"]

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await cases.open_paid_case(s, settings, user_id=203, case_id="supernova")
    assert exc.value.code == "INSUFFICIENT_FUNDS"

    async with db.begin() as s:
        await inventory.grant_item(s, 203, "nova_shard", 4)
        with pytest.raises(DomainError) as exc:
            await inventory.craft_supernova_key(s, 203)
        assert exc.value.code == "NOT_ENOUGH_SHARDS"
        # DomainError aborts enclosing tx; grant remaining shards in a fresh transaction.
    async with db.begin() as s:
        await inventory.grant_item(s, 203, "nova_shard", 5)
        crafted = await inventory.craft_supernova_key(s, 203)
        counts = {i["item_id"]: i["qty"] for i in crafted["inventory"]}
        assert counts["nova_shard"] == 4
        assert counts["supernova_token"] == 1

    async with db.begin() as s:
        token_open = await cases.open_paid_case(s, settings, user_id=203, case_id="supernova")
    assert token_open["used_token"] is True
    assert token_open["opening"]["price_sparks"] == 0
    assert token_open["wallet"]["balance_sparks"] == opened["wallet"]["balance_sparks"] + token_open["opening"]["drop"]["sparks"]

    async with db.begin() as s:
        await seeds.rotate_seed(s, actor_id=9001)
    async with db() as s:
        for op in await cases.recent_case_opens(s, 203):
            verdict = await seeds.verify_player_artifact(s, user_id=203, kind="case", object_id=op["id"])
            assert verdict["verified"] is True


async def test_promo_tasks_referrals_and_leaderboard(db, settings) -> None:
    # Boss exists first; player arrives via ref link; another tries self/mutual bind.
    await create_user(db, settings, 300, first_name="Boss")
    await create_user(db, settings, 301, balance_sparks=10_000, start_param="ref_300", first_name="Alice")
    await create_user(db, settings, 302, start_param="ref_302", first_name="Selfie")
    await create_user(db, settings, 303, start_param="ref_301", first_name="Ring")

    async with db.begin() as s:
        u301 = await users.lock_user(s, 301)
        u302 = await users.lock_user(s, 302)
        u303 = await users.lock_user(s, 303)
        assert u301.referrer_id == 300
        assert u302.referrer_id is None
        # 301 already has referrer 300; try binding 300 -> 303 (300 has no activity yet) is allowed,
        # but mutual direct pair 301 <-> 303 is blocked.
        assert await users.try_bind_referrer(s, u301, 303) is False
        assert u303.referrer_id == 301

    # Promo: one per user, capped uses, wager gate.
    async with db.begin() as s:
        await progression.create_promo(s, actor_id=9001, raw_code="launch", reward_sparks=400, max_uses=1)
        await progression.create_promo(
            s, actor_id=9001, raw_code="whale", reward_sparks=900, max_uses=5, min_wagered_sparks=50_000
        )
        r = await progression.redeem_promo(s, user_id=301, raw_code="LAUNCH")
        assert r["reward_sparks"] == 400
        assert r["wallet"]["wager_remaining_sparks"] == 1_200

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await progression.redeem_promo(s, user_id=302, raw_code="LAUNCH")
    assert exc.value.code == "PROMO_EXHAUSTED"

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await progression.redeem_promo(s, user_id=301, raw_code="WHALE")
    assert exc.value.code == "PROMO_WAGER_GATE"

    # Tasks: daily_entry ready on first bootstrap; play_3 unlocks after 3 qualifying plays.
    async with db.begin() as s:
        t = await progression.claim_task(s, settings, user_id=301, task_id="daily_entry")
        assert t["reward_sparks"] == 50
        with pytest.raises(DomainError) as exc:
            await progression.claim_task(s, settings, user_id=301, task_id="play_3")
        assert exc.value.code == "TASK_INCOMPLETE"

    for _ in range(3):
        async with db.begin() as s:
            await games.play_dice(s, settings, user_id=301, bet_sparks=500, chance=50, direction="under")

    async with db.begin() as s:
        t3 = await progression.claim_task(s, settings, user_id=301, task_id="play_3")
        assert t3["reward_sparks"] == 150
        boss = await users.lock_user(s, 300)
        assert boss.referrals_count == 1
        assert boss.referrals_activated == 1
        assert boss.referral_earned_sparks >= REF_ACTIVATION_BONUS_SPARKS
        t_inv = await progression.claim_task(s, settings, user_id=300, task_id="invite_1")
        assert t_inv["reward_sparks"] == 300

        board = await progression.leaderboard(s, board="wins", viewer=boss, limit=10)
        assert board["board"] == "wins"
        refs = await progression.leaderboard(s, board="refs", viewer=boss, limit=10)
        assert refs["entries"][0]["is_me"] is True
        assert refs["me"]["rank"] == 1

    # Channel task: hidden when unconfigured; live checker path when configured.
    chan_settings = make_settings(
        settings,
        required_channel="@novadrop_test",
        bot_mode="disabled",
    )
    async with db.begin() as s:
        u = await users.lock_user(s, 301)
        view = await progression.tasks_view(s, chan_settings, u)
        assert any(t["id"] == "subscribe_channel" for t in view)
        with pytest.raises(DomainError) as exc:
            await progression.claim_task(
                s, chan_settings, user_id=301, task_id="subscribe_channel", channel_checker=lambda _uid: _false()
            )
        assert exc.value.code == "CHANNEL_NOT_SUBSCRIBED"

    async with db.begin() as s:
        ok = await progression.claim_task(
            s, chan_settings, user_id=301, task_id="subscribe_channel", channel_checker=lambda _uid: _true()
        )
        assert ok["reward_sparks"] == 100


async def _false() -> bool:
    return False


async def _true() -> bool:
    return True
