from __future__ import annotations

import base64
import re
from datetime import UTC, datetime
from typing import Any

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    AnswerPreCheckoutQuery,
    CreateInvoiceLink,
    EditMessageText,
    GetMe,
    RefundStarPayment,
    SendMessage,
    SetChatMenuButton,
    SetMyCommands,
    TelegramMethod,
)
from aiogram.methods.base import TelegramType
from aiogram.types import (
    CallbackQuery,
    Chat,
    Message,
    MessageEntity,
    PreCheckoutQuery,
    RefundedPayment,
    SuccessfulPayment,
    Update,
)
from aiogram.types import User as TgUser
from conftest import ADMIN_ID, create_user, make_settings

from novadrop import economy
from novadrop.bot.handlers import PayoutActionCB
from novadrop.bot.runner import create_bot, create_dispatcher, prime_bot_identity
from novadrop.models import PayoutRequest, StarPayment, User
from novadrop.security import crc16_xmodem, is_valid_ton_address
from novadrop.services import payments, payouts


class FakeTelegramSession(BaseSession):
    """In-memory Bot API transport: records outbound methods and returns typed aiogram results."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[TelegramMethod[Any]] = []
        self.closed = False

    def of(self, cls: type[TelegramMethod[Any]]) -> list[TelegramMethod[Any]]:
        return [m for m in self.calls if isinstance(m, cls)]

    async def close(self) -> None:
        self.closed = True

    async def make_request(
        self,
        bot: Bot,
        method: TelegramMethod[TelegramType],
        timeout: int | None = None,
    ) -> Any:
        self.calls.append(method)
        if isinstance(method, GetMe):
            return TgUser(id=int(bot.token.split(":", 1)[0]), is_bot=True, first_name="NOVADROP", username="novadrop_test_bot")
        if isinstance(method, SendMessage):
            return Message(
                message_id=len(self.calls),
                date=datetime.now(UTC),
                chat=Chat(id=int(method.chat_id), type="private"),
                text=method.text,
            )
        if isinstance(method, EditMessageText):
            return Message(
                message_id=method.message_id or 1,
                date=datetime.now(UTC),
                chat=Chat(id=int(method.chat_id or ADMIN_ID), type="private"),
                text=method.text,
            )
        if isinstance(method, CreateInvoiceLink):
            return f"https://t.me/${method.payload[:24]}"
        if isinstance(method, (AnswerPreCheckoutQuery, AnswerCallbackQuery, RefundStarPayment, SetMyCommands, SetChatMenuButton)):
            return True
        return True

    async def stream_content(self, *args: Any, **kwargs: Any) -> Any:  # pragma: no cover - unused
        raise NotImplementedError


@pytest.fixture
async def bot_env(settings, db):
    bot_settings = make_settings(settings, bot_mode="polling")
    bot = create_bot(bot_settings)
    fake = FakeTelegramSession()
    await bot.session.close()
    bot.session = fake
    dp, services = create_dispatcher(bot_settings, db)
    username = await prime_bot_identity(bot, services, timeout_sec=2.0)
    assert username == "novadrop_test_bot"
    try:
        yield bot_settings, bot, fake, dp, services
    finally:
        await bot.session.close()


_seq = 100


def tg_user(tg_id: int, name: str = "Player") -> TgUser:
    return TgUser(id=tg_id, is_bot=False, first_name=name, username=f"u{tg_id}", language_code="ru")


def command_update(tg_id: int, text: str, *, name: str = "Player") -> Update:
    global _seq
    _seq += 1
    cmd = text.split()[0].split("@")[0]
    return Update(
        update_id=_seq,
        message=Message(
            message_id=_seq,
            date=datetime.now(UTC),
            chat=Chat(id=tg_id, type="private"),
            from_user=tg_user(tg_id, name),
            text=text,
            entities=[MessageEntity(type="bot_command", offset=0, length=len(cmd))],
        ),
    )


def sent_texts(fake: FakeTelegramSession, chat_id: int) -> list[str]:
    return [m.text or "" for m in fake.of(SendMessage) if isinstance(m, SendMessage) and int(m.chat_id) == chat_id]


def alnum_ton_address() -> str:
    for fill in range(1, 256):
        body = bytes([0x11, 0]) + bytes([fill]) * 32
        addr = base64.urlsafe_b64encode(body + crc16_xmodem(body).to_bytes(2, "big")).decode("ascii").rstrip("=")
        if re.fullmatch(r"[A-Za-z0-9]{48}", addr) and is_valid_ton_address(addr):
            return addr
    raise AssertionError("no alphanumeric friendly TON sample found")


async def test_prime_start_deeplink_and_admin_guard(bot_env) -> None:
    settings, bot, fake, dp, services = bot_env
    sf = services.session_factory

    assert len(fake.of(SetMyCommands)) == 1
    assert len(fake.of(SetChatMenuButton)) == 1

    async with sf.begin() as s:
        await create_user(sf, settings, 8001, first_name="Host")

    fake.calls.clear()
    await dp.feed_update(bot, command_update(8002, "/start ref_8001", name="Friend"))
    # Replayed /start with a different ref must not rebind or double-count.
    await dp.feed_update(bot, command_update(8002, "/start ref_9999", name="Friend"))
    # Non-admin tries admin commands: silently ignored, zero state changes.
    await dp.feed_update(bot, command_update(8002, "/admin"))
    await dp.feed_update(bot, command_update(8002, "/grant 8002 500"))
    await dp.feed_update(bot, command_update(8002, "/promo_create HACK 100 5"))

    texts = sent_texts(fake, 8002)
    assert len(texts) == 2  # two /start welcomes only
    assert "NOVADROP" in texts[0]
    welcome = [m for m in fake.of(SendMessage) if isinstance(m, SendMessage) and int(m.chat_id) == 8002][0]
    kb = welcome.reply_markup
    assert kb is not None and kb.inline_keyboard[0][0].web_app is not None
    assert kb.inline_keyboard[0][0].web_app.url == settings.public_url

    async with sf() as s:
        friend = await s.get(User, 8002)
        host = await s.get(User, 8001)
        assert friend is not None and friend.referrer_id == 8001
        assert host is not None and host.referrals_count == 1
        assert friend.balance_sparks == 0


async def test_xtr_checkout_credit_replay_refund_and_deficit_alert(bot_env) -> None:
    settings, bot, fake, dp, services = bot_env
    sf = services.session_factory
    uid = 8003

    async with sf.begin() as s:
        await create_user(sf, settings, uid)

    payload = payments.build_invoice_payload(settings, user_id=uid, pack_id="pack_100")

    async def precheckout(qid: str, *, payer: int = uid, amount: int = 100, pl: str = payload) -> AnswerPreCheckoutQuery:
        fake.calls.clear()
        await dp.feed_update(
            bot,
            Update(
                update_id=1000 + int(qid[-1]),
                pre_checkout_query=PreCheckoutQuery(
                    id=qid, from_user=tg_user(payer), currency="XTR", total_amount=amount, invoice_payload=pl
                ),
            ),
        )
        answers = fake.of(AnswerPreCheckoutQuery)
        assert len(answers) == 1
        ans = answers[0]
        assert isinstance(ans, AnswerPreCheckoutQuery)
        return ans

    ok = await precheckout("pc_1")
    assert ok.ok is True and ok.error_message is None
    wrong_owner = await precheckout("pc_2", payer=8099)
    assert wrong_owner.ok is False and "другому" in (wrong_owner.error_message or "")
    wrong_sum = await precheckout("pc_3", amount=50)
    assert wrong_sum.ok is False
    tampered = await precheckout("pc_4", pl=payload[:-1] + ("0" if payload[-1] != "0" else "1"))
    assert tampered.ok is False

    sp = SuccessfulPayment(
        currency="XTR",
        total_amount=100,
        invoice_payload=payload,
        telegram_payment_charge_id="chg_dp_100",
        provider_payment_charge_id="prov_dp_100",
    )
    paid_update = Update(
        update_id=1100,
        message=Message(
            message_id=1100, date=datetime.now(UTC), chat=Chat(id=uid, type="private"), from_user=tg_user(uid), successful_payment=sp
        ),
    )
    fake.calls.clear()
    await dp.feed_update(bot, paid_update)
    assert any("Зачислено" in t and "100 ⭐" in t and "5 ⭐" in t for t in sent_texts(fake, uid))

    # Duplicate delivery (update_id=1101, same charge) must not credit twice.
    replay = paid_update.model_copy(update={"update_id": 1101, "message": paid_update.message.model_copy(update={"message_id": 1101})})
    fake.calls.clear()
    await dp.feed_update(bot, replay)
    assert any("уже был зачислен" in t for t in sent_texts(fake, uid))

    async with sf() as s:
        u = await s.get(User, uid)
        assert u is not None
        assert u.balance_sparks == 10_500  # 100⭐ base + 5% bonus
        assert u.total_deposited_sparks == 10_000

    # Admin /refund calls Bot API refundStarPayment; balance moves only on refunded_payment update.
    fake.calls.clear()
    await dp.feed_update(bot, command_update(ADMIN_ID, "/refund chg_dp_100"))
    refunds = fake.of(RefundStarPayment)
    assert len(refunds) == 1 and isinstance(refunds[0], RefundStarPayment)
    assert refunds[0].telegram_payment_charge_id == "chg_dp_100"

    # Spend part of balance first so chargeback produces a real deficit.
    async with sf.begin() as s:
        await economy.debit_for_play(
            s, uid, amount=9_800, kind="bet_debit", idem="bot-test-spend-1", ref_type="test", ref_id="1"
        )

    fake.calls.clear()
    await dp.feed_update(
        bot,
        Update(
            update_id=1200,
            message=Message(
                message_id=1200,
                date=datetime.now(UTC),
                chat=Chat(id=uid, type="private"),
                from_user=tg_user(uid),
                refunded_payment=RefundedPayment(
                    currency="XTR",
                    total_amount=100,
                    invoice_payload=payload,
                    telegram_payment_charge_id="chg_dp_100",
                    provider_payment_charge_id="prov_dp_100",
                ),
            ),
        ),
    )
    async with sf() as s:
        u = await s.get(User, uid)
        assert u is not None
        assert u.balance_sparks == 0
        assert u.debt_sparks == 10_500 - 700  # 700 remained before reversal
        pay = await s.get(StarPayment, "chg_dp_100")
        assert pay is not None and pay.status == "refunded_deficit"
    assert any("удержание" in t.lower() for t in sent_texts(fake, uid))
    assert any("Chargeback" in t for t in sent_texts(fake, ADMIN_ID))


async def test_bot_payouts_admin_callbacks_promo_and_block(bot_env) -> None:
    settings, bot, fake, dp, services = bot_env
    sf = services.session_factory
    uid = 8004
    async with sf.begin() as s:
        await create_user(sf, settings, uid)
        await economy.credit(s, uid, amount=20_000, kind="admin_grant", idem="bot-bankroll-1", wager_req=0)

    # /payout to @username creates hold and alerts admin.
    fake.calls.clear()
    await dp.feed_update(bot, command_update(uid, "/payout 25 @lucky_receiver"))
    assert any("создана" in t for t in sent_texts(fake, uid))
    assert any("Новая заявка" in t for t in sent_texts(fake, ADMIN_ID))

    async with sf() as s:
        u = await s.get(User, uid)
        assert u is not None and u.locked_sparks == 2_500 and u.balance_sparks == 17_500
        p1 = (await payouts.list_user_payouts(s, uid))[0]
        assert p1["method"] == "manual" and p1["destination"] == "@lucky_receiver"

    cb_reject = PayoutActionCB(action="reject", payout_id=p1["id"]).pack()
    cb_ask = PayoutActionCB(action="ask_approve", payout_id=p1["id"]).pack()

    def cb_update(actor: int, data: str, upd: int) -> Update:
        return Update(
            update_id=upd,
            callback_query=CallbackQuery(
                id=f"cb_{upd}",
                from_user=tg_user(actor),
                chat_instance="inst",
                data=data,
                message=Message(
                    message_id=55,
                    date=datetime.now(UTC),
                    chat=Chat(id=ADMIN_ID, type="private"),
                    from_user=tg_user(int(bot.token.split(":")[0]), "NOVADROP"),
                    text="card",
                ),
            ),
        )

    # Non-admin cannot reject via inline button.
    fake.calls.clear()
    await dp.feed_update(bot, cb_update(uid, cb_reject, 1301))
    denied = fake.of(AnswerCallbackQuery)[0]
    assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert is True

    # ask_approve never approves: only returns pre-filled /approve command.
    fake.calls.clear()
    await dp.feed_update(bot, cb_update(ADMIN_ID, cb_ask, 1302))
    ask = fake.of(AnswerCallbackQuery)[0]
    assert isinstance(ask, AnswerCallbackQuery) and f"/approve {p1['id'][:10]}" in (ask.text or "")
    async with sf() as s:
        assert (await s.get(PayoutRequest, p1["id"])).status == "pending"  # type: ignore[union-attr]

    # Admin inline reject releases hold.
    fake.calls.clear()
    await dp.feed_update(bot, cb_update(ADMIN_ID, cb_reject, 1303))
    async with sf() as s:
        u = await s.get(User, uid)
        assert u is not None and u.locked_sparks == 0 and u.balance_sparks == 20_000
        assert (await s.get(PayoutRequest, p1["id"])).status == "rejected"  # type: ignore[union-attr]

    # Reset cooldown for second request and route an alphanumeric friendly TON address to ton.
    async with sf.begin() as s:
        (await s.get(User, uid)).last_payout_at = None  # type: ignore[union-attr]
    ton_addr = alnum_ton_address()
    await dp.feed_update(bot, command_update(uid, f"/payout 30 {ton_addr}"))
    async with sf() as s:
        p2 = (await payouts.list_user_payouts(s, uid))[0]
        assert p2["method"] == "ton" and p2["destination"] == ton_addr and p2["status"] == "pending"

    # /approve without tx_ref is rejected; with tx_ref burns hold and notifies player.
    fake.calls.clear()
    await dp.feed_update(bot, command_update(ADMIN_ID, f"/approve {p2['id'][:10]}"))
    assert any("tx_ref" in t for t in sent_texts(fake, ADMIN_ID))
    fake.calls.clear()
    await dp.feed_update(bot, command_update(ADMIN_ID, f"/approve {p2['id'][:8]} ton:tx_abc123 sent manually"))
    assert any("Подтверждено" in t for t in sent_texts(fake, ADMIN_ID))
    assert any("ton:tx_abc123" in t for t in sent_texts(fake, uid))
    async with sf() as s:
        u = await s.get(User, uid)
        assert u is not None and u.locked_sparks == 0 and u.balance_sparks == 17_000 and u.total_withdrawn_sparks == 3_000
        row = await s.get(PayoutRequest, p2["id"])
        assert row is not None and row.status == "approved" and row.tx_ref == "ton:tx_abc123"

    # Admin creates promo, player redeems in chat; block stops new payout, unblock restores.
    await dp.feed_update(bot, command_update(ADMIN_ID, "/promo_create BENCH50 5 10 0 24"))
    fake.calls.clear()
    await dp.feed_update(bot, command_update(uid, "/promo bench50"))
    assert any("bench50" in t.lower() or "BENCH50" in t for t in sent_texts(fake, uid))
    async with sf() as s:
        u = await s.get(User, uid)
        assert u is not None and u.balance_sparks == 17_500 and u.wager_remaining_sparks == 1_500

    await dp.feed_update(bot, command_update(ADMIN_ID, f"/block {uid} antifraud check"))
    fake.calls.clear()
    await dp.feed_update(bot, command_update(uid, "/payout 25 @lucky_receiver"))
    assert any("Заявка не создана" in t for t in sent_texts(fake, uid))
    await dp.feed_update(bot, command_update(ADMIN_ID, f"/unblock {uid}"))
    async with sf() as s:
        assert (await s.get(User, uid)).is_blocked is False  # type: ignore[union-attr]
