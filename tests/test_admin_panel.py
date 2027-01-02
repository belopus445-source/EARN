from __future__ import annotations

import hashlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.methods import RefundStarPayment, SendMessage
from aiohttp.test_utils import TestClient, TestServer
from conftest import ADMIN_ID, auth_headers, make_settings

from novadrop import economy
from novadrop.models import GameRound, User
from novadrop.services import payments
from novadrop.web.app import create_app
from novadrop.web.state import STATE_KEY


@pytest.fixture
async def client(settings, db) -> TestClient:
    app = create_app(settings, session_factory=db, run_background=False)
    app[STATE_KEY].ready = True
    async with TestClient(TestServer(app)) as c:
        yield c


async def _json(resp) -> dict:
    return await resp.json()


async def test_every_admin_route_requires_auth_and_admin_membership(client: TestClient, db) -> None:
    anon = await client.get("/api/admin/overview")
    assert anon.status == 401

    player_hdr = auth_headers(7101)
    boot = await client.post("/api/bootstrap", json={}, headers=player_hdr)
    assert boot.status == 200 and (await _json(boot))["data"]["user"]["is_admin"] is False

    gets = (
        "/api/admin/overview",
        "/api/admin/payouts",
        "/api/admin/users?tg_id=7101",
        "/api/admin/promos",
        "/api/admin/audit",
    )
    posts = (
        ("/api/admin/payouts/review", {"payout_id": "abcdef", "approve": False}),
        ("/api/admin/users/grant", {"tg_id": 7101, "amount_sparks": 100}),
        ("/api/admin/users/block", {"tg_id": 7101, "is_blocked": True}),
        ("/api/admin/promos/create", {"code": "ADMN1", "reward_sparks": 100, "max_uses": 1}),
        ("/api/admin/promos/active", {"code": "ADMN1", "is_active": False}),
        ("/api/admin/seed/rotate", {}),
        ("/api/admin/stars/refund", {"charge_id": "chg_forbidden"}),
    )
    for path in gets:
        r = await client.get(path, headers=player_hdr)
        assert r.status == 403, path
        assert (await _json(r))["error"]["code"] == "ADMIN_ONLY"
    for path, body in posts:
        r = await client.post(path, json=body, headers=player_hdr)
        assert r.status == 403, path
        assert (await _json(r))["error"]["code"] == "ADMIN_ONLY"

    async with db() as s:
        u = await s.get(User, 7101)
        assert u is not None and u.balance_sparks == 0 and u.is_blocked is False

    html = (await (await client.get("/")).read()).decode("utf-8")
    assert 'id="view-admin"' in html and 'id="admin-nav-btn"' in html
    js = await (await client.get("/static/app.js")).read()
    assert b"/api/admin/overview" in js and b"/api/admin/payouts/review" in js and b"isOperator" in js

    admin_hdr = auth_headers(ADMIN_ID)
    aboot = await client.post("/api/bootstrap", json={}, headers=admin_hdr)
    assert (await _json(aboot))["data"]["user"]["is_admin"] is True
    ov = await client.get("/api/admin/overview", headers=admin_hdr)
    assert ov.status == 200
    d = (await _json(ov))["data"]
    assert d["operator_id"] == ADMIN_ID and d["overview"]["users_total"] >= 2


