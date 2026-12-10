from __future__ import annotations

import pytest
from aiohttp.test_utils import TestClient, TestServer
from conftest import ADMIN_ID, auth_headers, make_settings, signed_init_data

from novadrop.models import GameRound
from novadrop.services import seeds
from novadrop.web.app import create_app
from novadrop.web.state import STATE_KEY


@pytest.fixture
async def client(settings, db) -> TestClient:
    app = create_app(
        settings,
        session_factory=db,
        run_background=False,
    )
    app[STATE_KEY].ready = True
    async with TestClient(TestServer(app)) as test_client:
        yield test_client


async def test_static_assets_csp_and_health(client: TestClient) -> None:
    for path, marker in (
        ("/", b"NOVADROP"),
        ("/static/app.js", b"/api/games/mines/reveal"),
        ("/static/styles.css", b".mines-grid"),
        ("/favicon.svg", b"<svg"),
    ):
        resp = await client.get(path)
        assert resp.status == 200, path
        body = await resp.read()
        assert marker in body
        assert "frame-ancestors" in resp.headers["Content-Security-Policy"]
        assert "script-src 'self' https://telegram.org" in resp.headers["Content-Security-Policy"]
    html = (await (await client.get("/")).read()).decode("utf-8")
    assert "onclick=" not in html

    health = await client.get("/healthz")
    assert health.status == 200
    data = await health.json()
    assert data["ok"] is True

    traversal = await client.get("/static/run.py")
    assert traversal.status in {403, 404}
    missing = await client.get("/definitely-missing-page")
    assert missing.status == 404
    assert "frame-ancestors" in missing.headers["Content-Security-Policy"]
    assert "X-Frame-Options" not in missing.headers


async def test_auth_required_without_dev_or_with_bad_signature(settings, db, client: TestClient) -> None:
    strict_app = create_app(make_settings(settings, allow_dev_auth=False), session_factory=db, run_background=False)
    async with TestClient(TestServer(strict_app)) as strict:
        r1 = await strict.post("/api/bootstrap", json={})
        assert r1.status == 401
        r2 = await strict.post("/api/bootstrap", json={}, headers={"X-Dev-User-Id": "1"})
        assert r2.status == 401
        bad = signed_init_data(77, token="999:WRONG")
        r3 = await strict.post("/api/bootstrap", json={}, headers={"X-Telegram-Init-Data": bad})
        assert r3.status == 401
        good = await strict.post("/api/bootstrap", json={}, headers=auth_headers(77))
        assert good.status == 200

    dev = await client.post("/api/bootstrap", json={}, headers={"X-Dev-User-Id": "88001"})
    assert dev.status == 200
    dev_data = (await dev.json())["data"]
    assert dev_data["user"]["tg_id"] == 88001


