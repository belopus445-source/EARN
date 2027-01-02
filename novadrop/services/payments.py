"""Telegram Stars (XTR) invoices: signed payloads, pre-checkout validation, idempotent credit, refunds."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from dataclasses import dataclass
from typing import Any

from aiogram import Bot
from aiogram.types import LabeledPrice
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop import economy
from novadrop.catalog import (
    BONUS_WAGER_MULT_BPS,
    DEPOSIT_WAGER_MULT_BPS,
    REF_DEPOSIT_BONUS_BPS,
    STAR_PACKS,
    StarPack,
)
from novadrop.config import Settings
from novadrop.errors import bad_request, bot_unavailable, conflict
from novadrop.models import AuditLog, StarPayment
from novadrop.services.users import (
    credit_referrer_deposit_share,
    ensure_playable,
    lock_user,
)
from novadrop.timeutil import to_iso, utcnow

PAYLOAD_VERSION = "nd1"
PAYLOAD_TTL_SEC = 1800
PRECHECKOUT_GRACE_SEC = 120
PAYLOAD_RE = re.compile(
    r"nd1\.(\d{1,19})\.([a-z0-9_]{3,24})\.(\d{10,12})\.([0-9a-f]{24})"
)


@dataclass(frozen=True, slots=True)
class InvoicePayload:
    user_id: int
    pack_id: str
    expires_at: int


def _payload_sig(secret: str, user_id: int, pack_id: str, expires_at: int) -> str:
    msg = f"{PAYLOAD_VERSION}:{user_id}:{pack_id}:{expires_at}".encode("ascii")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:24]


def build_invoice_payload(
    settings: Settings,
    *,
    user_id: int,
    pack_id: str,
    now_ts: int | None = None,
    ttl_sec: int = PAYLOAD_TTL_SEC,
) -> str:
    secret = settings.effective_payload_secret
    if not secret:
        raise bot_unavailable()
    if pack_id not in STAR_PACKS:
        raise bad_request("UNKNOWN_PACK", "Неизвестный пакет пополнения.")
    ts = int(time.time()) if now_ts is None else now_ts
    exp = ts + ttl_sec
    payload = f"{PAYLOAD_VERSION}.{user_id}.{pack_id}.{exp}.{_payload_sig(secret, user_id, pack_id, exp)}"
    if len(payload.encode("utf-8")) > 128:
        raise ValueError("invoice payload exceeds Bot API 128-byte limit")
    return payload


def parse_invoice_payload(
    settings: Settings,
    payload: str,
    *,
    now_ts: int | None = None,
    grace_sec: int = 0,
) -> InvoicePayload:
    secret = settings.effective_payload_secret
    if not secret or not isinstance(payload, str) or len(payload) > 128:
        raise bad_request("BAD_INVOICE_PAYLOAD", "Некорректный payload счёта.")
    match = PAYLOAD_RE.fullmatch(payload)
    if match is None:
        raise bad_request("BAD_INVOICE_PAYLOAD", "Некорректный формат payload счёта.")
    user_id = int(match.group(1))
    pack_id = match.group(2)
    expires_at = int(match.group(3))
    sig = match.group(4)
    expected = _payload_sig(secret, user_id, pack_id, expires_at)
    if not hmac.compare_digest(sig, expected):
        raise bad_request("BAD_INVOICE_SIGNATURE", "Подпись счёта не совпала.")
    ts = int(time.time()) if now_ts is None else now_ts
    if ts > expires_at + grace_sec:
        raise bad_request("INVOICE_EXPIRED", "Счёт устарел — создай новый.")
    return InvoicePayload(user_id=user_id, pack_id=pack_id, expires_at=expires_at)


def packs_public() -> list[dict[str, Any]]:
    return [
        {
            "id": pack.id,
            "title": pack.title,
            "stars": pack.stars,
            "base_sparks": pack.base_sparks,
            "bonus_sparks": pack.bonus_sparks,
            "total_sparks": pack.base_sparks + pack.bonus_sparks,
        }
        for pack in STAR_PACKS.values()
    ]


async def create_stars_invoice(
    session: AsyncSession,
    settings: Settings,
    *,
    bot: Bot | None,
    user_id: int,
    pack_id: Any,
) -> dict[str, Any]:
    if bot is None or not settings.bot_enabled:
        raise bot_unavailable()
    if not isinstance(pack_id, str) or pack_id not in STAR_PACKS:
        raise bad_request("UNKNOWN_PACK", "Неизвестный пакет пополнения.")
    pack: StarPack = STAR_PACKS[pack_id]
    user = await lock_user(session, user_id)
    ensure_playable(user)
    payload = build_invoice_payload(settings, user_id=user_id, pack_id=pack.id)
    description = f"{pack.base_sparks // 100} ⭐ искр на баланс {settings.app_name}"
    if pack.bonus_sparks:
        description += f" + {pack.bonus_sparks // 100:g} ⭐ бонусом"
    link = await bot.create_invoice_link(
        title=pack.title[:32],
        description=description[:255],
        payload=payload,
        currency="XTR",
        prices=[LabeledPrice(label=f"{pack.stars} Stars", amount=pack.stars)],
    )
    return {"pack_id": pack.id, "stars": pack.stars, "invoice_link": link, "expires_in_sec": PAYLOAD_TTL_SEC}


async def precheckout_error(
    session: AsyncSession,
    settings: Settings,
    *,
    from_user_id: int,
    currency: str,
    total_amount: int,
    invoice_payload: str,
    now_ts: int | None = None,
) -> str | None:
    """Returns None when PreCheckoutQuery is valid, else a short user-facing rejection reason."""
    try:
        parsed = parse_invoice_payload(
            settings,
            invoice_payload,
            now_ts=now_ts,
            grace_sec=PRECHECKOUT_GRACE_SEC,
        )
    except Exception:
        return "Счёт устарел или повреждён. Создай новый счёт в NOVADROP."
    if parsed.user_id != from_user_id:
        return "Счёт выписан другому аккаунту Telegram."
    pack = STAR_PACKS.get(parsed.pack_id)
    if pack is None or currency != "XTR" or total_amount != pack.stars:
        return "Сумма счёта изменилась. Создай новый счёт."
    user = await lock_user(session, from_user_id)
    if user.is_blocked:
        return "Аккаунт ограничен оператором."
    return None


async def credit_successful_payment(
    session: AsyncSession,
    settings: Settings,
    *,
    tg_id: int,
    currency: str,
    total_amount: int,
    invoice_payload: str,
    telegram_charge_id: str,
    provider_charge_id: str,
) -> dict[str, Any]:
    if not telegram_charge_id or len(telegram_charge_id) > 128:
        raise bad_request("BAD_CHARGE_ID", "Пустой telegram_payment_charge_id.")
    # Money already arrived: enforce signature, owner and amount; do not fail on invoice TTL.
    parsed = parse_invoice_payload(settings, invoice_payload, grace_sec=365 * 86400)
    if parsed.user_id != tg_id:
        raise bad_request("PAYMENT_OWNER_MISMATCH", "Плательщик не совпадает с владельцем счёта.")
    pack = STAR_PACKS.get(parsed.pack_id)
    if pack is None or currency != "XTR" or total_amount != pack.stars:
        raise bad_request("PAYMENT_AMOUNT_MISMATCH", "Сумма платежа не совпадает с пакетом.")

    user = await lock_user(session, tg_id)
    existing = await session.get(StarPayment, telegram_charge_id, with_for_update=True)
    if existing is not None:
        if existing.user_id != tg_id:
            raise conflict("CHARGE_OWNER_CONFLICT", "Charge ID привязан к другому пользователю.")
        snap = await economy.wallet_snapshot(session, tg_id)
        return {
            "already_processed": True,
            "charge_id": telegram_charge_id,
            "base_sparks": existing.base_sparks,
            "bonus_sparks": existing.bonus_sparks,
            "debt_repaid_sparks": 0,
            "ref_share_sparks": 0,
            "wallet": snap.to_dict(),
        }

    now = utcnow()
    payment = StarPayment(
        telegram_charge_id=telegram_charge_id,
        provider_charge_id=provider_charge_id[:128],
        user_id=tg_id,
        pack_id=pack.id,
        stars=pack.stars,
        base_sparks=pack.base_sparks,
        bonus_sparks=pack.bonus_sparks,
        invoice_payload=invoice_payload[:128],
        status="credited",
        created_at=now,
    )
    session.add(payment)
    await session.flush()

    base_wager = economy.wager_with_multiplier(pack.base_sparks, DEPOSIT_WAGER_MULT_BPS)
    snap, repaid = await economy.topup_with_debt_offset(
        session,
        tg_id,
        base_sparks=pack.base_sparks,
        wager_req=base_wager,
        charge_id=telegram_charge_id,
        pack_id=pack.id,
    )
    if pack.bonus_sparks > 0:
        snap = await economy.credit(
            session,
            tg_id,
            amount=pack.bonus_sparks,
            kind="topup_bonus",
            idem=f"topup:bonus:{telegram_charge_id}",
            wager_req=economy.wager_with_multiplier(pack.bonus_sparks, BONUS_WAGER_MULT_BPS),
            ref_type="star_payment",
            ref_id=telegram_charge_id,
        )
    ref_share = await credit_referrer_deposit_share(
        session,
        user,
        base_sparks=pack.base_sparks,
        bonus_bps=REF_DEPOSIT_BONUS_BPS,
        charge_id=telegram_charge_id,
    )
    session.add(
        AuditLog(
            actor_id=tg_id,
            action="stars_topup_credited",
            target_type="star_payment",
            target_id=telegram_charge_id,
            details_json=json.dumps(
                {
                    "pack_id": pack.id,
                    "stars": pack.stars,
                    "base_sparks": pack.base_sparks,
                    "bonus_sparks": pack.bonus_sparks,
                    "debt_repaid_sparks": repaid,
                    "ref_share_sparks": ref_share,
                }
            ),
            created_at=now,
        )
    )
    snap = await economy.wallet_snapshot(session, tg_id)
    await session.flush()
    return {
        "already_processed": False,
        "charge_id": telegram_charge_id,
        "pack_id": pack.id,
        "stars": pack.stars,
        "base_sparks": pack.base_sparks,
        "bonus_sparks": pack.bonus_sparks,
        "debt_repaid_sparks": repaid,
        "ref_share_sparks": ref_share,
        "wallet": snap.to_dict(),
    }


async def apply_star_refund(
    session: AsyncSession,
    *,
    tg_id: int,
    telegram_charge_id: str,
) -> dict[str, Any]:
    now = utcnow()
    payment = await session.get(StarPayment, telegram_charge_id, with_for_update=True)
    if payment is None:
        session.add(
            AuditLog(
                actor_id=tg_id,
                action="stars_refund_unknown_charge",
                target_type="star_payment",
                target_id=telegram_charge_id,
                details_json="{}",
                created_at=now,
            )
        )
        await session.flush()
        return {"known_charge": False, "charge_id": telegram_charge_id}
    if payment.status.startswith("refunded"):
        return {
            "known_charge": True,
            "already_refunded": True,
            "charge_id": telegram_charge_id,
            "user_id": payment.user_id,
            "deficit_sparks": payment.deficit_sparks,
        }

    total = payment.base_sparks + payment.bonus_sparks
    snap, shortfall = await economy.record_refund_reversal(
        session,
        payment.user_id,
        total_sparks=total,
        charge_id=telegram_charge_id,
    )
    payment.status = "refunded_deficit" if shortfall > 0 else "refunded"
    payment.deficit_sparks = shortfall
    payment.refunded_at = now
    session.add(
        AuditLog(
            actor_id=tg_id,
            action="stars_refund_applied",
            target_type="star_payment",
            target_id=telegram_charge_id,
            details_json=json.dumps({"total_sparks": total, "deficit_sparks": shortfall}),
            created_at=now,
        )
    )
    await session.flush()
    return {
        "known_charge": True,
        "already_refunded": False,
        "charge_id": telegram_charge_id,
        "user_id": payment.user_id,
        "reversed_total_sparks": total,
        "deficit_sparks": shortfall,
        "wallet": snap.to_dict(),
    }


async def find_refundable_charge(session: AsyncSession, charge_id: str) -> StarPayment | None:
    return await session.scalar(
        select(StarPayment).where(
            StarPayment.telegram_charge_id == charge_id,
            StarPayment.status == "credited",
        )
    )


def serialize_payment(payment: StarPayment) -> dict[str, Any]:
    return {
        "charge_id": payment.telegram_charge_id,
        "pack_id": payment.pack_id,
        "stars": payment.stars,
        "status": payment.status,
        "deficit_sparks": payment.deficit_sparks,
        "created_at": to_iso(payment.created_at),
        "refunded_at": to_iso(payment.refunded_at),
    }