async def test_admin_payout_queue_review_prefix_idempotency_and_debt_guard(settings, db, client: TestClient) -> None:
    uid = 7102
    ph = auth_headers(uid)
    ah = auth_headers(ADMIN_ID)
    await client.post("/api/bootstrap", json={}, headers=ah)
    await client.post("/api/bootstrap", json={}, headers=ph)
    async with db.begin() as s:
        await economy.credit(s, uid, amount=20_000, kind="admin_grant", idem="adm-test-bank-1", wager_req=0)

    req = await client.post(
        "/api/payouts/request",
        json={"amount_sparks": 2_500, "method": "manual", "destination": "@panel_user"},
        headers={**ph, "Idempotency-Key": "adm-preq-01"},
    )
    assert req.status == 200
    pid1 = (await _json(req))["data"]["payout"]["id"]

    ov = (await _json(await client.get("/api/admin/overview", headers=ah)))["data"]["overview"]
    assert ov["pending_payouts_count"] == 1 and ov["pending_payouts_sparks"] == 2_500
    assert ov["locked_sparks"] >= 2_500
    assert ov["liabilities_sparks"] == ov["balance_sparks"] + ov["locked_sparks"]
    assert ov["net_cash_sparks"] == ov["deposited_sparks"] - ov["withdrawn_sparks"] - ov["liabilities_sparks"]

    q = (await _json(await client.get("/api/admin/payouts?status=pending", headers=ah)))["data"]
    assert len(q["items"]) == 1
    item = q["items"][0]
    assert item["id"] == pid1 and item["user_id"] == uid
    assert item["user_wager_remaining_sparks"] == 0 and item["user_locked_sparks"] == 2_500

    bad_status = await client.get("/api/admin/payouts?status=nope", headers=ah)
    assert bad_status.status == 400 and (await _json(bad_status))["error"]["code"] == "BAD_PAYOUT_STATUS"

    for body, code in (
        ({"payout_id": pid1[:10], "approve": True}, "TX_REF_REQUIRED"),
        ({"payout_id": pid1[:10], "approve": True, "tx_ref": "!!"}, "TX_REF_REQUIRED"),
        ({"payout_id": pid1[:10], "approve": "yes"}, "BAD_BOOLEAN"),
        ({"payout_id": "abc", "approve": False}, "BAD_PAYOUT_ID"),
        ({"payout_id": "ffffff", "approve": False}, "PAYOUT_NOT_FOUND"),
    ):
        r = await client.post("/api/admin/payouts/review", json=body, headers=ah)
        assert r.status in {400, 404}, (body, r.status)
        assert (await _json(r))["error"]["code"] == code

    rej_body = {"payout_id": pid1[:8], "approve": False, "note": "duplicate request"}
    rj1 = await client.post(
        "/api/admin/payouts/review", json=rej_body, headers={**ah, "Idempotency-Key": "adm-rej-0001"}
    )
    assert rj1.status == 200
    p_rej = (await _json(rj1))["data"]["payout"]
    assert p_rej["id"] == pid1 and p_rej["status"] == "rejected" and p_rej["review_note"] == "duplicate request"
    rj2 = await client.post(
        "/api/admin/payouts/review", json=rej_body, headers={**ah, "Idempotency-Key": "adm-rej-0001"}
    )
    assert (await _json(rj2))["data"]["idempotent_replay"] is True
    rj_conflict = await client.post(
        "/api/admin/payouts/review",
        json={**rej_body, "note": "changed"},
        headers={**ah, "Idempotency-Key": "adm-rej-0001"},
    )
    assert rj_conflict.status == 409 and (await _json(rj_conflict))["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    again = await client.post("/api/admin/payouts/review", json=rej_body, headers=ah)
    assert again.status == 409 and (await _json(again))["error"]["code"] == "PAYOUT_ALREADY_REVIEWED"

    async with db() as s:
        u = await s.get(User, uid)
        assert u is not None and u.balance_sparks == 20_000 and u.locked_sparks == 0
    async with db.begin() as s:
        u = await s.get(User, uid, with_for_update=True)
        u.last_payout_at = None
        await s.flush()

    req2 = await client.post(
        "/api/payouts/request",
        json={"amount_sparks": 3_000, "method": "ton", "destination": "0:" + "11" * 32},
        headers={**ph, "Idempotency-Key": "adm-preq-02"},
    )
    assert req2.status == 200
    pid2 = (await _json(req2))["data"]["payout"]["id"]

    async with db.begin() as s:
        u = await s.get(User, uid, with_for_update=True)
        u.debt_sparks = 100
        await s.flush()
    blocked_by_debt = await client.post(
        "/api/admin/payouts/review",
        json={"payout_id": pid2[:6], "approve": True, "tx_ref": "ton:tx_panel_1"},
        headers=ah,
    )
    assert blocked_by_debt.status == 409 and (await _json(blocked_by_debt))["error"]["code"] == "DEBT_ACTIVE"

    async with db.begin() as s:
        u = await s.get(User, uid, with_for_update=True)
        u.debt_sparks = 0
        await s.flush()
    ap = await client.post(
        "/api/admin/payouts/review",
        json={"payout_id": pid2[:6], "approve": True, "tx_ref": "ton:tx_panel_1", "note": "sent"},
        headers={**ah, "Idempotency-Key": "adm-app-0001"},
    )
    assert ap.status == 200
    ap_data = (await _json(ap))["data"]
    assert ap_data["payout"]["status"] == "approved" and ap_data["payout"]["tx_ref"] == "ton:tx_panel_1"
    assert ap_data["wallet"]["balance_sparks"] == 17_000 and ap_data["wallet"]["locked_sparks"] == 0
    async with db() as s:
        u = await s.get(User, uid)
        assert u is not None and u.total_withdrawn_sparks == 3_000

    approved_list = (await _json(await client.get("/api/admin/payouts?status=approved", headers=ah)))["data"]["items"]
    assert [x["id"] for x in approved_list] == [pid2]
    all_list = (await _json(await client.get("/api/admin/payouts?status=all", headers=ah)))["data"]["items"]
    assert {x["id"] for x in all_list} == {pid1, pid2}

    scoped_audit = (await _json(await client.get(f"/api/admin/audit?target_id={pid2}", headers=ah)))["data"]["items"]
    assert [x["action"] for x in scoped_audit] == ["payout_approve", "payout_requested"]
    full_audit = (await _json(await client.get("/api/admin/audit?limit=20", headers=ah)))["data"]["items"]
    actions = {x["action"] for x in full_audit}
    assert {"payout_requested", "payout_reject", "payout_approve"} <= actions


async def test_admin_user_lookup_grant_and_block_guards(settings, db, client: TestClient) -> None:
    uid = 7103
    ah = auth_headers(ADMIN_ID)
    ph = auth_headers(uid)
    await client.post("/api/bootstrap", json={}, headers=ah)
    await client.post("/api/bootstrap", json={}, headers=ph)

    for query in ("", "?tg_id=abc", "?tg_id=-5", "?tg_id=0"):
        r = await client.get(f"/api/admin/users{query}", headers=ah)
        assert r.status == 400 and (await _json(r))["error"]["code"] == "BAD_TG_ID"
    missing = await client.get("/api/admin/users?tg_id=799999", headers=ah)
    assert missing.status == 404 and (await _json(missing))["error"]["code"] == "USER_NOT_FOUND"

    card = (await _json(await client.get(f"/api/admin/users?tg_id={uid}", headers=ah)))["data"]
    assert card["user"]["tg_id"] == uid and card["user"]["wallet"]["balance_sparks"] == 0
    assert card["payouts"] == [] and card["star_payments"] == []

    grant_body = {"tg_id": str(uid), "amount_sparks": 1_250, "note": "goodwill"}
    g1 = await client.post(
        "/api/admin/users/grant", json=grant_body, headers={**ah, "Idempotency-Key": "adm-grant-01"}
    )
    assert g1.status == 200
    gd = (await _json(g1))["data"]
    assert gd["wallet"]["balance_sparks"] == 1_250 and gd["wallet"]["wager_remaining_sparks"] == 0
    g2 = await client.post(
        "/api/admin/users/grant", json=grant_body, headers={**ah, "Idempotency-Key": "adm-grant-01"}
    )
    assert (await _json(g2))["data"]["wallet"]["balance_sparks"] == 1_250
    assert (await _json(g2))["data"]["idempotent_replay"] is True

    for bad_amount in (True, "100", 99, 1_000_001, -100):
        r = await client.post("/api/admin/users/grant", json={"tg_id": uid, "amount_sparks": bad_amount}, headers=ah)
        assert r.status == 400, bad_amount
    ghost = await client.post("/api/admin/users/grant", json={"tg_id": 799999, "amount_sparks": 100}, headers=ah)
    assert ghost.status == 404 and (await _json(ghost))["error"]["code"] == "USER_NOT_FOUND"

    block_admin = await client.post(
        "/api/admin/users/block", json={"tg_id": ADMIN_ID, "is_blocked": True}, headers=ah
    )
    assert block_admin.status == 409 and (await _json(block_admin))["error"]["code"] == "CANNOT_BLOCK_ADMIN"
    bad_bool = await client.post("/api/admin/users/block", json={"tg_id": uid, "is_blocked": 1}, headers=ah)
    assert bad_bool.status == 400 and (await _json(bad_bool))["error"]["code"] == "BAD_BOOLEAN"

    bl = await client.post(
        "/api/admin/users/block",
        json={"tg_id": uid, "is_blocked": True, "reason": "chargeback review"},
        headers={**ah, "Idempotency-Key": "adm-block-01"},
    )
    assert bl.status == 200 and (await _json(bl))["data"]["user"]["block_reason"] == "chargeback review"
    pboot = (await _json(await client.post("/api/bootstrap", json={}, headers=ph)))["data"]
    assert pboot["user"]["is_blocked"] is True
    dice = await client.post("/api/games/dice", json={"bet_sparks": 100, "chance": 50}, headers=ph)
    assert dice.status == 403 and (await _json(dice))["error"]["code"] == "USER_BLOCKED"
    po = await client.post(
        "/api/payouts/request",
        json={"amount_sparks": 2_500, "method": "manual", "destination": "@x_user"},
        headers=ph,
    )
    assert po.status == 403

    un = await client.post("/api/admin/users/block", json={"tg_id": uid, "is_blocked": False}, headers=ah)
    assert un.status == 200 and (await _json(un))["data"]["user"]["is_blocked"] is False
    audit = (await _json(await client.get(f"/api/admin/audit?target_id={uid}", headers=ah)))["data"]["items"]
    assert [x["action"] for x in audit] == ["user_unblock", "user_block", "admin_grant"]


async def test_admin_promos_seed_rotate_and_star_refund(settings, db, client: TestClient) -> None:
    ah = auth_headers(ADMIN_ID)
    p4 = auth_headers(7104)
    p5 = auth_headers(7105)
    for h in (ah, p4, p5):
        await client.post("/api/bootstrap", json={}, headers=h)

    mk = await client.post(
        "/api/admin/promos/create",
        json={"code": "panel5", "reward_sparks": 500, "max_uses": 2, "min_wagered_sparks": 0, "expires_in_hours": 24},
        headers={**ah, "Idempotency-Key": "adm-promo-01"},
    )
    assert mk.status == 200
    promo = (await _json(mk))["data"]["promo"]
    assert promo["code"] == "PANEL5" and promo["status"] == "active" and promo["start_param"] == "promo_PANEL5"
    dup = await client.post(
        "/api/admin/promos/create", json={"code": "PANEL5", "reward_sparks": 500, "max_uses": 2}, headers=ah
    )
    assert dup.status == 409 and (await _json(dup))["error"]["code"] == "PROMO_EXISTS"

    r4 = await client.post("/api/promo/redeem", json={"code": "panel5"}, headers=p4)
    assert r4.status == 200 and (await _json(r4))["data"]["reward_sparks"] == 500

    off = await client.post("/api/admin/promos/active", json={"code": "PANEL5", "is_active": False}, headers=ah)
    assert off.status == 200 and (await _json(off))["data"]["promo"]["status"] == "paused"
    r5_off = await client.post("/api/promo/redeem", json={"code": "PANEL5"}, headers=p5)
    assert r5_off.status == 404 and (await _json(r5_off))["error"]["code"] == "PROMO_NOT_FOUND"
    bad_toggle = await client.post("/api/admin/promos/active", json={"code": "PANEL5", "is_active": "no"}, headers=ah)
    assert bad_toggle.status == 400
    on = await client.post("/api/admin/promos/active", json={"code": "PANEL5", "is_active": True}, headers=ah)
    assert on.status == 200
    r5 = await client.post("/api/promo/redeem", json={"code": "PANEL5"}, headers=p5)
    assert r5.status == 200
    listed = (await _json(await client.get("/api/admin/promos", headers=ah)))["data"]["items"]
    p_item = next(x for x in listed if x["code"] == "PANEL5")
    assert p_item["used_count"] == 2 and p_item["status"] == "exhausted"

    # Active Mines on current seed blocks rotation; after cashout rotation reveals commitment and verifies past round.
    async with db.begin() as s:
        await economy.credit(s, 7104, amount=5_000, kind="admin_grant", idem="adm-seed-bank", wager_req=0)
    wh = await client.post("/api/games/wheel", json={"bet_sparks": 200, "mode": "calm"}, headers=p4)
    wheel_id = (await _json(wh))["data"]["round"]["id"]
    ms = await client.post("/api/games/mines/start", json={"bet_sparks": 300, "mines_count": 1}, headers=p4)
    mr = (await _json(ms))["data"]["round"]

    rot_blocked = await client.post("/api/admin/seed/rotate", json={}, headers=ah)
    assert rot_blocked.status == 409
    assert (await _json(rot_blocked))["error"]["code"] == "ACTIVE_ROUNDS_ON_SEED"
    assert (await _json(rot_blocked))["error"]["details"]["active_rounds"] == 1

    async with db() as s:
        row = await s.get(GameRound, mr["id"])
        safe = next(c for c in range(25) if not row.mines_mask & (1 << c))
    await client.post("/api/games/mines/reveal", json={"round_id": mr["id"], "tile": safe}, headers=p4)
    await client.post("/api/games/mines/cashout", json={"round_id": mr["id"]}, headers=p4)

    rot = await client.post(
        "/api/admin/seed/rotate", json={}, headers={**ah, "Idempotency-Key": "adm-rot-0001"}
    )
    assert rot.status == 200
    rd = (await _json(rot))["data"]
    assert rd["active"]["seed_id"] == rd["revealed"]["seed_id"] + 1
    assert hashlib.sha256(rd["revealed"]["server_seed_hex"].encode("ascii")).hexdigest() == rd["revealed"]["public_hash"]
    ver = await client.get(f"/api/fairness/verify?kind=round&id={wheel_id}", headers=p4)
    assert ver.status == 200 and (await _json(ver))["data"]["verified"] is True

    # Star refund: offline bot -> 503; stub bot -> Bot API call outside DB lock + audit; API rejection -> 409.
    payload = payments.build_invoice_payload(settings, user_id=7105, pack_id="pack_25")
    async with db.begin() as s:
        await payments.credit_successful_payment(
            s,
            settings,
            tg_id=7105,
            currency="XTR",
            total_amount=25,
            invoice_payload=payload,
            telegram_charge_id="chg_admin_ref",
            provider_charge_id="prov_admin_ref",
        )
    offline = await client.post("/api/admin/stars/refund", json={"charge_id": "chg_admin_ref"}, headers=ah)
    assert offline.status == 503 and (await _json(offline))["error"]["code"] == "BOT_UNAVAILABLE"

    stub_bot = SimpleNamespace(
        refund_star_payment=AsyncMock(return_value=True),
        send_message=AsyncMock(side_effect=TelegramForbiddenError(method=SendMessage(chat_id=1, text="x"), message="blocked")),
    )
    bot_app = create_app(make_settings(settings, bot_mode="polling"), session_factory=db, bot=stub_bot, run_background=False)
    bot_app[STATE_KEY].ready = True
    async with TestClient(TestServer(bot_app)) as bc:
        bad_id = await bc.post("/api/admin/stars/refund", json={"charge_id": "bad id!"}, headers=ah)
        assert bad_id.status == 400 and (await _json(bad_id))["error"]["code"] == "BAD_CHARGE_ID"
        ghost = await bc.post("/api/admin/stars/refund", json={"charge_id": "chg_missing"}, headers=ah)
        assert ghost.status == 404
        ok_ref = await bc.post("/api/admin/stars/refund", json={"charge_id": "chg_admin_ref"}, headers=ah)
        assert ok_ref.status == 200
        ref_data = (await _json(ok_ref))["data"]
        assert ref_data["requested"] is True and ref_data["stars"] == 25 and ref_data["user_id"] == 7105
        stub_bot.refund_star_payment.assert_awaited_once_with(user_id=7105, telegram_payment_charge_id="chg_admin_ref")

        async with db.begin() as s:
            pl2 = payments.build_invoice_payload(settings, user_id=7105, pack_id="pack_25")
            await payments.credit_successful_payment(
                s,
                settings,
                tg_id=7105,
                currency="XTR",
                total_amount=25,
                invoice_payload=pl2,
                telegram_charge_id="chg_admin_ref_err",
                provider_charge_id="prov_admin_ref_err",
            )
        stub_bot.refund_star_payment = AsyncMock(
            side_effect=TelegramBadRequest(method=RefundStarPayment(user_id=7105, telegram_payment_charge_id="x"), message="CHARGE_ALREADY_REFUNDED")
        )
        rejected = await bc.post("/api/admin/stars/refund", json={"charge_id": "chg_admin_ref_err"}, headers=ah)
        assert rejected.status == 409 and (await _json(rejected))["error"]["code"] == "REFUND_API_ERROR"

    audit = (await _json(await client.get("/api/admin/audit?limit=50", headers=ah)))["data"]["items"]
    actions = {x["action"] for x in audit}
    assert {"promo_create", "promo_toggle", "seed_rotate", "stars_refund_requested"} <= actions
    refund_audits = [x for x in audit if x["action"] == "stars_refund_requested"]
    assert len(refund_audits) == 1 and refund_audits[0]["target_id"] == "chg_admin_ref"


async def test_admin_notifications_are_post_commit_and_never_break_decisions(settings, db) -> None:
    """Bot API DM failure (user blocked bot / outage) must not roll back an approved payout or grant."""
    uid = 7106
    sf_settings = make_settings(settings, bot_mode="polling")
    stub_bot = SimpleNamespace(
        send_message=AsyncMock(side_effect=TelegramForbiddenError(method=SendMessage(chat_id=uid, text="x"), message="bot blocked")),
    )
    app = create_app(sf_settings, session_factory=db, bot=stub_bot, run_background=False)
    app[STATE_KEY].ready = True
    async with TestClient(TestServer(app)) as c:
        ah = auth_headers(ADMIN_ID)
        ph = auth_headers(uid)
        await c.post("/api/bootstrap", json={}, headers=ah)
        await c.post("/api/bootstrap", json={}, headers=ph)
        async with db.begin() as s:
            await economy.credit(s, uid, amount=5_000, kind="admin_grant", idem="dm-test-bank", wager_req=0)
        req = await c.post(
            "/api/payouts/request",
            json={"amount_sparks": 2_500, "method": "manual", "destination": "@dm_test"},
            headers={**ph, "Idempotency-Key": "dm-preq-01"},
        )
        pid = (await _json(req))["data"]["payout"]["id"]
        ap = await c.post(
            "/api/admin/payouts/review",
            json={"payout_id": pid[:10], "approve": True, "tx_ref": "manual:receipt_42"},
            headers={**ah, "Idempotency-Key": "dm-app-01"},
        )
        assert ap.status == 200
        # Call #1: admin alert on /api/payouts/request; call #2: player DM on approve.
        player_dms = [c for c in stub_bot.send_message.await_args_list if c.kwargs.get("chat_id") == uid or (c.args and c.args[0] == uid)]
        assert len(player_dms) == 1
        total_calls = stub_bot.send_message.await_count
        # Idempotent HTTP replay does not re-send DM.
        ap2 = await c.post(
            "/api/admin/payouts/review",
            json={"payout_id": pid[:10], "approve": True, "tx_ref": "manual:receipt_42"},
            headers={**ah, "Idempotency-Key": "dm-app-01"},
        )
        assert (await _json(ap2))["data"]["idempotent_replay"] is True
        assert stub_bot.send_message.await_count == total_calls
    async with db() as s:
        u = await s.get(User, uid)
        assert u is not None and u.balance_sparks == 2_500 and u.locked_sparks == 0 and u.total_withdrawn_sparks == 2_500
