"""Bot handlers: /start deep links, Mini App launch, XTR checkout/refunds, admin ops.

Admin payout approval is stateless (restart-safe): inline approve returns a pre-filled
/approve <id> <tx_ref> command so no payout can be approved without a settlement reference.
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    PreCheckoutQuery,
    WebAppInfo,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from novadrop.catalog import SPARKS_PER_STAR
from novadrop.config import Settings
from novadrop.errors import DomainError
from novadrop.models import User
from novadrop.security import is_valid_ton_address
from novadrop.services import admin_ops, payments, payouts, progression, seeds, users

log = logging.getLogger("novadrop.bot")


@dataclass(slots=True)
class BotServices:
    settings: Settings
    session_factory: async_sessionmaker[AsyncSession]
    bot_username: str = ""

    def webapp_url(self) -> str:
        return self.settings.public_url if self.settings.public_url.startswith("https://") else ""

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.settings.admin_ids


class PayoutActionCB(CallbackData, prefix="po"):
    action: str  # ask_approve | reject
    payout_id: str


def fmt_stars(sparks: int) -> str:
    sign = "-" if sparks < 0 else ""
    value = abs(sparks)
    whole, frac = divmod(value, SPARKS_PER_STAR)
    if frac == 0:
        return f"{sign}{whole:,}".replace(",", " ") + " ⭐"
    return f"{sign}{whole:,}".replace(",", " ") + f".{frac:02d} ⭐"


def parse_stars_arg(raw: str, *, lo_sparks: int, hi_sparks: int) -> int:
    try:
        value = Decimal(raw.strip().replace(",", "."))
    except InvalidOperation as exc:
        raise DomainError("BAD_STARS", "Некорректное число звёзд.") from exc
    if not value.is_finite() or value < 0 or -value.as_tuple().exponent > 2:
        raise DomainError("BAD_STARS", "Укажи неотрицательную сумму с точностью до двух знаков (1 ⭐ = 100 искр).")
    sparks = int(value * SPARKS_PER_STAR)
    if not lo_sparks <= sparks <= hi_sparks:
        raise DomainError(
            "OUT_OF_RANGE",
            f"Сумма должна быть от {fmt_stars(lo_sparks)} до {fmt_stars(hi_sparks)}.",
        )
    return sparks


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def app_keyboard(services: BotServices) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    url = services.webapp_url()
    if url:
        rows.append([InlineKeyboardButton(text="Открыть NOVADROP", web_app=WebAppInfo(url=url))])
    if services.settings.channel_link():
        rows.append([InlineKeyboardButton(text="Новостной канал", url=services.settings.channel_link())])
    return InlineKeyboardMarkup(inline_keyboard=rows or [[InlineKeyboardButton(text="Баланс", callback_data="noop:balance")]])


def _admin_only(message: Message, services: BotServices) -> bool:
    return message.from_user is not None and services.is_admin(message.from_user.id)


async def _safe_send(bot: Bot, chat_id: int, text: str, **kwargs: Any) -> None:
    try:
        await bot.send_message(chat_id, text, **kwargs)
    except (TelegramForbiddenError, TelegramBadRequest) as exc:
        log.info("notify skipped chat_id=%s: %s", chat_id, exc.__class__.__name__)
    except TelegramAPIError as exc:
        log.warning("notify failed chat_id=%s: %s", chat_id, exc)


async def notify_admins(bot: Bot, services: BotServices, text: str) -> None:
    for admin_id in list(services.settings.admin_ids)[:10]:
        await _safe_send(bot, admin_id, text)


def _welcome_text(services: BotServices, user: User) -> str:
    url_note = ""
    if not services.webapp_url():
        url_note = (
            "\n\n<i>Мини-приложение откроется кнопкой после настройки PUBLIC_URL=https://… "
            "(для локального запуска подними HTTPS-туннель).</i>"
        )
    return (
        f"<b>{esc(services.settings.app_name)}</b> — кейсы, Mines, Комета и Орбита на Telegram Stars.\n\n"
        f"Баланс: <b>{fmt_stars(user.balance_sparks)}</b>\n"
        f"• Ежедневный кейс с серией до 7 дней и осколками Новы\n"
        f"• 3 платных кейса с открытыми шансами дропа\n"
        f"• Mines 5×5, кубик «Комета», колесо «Орбита» — проверяемые seed'ы\n"
        f"• Задания, рефералка (+5% с пополнений друзей) и заявки на выплату\n\n"
        f"<code>/balance</code> · <code>/promo КОД</code> · <code>/fair</code> · <code>/help</code>"
        f"{url_note}"
    )


def build_router(services: BotServices) -> Router:
    router = Router(name="novadrop")
    settings = services.settings
    sf = services.session_factory

    @router.message(CommandStart())
    async def cmd_start(message: Message, command: CommandObject) -> None:
        if message.from_user is None:
            return
        tg_user = message.from_user
        start_arg = (command.args or "").strip()[:64]
        async with sf.begin() as session:
            user, created = await users.upsert_user(
                session,
                tg_id=tg_user.id,
                username=tg_user.username or "",
                first_name=tg_user.first_name or "",
                last_name=tg_user.last_name or "",
                language_code=tg_user.language_code or "ru",
                is_premium=bool(tg_user.is_premium),
                start_param=start_arg,
                tz=settings.timezone(),
            )
        text = _welcome_text(services, user)
        promo_hint = users.extract_promo_from_start(start_arg)
        if promo_hint:
            text += f"\n\nПромокод из ссылки: <code>{esc(promo_hint)}</code> — активируй: <code>/promo {esc(promo_hint)}</code>"
        if created:
            log.info("new user tg_id=%s ref=%s", user.tg_id, user.referrer_id)
        await message.answer(text, reply_markup=app_keyboard(services), disable_web_page_preview=True)

    @router.message(Command("app"))
    async def cmd_app(message: Message) -> None:
        if message.from_user is None:
            return
        async with sf.begin() as session:
            user = await users.lock_user(session, message.from_user.id)
        await message.answer(
            f"<b>{esc(settings.app_name)}</b> · баланс {fmt_stars(user.balance_sparks)}",
            reply_markup=app_keyboard(services),
        )

    @router.callback_query(F.data == "noop:balance")
    async def cb_noop_balance(query: CallbackQuery) -> None:
        if query.from_user is None:
            await query.answer()
            return
        async with sf() as session:
            user = await session.get(User, query.from_user.id)
        balance = user.balance_sparks if user else 0
        await query.answer(f"Баланс: {fmt_stars(balance)}", show_alert=True)

    @router.message(Command("balance"))
    async def cmd_balance(message: Message) -> None:
        if message.from_user is None:
            return
        async with sf.begin() as session:
            user, _ = await users.upsert_user(
                session,
                tg_id=message.from_user.id,
                username=message.from_user.username or "",
                first_name=message.from_user.first_name or "",
                tz=settings.timezone(),
            )
        lines = [
            f"Баланс: <b>{fmt_stars(user.balance_sparks)}</b>",
            f"В hold (выплаты): {fmt_stars(user.locked_sparks)}",
        ]
        if user.wager_remaining_sparks:
            lines.append(f"Оборот до выплат: {fmt_stars(user.wager_remaining_sparks)}")
        if user.debt_sparks:
            lines.append(f"Удержание после возврата: {fmt_stars(user.debt_sparks)}")
        lines.append(f"Оборот всего: {fmt_stars(user.total_wagered_sparks)} · серия: {user.daily_streak} дн.")
        await message.answer("\n".join(lines))

    @router.message(Command("help"))
    async def cmd_help(message: Message) -> None:
        if message.from_user is None:
            return
        lines = [
            f"<b>{esc(settings.app_name)} — команды</b>",
            "/app — открыть мини-приложение",
            "/balance — баланс и условия выплаты",
            "/promo &lt;КОД&gt; — активировать промокод",
            "/payout &lt;звёзды&gt; &lt;TON-адрес или @username&gt; — заявка на выплату",
            "/fair — активный hash server seed и твой client seed",
        ]
        if _admin_only(message, services):
            lines += [
                "",
                "<b>Админ</b>",
                "/admin — сводка и обязательства",
                "/payouts — очередь выплат",
                "/approve &lt;id&gt; &lt;tx_ref&gt; [заметка]",
                "/reject &lt;id&gt; [причина]",
                "/promo_create &lt;КОД&gt; &lt;звёзды&gt; &lt;лимит&gt; [мин.оборот ⭐] [часы]",
                "/grant &lt;tg_id&gt; &lt;звёзды&gt; · /block &lt;tg_id&gt; [причина] · /unblock &lt;tg_id&gt;",
                "/seed · /seed_rotate · /refund &lt;charge_id&gt;",
            ]
        await message.answer("\n".join(lines))

    @router.message(Command("fair"))
    async def cmd_fair(message: Message) -> None:
        if message.from_user is None:
            return
        async with sf.begin() as session:
            user = await users.lock_user(session, message.from_user.id)
            fair = await seeds.fairness_overview(session, user)
        active = fair["active"]
        await message.answer(
            "<b>Проверяемая честность</b>\n"
            f"Seed #{active['seed_id']} commitment:\n<code>{active['public_hash']}</code>\n"
            f"Client seed: <code>{esc(user.client_seed)}</code>\n"
            f"Nonce: <code>{user.nonce}</code>\n"
            "После ротации seed раскрывается — проверка любого раунда в разделе «Профиль → Честность»."
        )

    @router.message(Command("promo"))
    async def cmd_promo(message: Message, command: CommandObject) -> None:
        if message.from_user is None:
            return
        if not command.args:
            await message.answer("Формат: <code>/promo NOVA2026</code>")
            return
        try:
            async with sf.begin() as session:
                await users.upsert_user(
                    session,
                    tg_id=message.from_user.id,
                    username=message.from_user.username or "",
                    first_name=message.from_user.first_name or "",
                    tz=settings.timezone(),
                )
                result = await progression.redeem_promo(
                    session,
                    user_id=message.from_user.id,
                    raw_code=command.args,
                )
            await message.answer(
                f"Промокод <b>{esc(result['code'])}</b>: +{fmt_stars(result['reward_sparks'])}\n"
                f"Баланс: {fmt_stars(result['wallet']['balance_sparks'])} "
                f"(оборот 3× бонуса перед выплатой)."
            )
        except DomainError as exc:
            await message.answer(f"Промокод не активирован: {esc(exc.message)}")

    @router.message(Command("payout"))
    async def cmd_payout(message: Message, command: CommandObject) -> None:
        if message.from_user is None:
            return
        parts = (command.args or "").split()
        if len(parts) != 2:
            await message.answer("Формат: <code>/payout 25 @username</code> или <code>/payout 50 UQ…</code>")
            return
        try:
            amount = parse_stars_arg(parts[0], lo_sparks=2_500, hi_sparks=500_000)
            target = parts[1]
            # Friendly TON addresses (UQ…/EQ…) are often purely alphanumeric: detect them
            # before treating bare words as usernames so /payout 50 EQ… is not misrouted.
            if target.startswith("@"):
                method = "manual"
            elif is_valid_ton_address(target) or len(target) == 48 or ":" in target:
                method = "ton"
            else:
                method = "manual"
            async with sf.begin() as session:
                await users.upsert_user(
                    session,
                    tg_id=message.from_user.id,
                    username=message.from_user.username or "",
                    first_name=message.from_user.first_name or "",
                    tz=settings.timezone(),
                )
                result = await payouts.request_payout(
                    session,
                    settings,
                    user_id=message.from_user.id,
                    amount_sparks=amount,
                    method=method,
                    destination=target,
                )
            p = result["payout"]
            await message.answer(
                f"Заявка <code>{p['id'][:10]}</code> создана: {fmt_stars(p['amount_sparks'])} → "
                f"к отправке <b>{fmt_stars(p['net_sparks'])}</b> ({esc(p['method'])}).\n"
                "Сумма удержана в hold до проверки оператором."
            )
            if message.bot:
                await notify_admins(
                    message.bot,
                    services,
                    f"Новая заявка #{p['id'][:10]} от <code>{message.from_user.id}</code>: "
                    f"{fmt_stars(p['net_sparks'])} ({esc(p['method'])} → {esc(p['destination'])}). /payouts",
                )
        except DomainError as exc:
            await message.answer(f"Заявка не создана: {esc(exc.message)}")

    # --- Stars checkout ---
    @router.pre_checkout_query()
    async def on_precheckout(query: PreCheckoutQuery) -> None:
        try:
            async with asyncio.timeout(7.0):
                async with sf.begin() as session:
                    error = await payments.precheckout_error(
                        session,
                        settings,
                        from_user_id=query.from_user.id,
                        currency=query.currency,
                        total_amount=query.total_amount,
                        invoice_payload=query.invoice_payload,
                    )
            if error:
                await query.answer(ok=False, error_message=error)
            else:
                await query.answer(ok=True)
        except TimeoutError:
            await query.answer(ok=False, error_message="Сервер проверяет счёт дольше обычного — попробуй ещё раз.")
        except DomainError as exc:
            await query.answer(ok=False, error_message=exc.message[:200])
        except Exception:
            log.exception("precheckout failed query_id=%s", query.id)
            await query.answer(ok=False, error_message="Временная ошибка проверки счёта — попробуй ещё раз.")

    @router.message(F.successful_payment)
    async def on_successful_payment(message: Message) -> None:
        if message.from_user is None or message.successful_payment is None:
            return
        sp = message.successful_payment
        try:
            async with sf.begin() as session:
                await users.upsert_user(
                    session,
                    tg_id=message.from_user.id,
                    username=message.from_user.username or "",
                    first_name=message.from_user.first_name or "",
                    tz=settings.timezone(),
                )
                result = await payments.credit_successful_payment(
                    session,
                    settings,
                    tg_id=message.from_user.id,
                    currency=sp.currency,
                    total_amount=sp.total_amount,
                    invoice_payload=sp.invoice_payload,
                    telegram_charge_id=sp.telegram_payment_charge_id,
                    provider_charge_id=sp.provider_payment_charge_id or "",
                )
        except DomainError as exc:
            log.error(
                "paid invoice rejected tg_id=%s charge=%s code=%s",
                message.from_user.id,
                sp.telegram_payment_charge_id,
                exc.code,
            )
            if message.bot:
                await notify_admins(
                    message.bot,
                    services,
                    f"Оплаченный счёт требует ручной сверки: user=<code>{message.from_user.id}</code> "
                    f"charge=<code>{esc(sp.telegram_payment_charge_id)}</code> amount={sp.total_amount} XTR ({esc(exc.code)}).",
                )
            await message.answer(
                "Оплата прошла, зачисление отправлено на ручную сверку оператору. "
                f"Код операции: <code>{esc(sp.telegram_payment_charge_id)}</code>."
            )
            return

        if result["already_processed"]:
            await message.answer(f"Платёж уже был зачислен ранее. Баланс: {fmt_stars(result['wallet']['balance_sparks'])}")
            return
        bonus_line = f" + {fmt_stars(result['bonus_sparks'])} бонусом" if result["bonus_sparks"] else ""
        repay_line = (
            f"\nПогашено удержание возврата: {fmt_stars(result['debt_repaid_sparks'])}"
            if result["debt_repaid_sparks"]
            else ""
        )
        await message.answer(
            f"Зачислено <b>{fmt_stars(result['base_sparks'])}</b>{bonus_line}.{repay_line}\n"
            f"Баланс: <b>{fmt_stars(result['wallet']['balance_sparks'])}</b>\n"
            f"Минимальный оборот перед выплатой: {fmt_stars(result['wallet']['wager_remaining_sparks'])}.",
            reply_markup=app_keyboard(services),
        )

    @router.message(F.refunded_payment)
    async def on_refunded_payment(message: Message) -> None:
        if message.from_user is None or message.refunded_payment is None:
            return
        rp = message.refunded_payment
        async with sf.begin() as session:
            result = await payments.apply_star_refund(
                session,
                tg_id=message.from_user.id,
                telegram_charge_id=rp.telegram_payment_charge_id,
            )
        if not result.get("known_charge"):
            log.warning("refund for unknown charge=%s user=%s", rp.telegram_payment_charge_id, message.from_user.id)
            if message.bot:
                await notify_admins(
                    message.bot,
                    services,
                    f"Возврат по неизвестному charge <code>{esc(rp.telegram_payment_charge_id)}</code> "
                    f"user=<code>{message.from_user.id}</code>.",
                )
            return
        deficit = int(result.get("deficit_sparks") or 0)
        if deficit > 0:
            await message.answer(
                f"Возврат Stars применён. Недостающая сумма списана в удержание: {fmt_stars(deficit)} — "
                "погасится при следующем пополнении."
            )
            if message.bot:
                await notify_admins(
                    message.bot,
                    services,
                    f"Chargeback с дефицитом {fmt_stars(deficit)} у <code>{message.from_user.id}</code> "
                    f"charge=<code>{esc(rp.telegram_payment_charge_id)}</code>.",
                )
        elif not result.get("already_refunded"):
            await message.answer("Возврат Stars применён к балансу.")

    # --- Admin ---
    async def _resolve_payout_id(session: AsyncSession, token: str) -> str:
        return await payouts.resolve_payout_id(session, token)

    def _payout_admin_kb(payout_id: str, status: str) -> InlineKeyboardMarkup | None:
        if status != "pending":
            return None
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Подтвердить (нужен tx)",
                        callback_data=PayoutActionCB(action="ask_approve", payout_id=payout_id).pack(),
                    ),
                    InlineKeyboardButton(
                        text="Отклонить",
                        callback_data=PayoutActionCB(action="reject", payout_id=payout_id).pack(),
                    ),
                ]
            ]
        )

    def _pending_card(item: dict[str, Any]) -> str:
        debt = int(item.get("user_debt_sparks") or 0)
        debt_line = f"\n<b>Удержание возврата: {fmt_stars(debt)}</b>" if debt else ""
        return (
            f"Заявка <code>{item['id'][:10]}</code> · {esc(item['status'])}\n"
            f"User: <code>{item['user_id']}</code> ({esc(item.get('user_label') or '')})\n"
            f"Списано в hold: {fmt_stars(item['amount_sparks'])}\n"
            f"К отправке: <b>{fmt_stars(item['net_sparks'])}</b> (комиссия {fmt_stars(item['fee_sparks'])})\n"
            f"Куда ({esc(item['method'])}): <code>{esc(item['destination'])}</code>"
            f"{debt_line}"
        )

    @router.message(Command("admin"))
    async def cmd_admin(message: Message) -> None:
        if not _admin_only(message, services):
            return
        async with sf() as session:
            d = await admin_ops.overview(session, settings)
        mini = "\nПанель в Mini App: вкладка «⚙ Админ»." if services.webapp_url() else ""
        await message.answer(
            f"<b>{esc(settings.app_name)} · админ</b>\n"
            f"Пользователи: {d['users_total']} (активны 24ч: {d['active_24h']}, блок: {d['blocked_count']})\n"
            f"Балансы игроков (обязательство): <b>{fmt_stars(d['balance_sparks'])}</b>\n"
            f"Hold под выплаты: {fmt_stars(d['locked_sparks'])}\n"
            f"Очередь выплат: {d['pending_payouts_count']} на {fmt_stars(d['pending_payouts_sparks'])}\n"
            f"Оборот ставок: {fmt_stars(d['wagered_sparks'])} · выплачено в игры: {fmt_stars(d['won_sparks'])}\n"
            f"Игровой GGR: {fmt_stars(d['ggr_sparks'])}\n"
            f"Депозиты: {fmt_stars(d['deposited_sparks'])} · выводы: {fmt_stars(d['withdrawn_sparks'])}\n"
            f"Net cash после обязательств: {fmt_stars(d['net_cash_sparks'])}\n"
            f"Активные Stars-платежи: {d['stars_credited_xtr']} XTR · удержания chargeback: {fmt_stars(d['debt_sparks'])}\n"
            f"Активные Mines: {d['active_mines_count']} · seed #{d['active_seed']['seed_id']}"
            f"{mini}",
            disable_web_page_preview=True,
        )

    @router.message(Command("payouts"))
    async def cmd_payouts(message: Message) -> None:
        if not _admin_only(message, services):
            return
        async with sf() as session:
            items = await payouts.list_pending_payouts(session, limit=10)
        if not items:
            await message.answer("Очередь выплат пуста.")
            return
        await message.answer(f"Ожидают проверки: <b>{len(items)}</b> (показаны старейшие 10)")
        for item in items:
            await message.answer(
                _pending_card(item),
                reply_markup=_payout_admin_kb(item["id"], item["status"]),
            )

    @router.callback_query(PayoutActionCB.filter())
    async def on_payout_action(query: CallbackQuery, callback_data: PayoutActionCB) -> None:
        if not services.is_admin(query.from_user.id):
            await query.answer("Недостаточно прав.", show_alert=True)
            return
        if callback_data.action == "ask_approve":
            await query.answer(
                f"Сначала отправь перевод, затем подтверди референс:\n/approve {callback_data.payout_id[:10]} <tx_ref>",
                show_alert=True,
            )
            if isinstance(query.message, Message):
                await query.message.answer(
                    f"Подтверждение <code>{callback_data.payout_id[:10]}</code>:\n"
                    f"<code>/approve {callback_data.payout_id[:10]} TX_HASH_ИЛИ_РЕФ</code>"
                )
            return
        if callback_data.action == "reject":
            try:
                async with sf.begin() as session:
                    result = await payouts.review_payout(
                        session,
                        admin_id=query.from_user.id,
                        payout_id=callback_data.payout_id,
                        approve=False,
                        note=f"Отклонено админом {query.from_user.id}",
                    )
                p = result["payout"]
                if isinstance(query.message, Message):
                    await query.message.edit_text(
                        f"ОТКЛОНЕНО · <code>{p['id'][:10]}</code> · hold {fmt_stars(p['amount_sparks'])} возвращён игроку "
                        f"<code>{result['user_id']}</code>.",
                        reply_markup=None,
                    )
                if query.bot:
                    await _safe_send(
                        query.bot,
                        result["user_id"],
                        f"Заявка <code>{p['id'][:10]}</code> отклонена — {fmt_stars(p['amount_sparks'])} возвращены на баланс.",
                    )
                await query.answer("Hold возвращён игроку.")
            except DomainError as exc:
                await query.answer(exc.message, show_alert=True)

    @router.message(Command("approve"))
    async def cmd_approve(message: Message, command: CommandObject) -> None:
        if not _admin_only(message, services):
            return
        parts = (command.args or "").split(maxsplit=2)
        if len(parts) < 2:
            await message.answer("Формат: <code>/approve &lt;id&gt; &lt;tx_ref&gt; [заметка]</code>")
            return
        try:
            async with sf.begin() as session:
                pid = await _resolve_payout_id(session, parts[0])
                result = await payouts.review_payout(
                    session,
                    admin_id=message.from_user.id,  # type: ignore[union-attr]
                    payout_id=pid,
                    approve=True,
                    tx_ref=parts[1],
                    note=parts[2] if len(parts) > 2 else "",
                )
            p = result["payout"]
            await message.answer(
                f"Подтверждено <code>{p['id'][:10]}</code>: {fmt_stars(p['net_sparks'])} → "
                f"<code>{esc(p['destination'])}</code>\ntx: <code>{esc(p['tx_ref'])}</code>"
            )
            if message.bot:
                await _safe_send(
                    message.bot,
                    result["user_id"],
                    f"Выплата <code>{p['id'][:10]}</code> подтверждена: <b>{fmt_stars(p['net_sparks'])}</b>.\n"
                    f"Референс: <code>{esc(p['tx_ref'])}</code>",
                )
        except DomainError as exc:
            await message.answer(f"Не подтверждено: {esc(exc.message)}")

    @router.message(Command("reject"))
    async def cmd_reject(message: Message, command: CommandObject) -> None:
        if not _admin_only(message, services):
            return
        parts = (command.args or "").split(maxsplit=1)
        if not parts or not parts[0]:
            await message.answer("Формат: <code>/reject &lt;id&gt; [причина]</code>")
            return
        try:
            async with sf.begin() as session:
                pid = await _resolve_payout_id(session, parts[0])
                result = await payouts.review_payout(
                    session,
                    admin_id=message.from_user.id,  # type: ignore[union-attr]
                    payout_id=pid,
                    approve=False,
                    note=parts[1] if len(parts) > 1 else "Отклонено оператором",
                )
            p = result["payout"]
            await message.answer(f"Отклонено <code>{p['id'][:10]}</code>, hold возвращён.")
            if message.bot:
                await _safe_send(
                    message.bot,
                    result["user_id"],
                    f"Заявка <code>{p['id'][:10]}</code> отклонена — {fmt_stars(p['amount_sparks'])} возвращены."
                    + (f"\nПричина: {esc(p['review_note'])}" if p["review_note"] else ""),
                )
        except DomainError as exc:
            await message.answer(f"Не отклонено: {esc(exc.message)}")

    @router.message(Command("promo_create"))
    async def cmd_promo_create(message: Message, command: CommandObject) -> None:
        if not _admin_only(message, services):
            return
        parts = (command.args or "").split()
        if len(parts) < 3:
            await message.answer("Формат: <code>/promo_create КОД звёзды лимит [мин_оборот_⭐] [часы]</code>")
            return
        try:
            reward = parse_stars_arg(parts[1], lo_sparks=100, hi_sparks=1_000_000)
            uses = int(parts[2])
            min_wager = parse_stars_arg(parts[3], lo_sparks=0, hi_sparks=10_000_000) if len(parts) > 3 else 0
            hours = int(parts[4]) if len(parts) > 4 and int(parts[4]) > 0 else None
            async with sf.begin() as session:
                created = await admin_ops.create_promo(
                    session,
                    actor_id=message.from_user.id,  # type: ignore[union-attr]
                    raw_code=parts[0],
                    raw_reward_sparks=reward,
                    raw_max_uses=uses,
                    raw_min_wagered_sparks=min_wager,
                    raw_expires_in_hours=hours,
                )
            promo = created["promo"]
            exp = (promo["expires_at"] or "")[:16].replace("T", " ")
            await message.answer(
                f"Промокод <code>{promo['code']}</code>: {fmt_stars(promo['reward_sparks'])} × {promo['max_uses']} активаций"
                + (f", мин. оборот {fmt_stars(promo['min_wagered_sparks'])}" if promo["min_wagered_sparks"] else "")
                + (f", до {exp} UTC" if exp else "")
                + f"\nДиплинк: <code>/start promo_{promo['code']}</code>"
            )
        except (ValueError, InvalidOperation):
            await message.answer("Проверь числа: звёзды (до 2 знаков), лимит и часы — целые.")
        except DomainError as exc:
            await message.answer(f"Не создано: {esc(exc.message)}")

    @router.message(Command("grant"))
    async def cmd_grant(message: Message, command: CommandObject) -> None:
        if not _admin_only(message, services):
            return
        parts = (command.args or "").split()
        if len(parts) != 2 or not parts[0].isdigit():
            await message.answer("Формат: <code>/grant tg_id звёзды</code>")
            return
        try:
            target_id = int(parts[0])
            amount = parse_stars_arg(parts[1], lo_sparks=100, hi_sparks=1_000_000)
            async with sf.begin() as session:
                granted = await admin_ops.grant_sparks(
                    session,
                    actor_id=message.from_user.id,  # type: ignore[union-attr]
                    raw_tg_id=target_id,
                    raw_amount_sparks=amount,
                )
            bal = granted["wallet"]["balance_sparks"]
            await message.answer(f"Выдано {fmt_stars(amount)} → <code>{target_id}</code>. Баланс: {fmt_stars(bal)}")
        except DomainError as exc:
            await message.answer(f"Не выдано: {esc(exc.message)}")

    @router.message(Command("block"))
    async def cmd_block(message: Message, command: CommandObject) -> None:
        if not _admin_only(message, services):
            return
        parts = (command.args or "").split(maxsplit=1)
        if not parts or not parts[0].isdigit():
            await message.answer("Формат: <code>/block tg_id [причина]</code>")
            return
        target_id = int(parts[0])
        reason = (parts[1] if len(parts) > 1 else "Ограничение оператора")[:240]
        try:
            async with sf.begin() as session:
                await admin_ops.set_user_block(
                    session,
                    settings,
                    actor_id=message.from_user.id,  # type: ignore[union-attr]
                    raw_tg_id=target_id,
                    blocked=True,
                    reason=reason,
                )
        except DomainError as exc:
            await message.answer(f"Не заблокирован: {esc(exc.message)}")
            return
        await message.answer(f"Заблокирован <code>{target_id}</code>. Активные hold при отклонении вернутся штатно.")

    @router.message(Command("unblock"))
    async def cmd_unblock(message: Message, command: CommandObject) -> None:
        if not _admin_only(message, services) or not command.args or not command.args.split()[0].isdigit():
            return
        target_id = int(command.args.split()[0])
        try:
            async with sf.begin() as session:
                await admin_ops.set_user_block(
                    session,
                    settings,
                    actor_id=message.from_user.id,  # type: ignore[union-attr]
                    raw_tg_id=target_id,
                    blocked=False,
                )
        except DomainError as exc:
            await message.answer(f"Не разблокирован: {esc(exc.message)}")
            return
        await message.answer(f"Разблокирован <code>{target_id}</code>.")

    @router.message(Command("seed"))
    async def cmd_seed(message: Message) -> None:
        if not _admin_only(message, services):
            return
        async with sf.begin() as session:
            active = await seeds.get_active_seed(session)
        await message.answer(
            f"Active seed #{active.id}: <code>{active.public_hash}</code>\n"
            f"Создан: {active.created_at:%Y-%m-%d %H:%M UTC}\nРотация: <code>/seed_rotate</code>"
        )

    @router.message(Command("seed_rotate"))
    async def cmd_seed_rotate(message: Message) -> None:
        if not _admin_only(message, services):
            return
        try:
            async with sf.begin() as session:
                result = await seeds.rotate_seed(session, actor_id=message.from_user.id)  # type: ignore[arg-type]
            rev = result["revealed"]
            act = result["active"]
            await message.answer(
                f"Раскрыт seed #{rev['seed_id']}:\n<code>{rev['server_seed_hex']}</code>\n"
                f"hash: <code>{rev['public_hash']}</code>\n\n"
                f"Новый активный #{act['seed_id']}:\n<code>{act['public_hash']}</code>"
            )
        except DomainError as exc:
            await message.answer(f"Ротация отложена: {esc(exc.message)}")

    @router.message(Command("refund"))
    async def cmd_refund(message: Message, command: CommandObject) -> None:
        if not _admin_only(message, services) or message.bot is None:
            return
        charge_id = (command.args or "").strip()
        if not charge_id:
            await message.answer("Формат: <code>/refund telegram_payment_charge_id</code>")
            return
        async with sf() as session:
            payment = await payments.find_refundable_charge(session, charge_id)
        if payment is None:
            await message.answer("Активный платёж с таким charge_id не найден (уже возвращён или не существует).")
            return
        try:
            ok = await message.bot.refund_star_payment(
                user_id=payment.user_id,
                telegram_payment_charge_id=payment.telegram_charge_id,
            )
        except TelegramAPIError as exc:
            await message.answer(f"Bot API отклонил возврат: {esc(exc.message)}")
            return
        await message.answer(
            f"refundStarPayment({payment.user_id}, {esc(charge_id[:18])}…) → {ok}.\n"
            "Списание с баланса применится автоматически при апдейте refunded_payment."
        )

    return router


async def make_channel_checker(bot: Bot, settings: Settings) -> Any:
    channel = settings.required_channel
    chat_ref: int | str = int(channel) if re.fullmatch(r"-?\d{5,20}", channel) else channel

    async def check(user_id: int) -> bool:
        try:
            member = await bot.get_chat_member(chat_ref, user_id)
        except TelegramAPIError as exc:
            log.error("get_chat_member failed channel=%s: %s", channel, exc)
            raise DomainError(
                "CHANNEL_CHECK_FAILED",
                "Проверка подписки временно недоступна — проверь права бота в канале.",
                status=503,
            ) from exc
        if member.status in {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.MEMBER}:
            return True
        return member.status == ChatMemberStatus.RESTRICTED and bool(getattr(member, "is_member", False))

    return check


async def configure_menu_button(bot: Bot, settings: Settings) -> None:
    if not settings.public_url.startswith("https://"):
        log.warning("PUBLIC_URL is not https:// — WebApp menu button skipped until HTTPS URL is set")
        return
    try:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text=settings.app_name[:14], web_app=WebAppInfo(url=settings.public_url))
        )
    except TelegramAPIError as exc:
        log.warning("set_chat_menu_button failed: %s", exc)
