from __future__ import annotations

import time
from datetime import timedelta

import pytest
from conftest import create_user

from novadrop import economy
from novadrop.catalog import STAR_PACKS
from novadrop.errors import DomainError
from novadrop.models import User
from novadrop.services import payments, payouts, users
from novadrop.timeutil import utcnow


async def test_stars_invoice_precheckout_idempotent_credit_and_ref_share(db, settings) -> None:
    await create_user(db, settings, 400, first_name="Inviter")
    await create_user(db, settings, 401, start_param="ref_400", first_name="Buyer")
    now = int(time.time())
    payload = payments.build_invoice_payload(settings, user_id=401, pack_id="pack_100", now_ts=now)

    async with db() as s:
        assert (
            await payments.precheckout_error(
                s,
                settings,
                from_user_id=401,
                currency="XTR",
                total_amount=100,
                invoice_payload=payload,
                now_ts=now,
            )
            is None
        )

    # Wrong owner / amount / tampered signature / expired precheckout all fail.
    for kwargs in (
        {"from_user_id": 402, "currency": "XTR", "total_amount": 100, "invoice_payload": payload},
        {"from_user_id": 401, "currency": "XTR", "total_amount": 101, "invoice_payload": payload},
        {"from_user_id": 401, "currency": "USD", "total_amount": 100, "invoice_payload": payload},
        {"from_user_id": 401, "currency": "XTR", "total_amount": 100, "invoice_payload": payload[:-1] + ("0" if payload[-1] != "0" else "1")},
    ):
        async with db() as s:
            assert await payments.precheckout_error(s, settings, now_ts=now, **kwargs) is not None

    async with db() as s:
        expired = await payments.precheckout_error(
            s,
            settings,
            from_user_id=401,
            currency="XTR",
            total_amount=100,
            invoice_payload=payload,
            now_ts=now + 3600,
        )
        assert expired is not None

    # Even past invoice TTL, an actually paid & validly signed charge is honored once.
    pack = STAR_PACKS["pack_100"]
    async with db.begin() as s:
        res = await payments.credit_successful_payment(
            s,
            settings,
            tg_id=401,
            currency="XTR",
            total_amount=100,
            invoice_payload=payload,
            telegram_charge_id="chg_401_a",
            provider_charge_id="prov_a",
        )
    assert res["already_processed"] is False
    assert res["base_sparks"] == pack.base_sparks
    assert res["bonus_sparks"] == pack.bonus_sparks
    assert res["ref_share_sparks"] == pack.base_sparks * 500 // 10_000

    async with db.begin() as s:
        again = await payments.credit_successful_payment(
            s,
            settings,
            tg_id=401,
            currency="XTR",
            total_amount=100,
            invoice_payload=payload,
            telegram_charge_id="chg_401_a",
            provider_charge_id="prov_a",
        )
    assert again["already_processed"] is True
    assert again["wallet"]["balance_sparks"] == pack.base_sparks + pack.bonus_sparks

    async with db() as s:
        inviter = await s.get(User, 400)
        assert inviter.balance_sparks == pack.base_sparks * 500 // 10_000



async def test_refund_deficit_blocks_play_and_next_topup_repays_debt(db, settings) -> None:
    await create_user(db, settings, 402)
    payload = payments.build_invoice_payload(settings, user_id=402, pack_id="pack_100")
    async with db.begin() as s:
        await payments.credit_successful_payment(
            s,
            settings,
            tg_id=402,
            currency="XTR",
            total_amount=100,
            invoice_payload=payload,
            telegram_charge_id="chg_402_a",
            provider_charge_id="p",
        )
        # User wagers away most of the deposit before chargeback lands.
        await economy.debit_for_play(
            s, 402, amount=9_000, kind="bet_debit", idem="bet:lost_402", ref_type="round", ref_id="lost_402"
        )
        refund = await payments.apply_star_refund(s, tg_id=402, telegram_charge_id="chg_402_a")
    assert refund["deficit_sparks"] == 10_500 - 1_500
    assert refund["wallet"]["balance_sparks"] == 0
    assert refund["wallet"]["debt_sparks"] == 9_000

    async with db.begin() as s:
        again = await payments.apply_star_refund(s, tg_id=402, telegram_charge_id="chg_402_a")
    assert again["already_refunded"] is True

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await economy.debit_for_play(
                s, 402, amount=100, kind="bet_debit", idem="bet:blocked", ref_type="round", ref_id="blocked"
            )
    assert exc.value.code == "DEBT_ACTIVE"

    p2 = payments.build_invoice_payload(settings, user_id=402, pack_id="pack_100")
    async with db.begin() as s:
        res = await payments.credit_successful_payment(
            s,
            settings,
            tg_id=402,
            currency="XTR",
            total_amount=100,
            invoice_payload=p2,
            telegram_charge_id="chg_402_b",
            provider_charge_id="p2",
        )
    assert res["debt_repaid_sparks"] == 9_000
    assert res["wallet"]["debt_sparks"] == 0
    assert res["wallet"]["balance_sparks"] == 1_000 + 500