async def test_full_http_flow_idempotency_mines_fairness_and_payout(settings, db, client: TestClient) -> None:
    uid = 7001
    hdr = auth_headers(uid, start_param=f"ref_{ADMIN_ID}")
    boot = await client.post("/api/bootstrap", json={}, headers=hdr)
    assert boot.status == 200
    b = (await boot.json())["data"]
    assert b["user"]["tg_id"] == uid
    assert b["limits"]["mines"]["allowed_counts"] == [1, 3, 5, 10]

    # Fund account through the real Stars payment service.
    from novadrop.services import payments

    payload = payments.build_invoice_payload(settings, user_id=uid, pack_id="pack_100")
    async with db.begin() as s:
        await payments.credit_successful_payment(
            s,
            settings,
            tg_id=uid,
            currency="XTR",
            total_amount=100,
            invoice_payload=payload,
            telegram_charge_id="chg_http_1",
            provider_charge_id="prov_http_1",
        )

    # Dice with Idempotency-Key: retry returns identical round & no second debit;
    # reusing key with different body -> 409.
    key = "http-dice-key-0001"
    body = {"bet_sparks": 1000, "chance": 50, "direction": "under"}
    r1 = await client.post("/api/games/dice", json=body, headers={**hdr, "Idempotency-Key": key})
    assert r1.status == 200
    d1 = (await r1.json())["data"]
    r2 = await client.post("/api/games/dice", json=body, headers={**hdr, "Idempotency-Key": key})
    assert r2.status == 200
    d2 = (await r2.json())["data"]
    assert d2["idempotent_replay"] is True
    assert d2["round"]["id"] == d1["round"]["id"]
    assert d2["wallet"]["balance_sparks"] == d1["wallet"]["balance_sparks"]

    conflict = await client.post(
        "/api/games/dice",
        json={"bet_sparks": 1100, "chance": 50, "direction": "under"},
        headers={**hdr, "Idempotency-Key": key},
    )
    assert conflict.status == 409
    assert (await conflict.json())["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    bool_bet = await client.post("/api/games/dice", json={"bet_sparks": True, "chance": 50}, headers=hdr)
    assert bool_bet.status == 400

    bad_json = await client.post(
        "/api/games/dice",
        data="{broken",
        headers={**hdr, "Content-Type": "application/json"},
    )
    assert bad_json.status == 400
    assert (await bad_json.json())["error"]["code"] == "BAD_JSON"

    wrong_ct = await client.post(
        "/api/games/dice",
        data="bet_sparks=100",
        headers={**hdr, "Content-Type": "application/x-www-form-urlencoded"},
    )
    assert wrong_ct.status == 400

    # Wheel over HTTP.
    wheel = await client.post("/api/games/wheel", json={"bet_sparks": 500, "mode": "calm"}, headers=hdr)
    assert wheel.status == 200
    wheel_data = (await wheel.json())["data"]

    # Mines over HTTP: start -> reveal a safe cell (white-box lookup) -> cashout -> replay verify.
    ms = await client.post("/api/games/mines/start", json={"bet_sparks": 500, "mines_count": 1}, headers=hdr)
    assert ms.status == 200
    mines_round = (await ms.json())["data"]["round"]
    async with db() as s:
        row = await s.get(GameRound, mines_round["id"])
        safe_cell = next(c for c in range(25) if not row.mines_mask & (1 << c))
    rv = await client.post(
        "/api/games/mines/reveal", json={"round_id": mines_round["id"], "tile": safe_cell}, headers=hdr
    )
    assert rv.status == 200
    co = await client.post("/api/games/mines/cashout", json={"round_id": mines_round["id"]}, headers=hdr)
    assert co.status == 200
    co_data = (await co.json())["data"]
    assert co_data["round"]["status"] == "cashed"

    # refreshBoot relies on /api/games/mines/state?round_id=… to fetch a round settled elsewhere
    # without wiping the revealed board; unscoped state returns round=None when nothing is active.
    st_none = await client.get("/api/games/mines/state", headers=hdr)
    assert st_none.status == 200 and (await st_none.json())["data"]["round"] is None
    st_by_id = await client.get(f"/api/games/mines/state?round_id={mines_round['id']}", headers=hdr)
    assert st_by_id.status == 200
    st_round = (await st_by_id.json())["data"]["round"]
    assert st_round["status"] == "cashed" and len(st_round["mines"]["mines"]) == 1
    stranger_hdr = auth_headers(7999)
    await client.post("/api/bootstrap", json={}, headers=stranger_hdr)
    st_foreign = await client.get(f"/api/games/mines/state?round_id={mines_round['id']}", headers=stranger_hdr)
    assert st_foreign.status == 404
    assert (await st_foreign.json())["error"]["code"] == "MINES_NOT_FOUND"

    # Daily + task + promo + leaderboard.
    daily = await client.post("/api/cases/daily", json={}, headers={**hdr, "Idempotency-Key": "daily-http-01"})
    assert daily.status == 200
    task = await client.post("/api/tasks/claim", json={"task_id": "daily_entry"}, headers=hdr)
    assert task.status == 200

    from novadrop.services import progression

    async with db.begin() as s:
        await progression.create_promo(s, actor_id=ADMIN_ID, raw_code="HTTPTEST", reward_sparks=300, max_uses=5)
    promo = await client.post("/api/promo/redeem", json={"code": "httptest"}, headers=hdr)
    assert promo.status == 200

    lb = await client.get("/api/leaderboard?board=wager", headers=hdr)
    assert lb.status == 200
    assert (await lb.json())["data"]["me"]["rank"] == 1

    # Fairness: active seed -> 409 SEED_NOT_REVEALED; after rotation -> verified true.
    v_active = await client.get(
        f"/api/fairness/verify?kind=round&id={d1['round']['id']}", headers=hdr
    )
    assert v_active.status == 409
    assert (await v_active.json())["error"]["code"] == "SEED_NOT_REVEALED"

    async with db.begin() as s:
        await seeds.rotate_seed(s, actor_id=ADMIN_ID)

    for rid in (d1["round"]["id"], wheel_data["round"]["id"], mines_round["id"]):
        v = await client.get(f"/api/fairness/verify?kind=round&id={rid}", headers=hdr)
        assert v.status == 200
        assert (await v.json())["data"]["verified"] is True

    # Clear remaining wager requirement via one bet, then request & cancel payout over HTTP.
    from novadrop.models import User

    async with db.begin() as s:
        u = await s.get(User, uid, with_for_update=True)
        u.wager_remaining_sparks = 0
        await s.flush()

    payout = await client.post(
        "/api/payouts/request",
        json={"amount_sparks": 2500, "method": "manual", "destination": "@sam_http"},
        headers={**hdr, "Idempotency-Key": "payout-http-01"},
    )
    assert payout.status == 200
    p = (await payout.json())["data"]["payout"]
    assert p["status"] == "pending"

    cancel = await client.post("/api/payouts/cancel", json={"payout_id": p["id"]}, headers=hdr)
    assert cancel.status == 200
    cdata = (await cancel.json())["data"]
    assert cdata["payout"]["status"] == "cancelled"
    assert cdata["wallet"]["locked_sparks"] == 0


async def test_invoice_bot_unavailable_then_wallet_rate_limit(client: TestClient) -> None:
    hdr = auth_headers(7002)
    await client.post("/api/bootstrap", json={}, headers=hdr)
    statuses = []
    for _ in range(9):
        r = await client.post("/api/wallet/invoice", json={"pack_id": "pack_25"}, headers=hdr)
        statuses.append(r.status)
        if r.status == 429:
            body = await r.json()
            assert body["error"]["code"] == "RATE_LIMITED"
            assert int(r.headers["Retry-After"]) >= 1
            break
        assert r.status == 503
        assert (await r.json())["error"]["code"] == "BOT_UNAVAILABLE"
    assert statuses[-1] == 429


async def test_real_lifecycle_and_bot_router_construction(settings) -> None:
    """Exercise run_background=True cleanup_ctx startup/teardown and full aiogram router wiring."""
    from run import build_application

    full_app = build_application(make_settings(settings, bot_mode="disabled"))
    assert full_app[STATE_KEY].bot is None

    from novadrop.bot.runner import create_bot, create_dispatcher
    from novadrop.db import create_engine_and_session

    bot_settings = make_settings(settings, bot_mode="webhook")
    engine, sf = create_engine_and_session(bot_settings.database_url)
    bot = create_bot(bot_settings)
    dp, services = create_dispatcher(bot_settings, sf)
    app = create_app(
        bot_settings,
        engine=engine,
        session_factory=sf,
        bot=bot,
        dispatcher=dp,
        bot_services=services,
        run_background=True,
        prime_bot=False,  # no network in unit tests; webhook route + maintenance loop still run
    )
    async with TestClient(TestServer(app)) as c:
        health = await (await c.get("/healthz")).json()
        assert health["status"] == "ok"
        assert health["bot_enabled"] is True
        # Webhook rejects missing/wrong secret token; accepts valid Telegram secret header.
        denied = await c.post(bot_settings.webhook_path, json={"update_id": 1})
        assert denied.status == 401
        accepted = await c.post(
            bot_settings.webhook_path,
            json={"update_id": 2},
            headers={"X-Telegram-Bot-Api-Secret-Token": bot_settings.effective_webhook_secret},
        )
        assert accepted.status == 200
    assert services.settings.app_name == "NOVADROP"
