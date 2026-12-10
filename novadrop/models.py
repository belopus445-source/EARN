"""Relational schema. Money columns are integer sparks; balances carry DB non-negative guards."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from novadrop.timeutil import UTCDateTime, utcnow

# SQLite autoincrements only exact INTEGER PRIMARY KEY; keep BIGINT on Postgres.
BigIntPK = BigInteger().with_variant(Integer, "sqlite")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("balance_sparks >= 0", name="ck_users_balance_nonneg"),
        CheckConstraint("locked_sparks >= 0", name="ck_users_locked_nonneg"),
        CheckConstraint("wager_remaining_sparks >= 0", name="ck_users_wager_nonneg"),
        CheckConstraint("debt_sparks >= 0", name="ck_users_debt_nonneg"),
        Index("ix_users_created_at", "created_at"),
        Index("ix_users_referrer_id", "referrer_id"),
    )

    tg_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), default="")
    first_name: Mapped[str] = mapped_column(String(128), default="")
    last_name: Mapped[str] = mapped_column(String(128), default="")
    language_code: Mapped[str] = mapped_column(String(16), default="ru")
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False)

    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    block_reason: Mapped[str] = mapped_column(String(240), default="")

    balance_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    locked_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    wager_remaining_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    debt_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    total_wagered_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_won_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_deposited_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_withdrawn_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    rounds_settled: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    best_win_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    best_mult_bps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    referrer_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.tg_id", ondelete="SET NULL"), nullable=True
    )
    referral_bound_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    referral_activated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    referrals_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    referrals_activated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    referral_earned_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    client_seed: Mapped[str] = mapped_column(String(64), nullable=False)
    nonce: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    last_daily_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    daily_streak: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    daily_best_streak: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    last_seen_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    daily_rounds_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    daily_rounds_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    channel_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    last_payout_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    payout_day: Mapped[date | None] = mapped_column(Date, nullable=True)
    payout_day_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)

    @property
    def display_name(self) -> str:
        full = f"{self.first_name} {self.last_name}".strip()
        if full:
            return full
        if self.username:
            return f"@{self.username}"
        return f"Игрок {str(self.tg_id)[-4:]}"


class WalletTxn(Base):
    __tablename__ = "wallet_txns"
    __table_args__ = (
        Index("ix_wallet_txns_user_created", "user_id", "created_at"),
        Index("ix_wallet_txns_ref", "reference_type", "reference_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    delta_balance: Mapped[int] = mapped_column(BigInteger, nullable=False)
    delta_locked: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    delta_wager_req: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    delta_debt: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    balance_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    locked_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    wager_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    debt_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reference_type: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    reference_id: Mapped[str] = mapped_column(String(96), default="", nullable=False)
    meta_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class ServerSeed(Base):
    __tablename__ = "server_seeds"
    __table_args__ = (Index("ix_server_seeds_active", "is_active"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seed_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    public_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    rotated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class GameRound(Base):
    __tablename__ = "game_rounds"
    __table_args__ = (
        Index("ix_game_rounds_user_created", "user_id", "created_at"),
        Index("ix_game_rounds_status_expires", "status", "expires_at"),
        Index("ix_game_rounds_settled_created", "settled_at"),
        CheckConstraint("bet_sparks > 0", name="ck_rounds_bet_pos"),
        CheckConstraint("payout_sparks >= 0", name="ck_rounds_payout_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    game: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    bet_sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payout_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    mult_bps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    params_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    result_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    mines_mask: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    revealed_mask: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    safe_picks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    server_seed_id: Mapped[int] = mapped_column(Integer, ForeignKey("server_seeds.id"), nullable=False)
    client_seed: Mapped[str] = mapped_column(String(64), nullable=False)
    nonce: Mapped[int] = mapped_column(BigInteger, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class CaseOpen(Base):
    __tablename__ = "case_opens"
    __table_args__ = (
        Index("ix_case_opens_user_created", "user_id", "created_at"),
        Index("ix_case_opens_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    case_id: Mapped[str] = mapped_column(String(24), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # paid | token | daily
    price_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    drop_id: Mapped[str] = mapped_column(String(40), nullable=False)
    drop_title: Mapped[str] = mapped_column(String(80), nullable=False)
    drop_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    rarity: Mapped[str] = mapped_column(String(16), nullable=False)
    sparks_awarded: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    item_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    item_qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    streak_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shield_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    server_seed_id: Mapped[int] = mapped_column(Integer, ForeignKey("server_seeds.id"), nullable=False)
    client_seed: Mapped[str] = mapped_column(String(64), nullable=False)
    nonce: Mapped[int] = mapped_column(BigInteger, nullable=False)
    roll: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("user_id", "item_id", name="uq_inventory_user_item"),
        CheckConstraint("qty >= 0", name="ck_inventory_qty_nonneg"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    item_id: Mapped[str] = mapped_column(String(32), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)


class TaskClaim(Base):
    __tablename__ = "task_claims"
    __table_args__ = (UniqueConstraint("user_id", "task_id", "period_key", name="uq_task_claim"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[str] = mapped_column(String(32), nullable=False)
    period_key: Mapped[str] = mapped_column(String(16), nullable=False)
    reward_sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class PromoCode(Base):
    __tablename__ = "promo_codes"

    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    reward_sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, nullable=False)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    min_wagered_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_by: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class PromoRedemption(Base):
    __tablename__ = "promo_redemptions"
    __table_args__ = (
        UniqueConstraint("code", "user_id", name="uq_promo_user"),
        Index("ix_promo_redemptions_user", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(24), ForeignKey("promo_codes.code", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class StarPayment(Base):
    __tablename__ = "star_payments"
    __table_args__ = (Index("ix_star_payments_user_created", "user_id", "created_at"),)

    telegram_charge_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    provider_charge_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    pack_id: Mapped[str] = mapped_column(String(32), nullable=False)
    stars: Mapped[int] = mapped_column(Integer, nullable=False)
    base_sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bonus_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    invoice_payload: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="credited", nullable=False)
    deficit_sparks: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    refunded_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class PayoutRequest(Base):
    __tablename__ = "payout_requests"
    __table_args__ = (
        Index("ix_payouts_user_created", "user_id", "created_at"),
        Index("ix_payouts_status_created", "status", "created_at"),
        CheckConstraint("amount_sparks > 0", name="ck_payout_amount_pos"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    amount_sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    fee_sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    net_sparks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    destination: Mapped[str] = mapped_column(String(96), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_note: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    tx_ref: Mapped[str] = mapped_column(String(128), default="", nullable=False)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_idem_user_key"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(String(96), nullable=False)
    scope: Mapped[str] = mapped_column(String(48), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_created", "created_at"), Index("ix_audit_target", "target_type", "target_id"))

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    actor_id: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    target_id: Mapped[str] = mapped_column(String(96), default="", nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class BotUpdateOffset(Base):
    """Persists polling offset across restarts so payments/messages are not re-delivered."""

    __tablename__ = "bot_state"

    key: Mapped[str] = mapped_column(String(48), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)