async def test_payout_hold_cancel_reject_approve_and_guards(db, settings) -> None:
    await create_user(db, settings, 403, balance_sparks=20_000, wager_sparks=1_000)

    # Wager gate blocks payout without touching balance.
    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await payouts.request_payout(
                s, settings, user_id=403, amount_sparks=2_500, method="manual", destination="@sam_test"
            )
    assert exc.value.code == "WAGER_INCOMPLETE"

    async with db.begin() as s:
        await economy.debit_for_play(
            s, 403, amount=1_000, kind="bet_debit", idem="bet:clear", ref_type="round", ref_id="clear"
        )
        with pytest.raises(DomainError) as exc:
            await payouts.request_payout(
                s, settings, user_id=403, amount_sparks=2_500, method="ton", destination="UQ" + "A" * 46
            )
        assert exc.value.code == "BAD_TON_ADDRESS"

    async with db.begin() as s:
        req = await payouts.request_payout(
            s, settings, user_id=403, amount_sparks=2_500, method="manual", destination="sam_test"
        )
    p1 = req["payout"]["id"]
    assert req["wallet"] == {"balance_sparks": 16_500, "locked_sparks": 2_500, "wager_remaining_sparks": 0, "debt_sparks": 0}
    assert req["payout"]["destination"] == "@sam_test"

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await payouts.request_payout(
                s, settings, user_id=403, amount_sparks=2_500, method="manual", destination="@sam_test"
            )
    assert exc.value.code == "PAYOUT_ALREADY_PENDING"

    async with db.begin() as s:
        cancelled = await payouts.cancel_payout(s, user_id=403, payout_id=p1)
    assert cancelled["payout"]["status"] == "cancelled"
    assert cancelled["wallet"]["locked_sparks"] == 0
    assert cancelled["wallet"]["balance_sparks"] == 19_000

    # Cooldown applies after a created request; expire last_payout_at to test review paths.
    async with db.begin() as s:
        u = await users.lock_user(s, 403)
        u.last_payout_at = utcnow() - timedelta(seconds=400)
        await s.flush()
        req2 = await payouts.request_payout(
            s, settings, user_id=403, amount_sparks=5_000, method="manual", destination="@sam_test"
        )
    p2 = req2["payout"]["id"]

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await payouts.review_payout(s, admin_id=9001, payout_id=p2, approve=True, tx_ref="")
    assert exc.value.code == "TX_REF_REQUIRED"

    # Chargeback deficit blocks approval so operator rejects and releases hold first.
    async with db.begin() as s:
        u = await users.lock_user(s, 403)
        u.debt_sparks = 100
        await s.flush()
        with pytest.raises(DomainError) as exc:
            await payouts.review_payout(s, admin_id=9001, payout_id=p2, approve=True, tx_ref="gift:ref1")
        assert exc.value.code == "DEBT_ACTIVE"

    async with db.begin() as s:
        u = await users.lock_user(s, 403)
        u.debt_sparks = 0
        await s.flush()
        approved = await payouts.review_payout(
            s, admin_id=9001, payout_id=p2, approve=True, tx_ref="manual:gift_001", note="ok"
        )
    assert approved["payout"]["status"] == "approved"
    assert approved["wallet"]["locked_sparks"] == 0
    async with db() as s:
        u = await s.get(User, 403)
        assert u.total_withdrawn_sparks == 5_000
        assert u.balance_sparks == 14_000

    with pytest.raises(DomainError) as exc:
        async with db.begin() as s:
            await payouts.review_payout(s, admin_id=9001, payout_id=p2, approve=False)
    assert exc.value.code == "PAYOUT_ALREADY_REVIEWED"

    # Rejection path returns full amount to balance.
    async with db.begin() as s:
        u = await users.lock_user(s, 403)
        u.last_payout_at = utcnow() - timedelta(seconds=400)
        await s.flush()
        req3 = await payouts.request_payout(
            s, settings, user_id=403, amount_sparks=3_000, method="manual", destination="@sam_test"
        )
        rejected = await payouts.review_payout(
            s, admin_id=9001, payout_id=req3["payout"]["id"], approve=False, note="Проверка адреса"
        )
    assert rejected["wallet"]["balance_sparks"] == 14_000
    assert rejected["wallet"]["locked_sparks"] == 0
