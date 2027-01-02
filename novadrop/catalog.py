"""Single source of truth for prices, odds, RTP bounds, limits and task definitions.

All money is integer sparks: 1 Telegram Star = 100 sparks.
All multipliers and probabilities use basis points: 10_000 bps = 1.0x / 100%.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb
from typing import Literal

SPARKS_PER_STAR = 100
BPS = 10_000
HOUSE_EDGE_BPS = 300  # 3% target edge on even-chance games

MIN_BET_SPARKS = 100  # 1 Star
MAX_BET_SPARKS = 100_000  # 1,000 Stars per round
MAX_ROUND_PAYOUT_SPARKS = 10_000_000  # 100,000 Stars: covers MAX_BET_SPARKS * MINES_MAX_MULT_BPS without clipping

DICE_MIN_CHANCE = 5
DICE_MAX_CHANCE = 95

MINES_GRID_SIZE = 25
MINES_ALLOWED_COUNTS: tuple[int, ...] = (1, 3, 5, 10)
MINES_MAX_MULT_BPS = 1_000_000  # 100x cap; part of the public game rules

# --- Anti-wash / turnover gates ---
DEPOSIT_WAGER_MULT_BPS = 10_000  # 1x base Stars top-up before payout unlock
BONUS_WAGER_MULT_BPS = 30_000  # 3x on top-up bonuses, promos, tasks & referral bonuses
DAILY_CLAIM_WAGER_MULT_BPS = 30_000
SHARDS_PER_TOKEN = 5

REF_DEPOSIT_BONUS_BPS = 500  # 5% of referred user's base top-up, credited with 3x wager gate
REF_ACTIVATION_BONUS_SPARKS = 300  # one-time 3 Stars when referee reaches threshold
REF_ACTIVATION_WAGER_SPARKS = 1_000  # 10 Stars lifetime wagered by referee

MIN_PAYOUT_SPARKS = 2_500  # 25 Stars
MAX_PAYOUT_SPARKS = 500_000  # 5,000 Stars per request
PAYOUT_FEE_BPS = 200  # 2%
PAYOUT_MIN_FEE_SPARKS = 100  # 1 Star
PAYOUT_DAILY_USER_CAP_SPARKS = 500_000
PAYOUT_COOLDOWN_SEC = 300
PAYOUT_METHODS: tuple[str, ...] = ("ton", "manual")


@dataclass(frozen=True, slots=True)
class WheelSegment:
    mult_bps: int
    weight: int


WHEEL_MODES: dict[str, dict[str, object]] = {
    "calm": {
        "title": "Спокойный",
        "segments": (
            WheelSegment(0, 3_000),
            WheelSegment(11_500, 4_800),
            WheelSegment(15_000, 1_700),
            WheelSegment(30_000, 500),
        ),
    },
    "balanced": {
        "title": "Баланс",
        "segments": (
            WheelSegment(0, 5_200),
            WheelSegment(14_000, 2_700),
            WheelSegment(23_000, 1_700),
            WheelSegment(50_000, 400),
        ),
    },
    "degen": {
        "title": "Волатильный",
        "segments": (
            WheelSegment(0, 7_550),
            WheelSegment(20_000, 1_320),
            WheelSegment(45_000, 860),
            WheelSegment(110_000, 270),
        ),
    },
}


Rarity = Literal["common", "rare", "epic", "legendary", "item"]
DropKind = Literal["balance", "bonus", "item"]


@dataclass(frozen=True, slots=True)
class CaseDrop:
    id: str
    title: str
    kind: DropKind
    sparks: int
    weight: int
    rarity: Rarity
    item_id: str | None = None
    item_qty: int = 0


@dataclass(frozen=True, slots=True)
class CaseDef:
    id: str
    title: str
    subtitle: str
    price_sparks: int
    accent: str
    token_item_id: str | None
    drops: tuple[CaseDrop, ...]


@dataclass(frozen=True, slots=True)
class ItemDef:
    id: str
    title: str
    description: str
    # Conservative upper bound in sparks used to prove case EV stays under cap.
    ev_upper_sparks: int


ITEMS: dict[str, ItemDef] = {
    "nova_shard": ItemDef(
        id="nova_shard",
        title="Осколок Новы",
        description=f"Собери {SHARDS_PER_TOKEN} осколков — обменяй на бесплатный ключ «Супернова».",
        ev_upper_sparks=2_800,
    ),
    "streak_shield": ItemDef(
        id="streak_shield",
        title="Щит серии",
        description="Автоматически спасает ежедневную серию, если пропущен ровно один день.",
        ev_upper_sparks=1_500,
    ),
    "supernova_token": ItemDef(
        id="supernova_token",
        title="Ключ «Супернова»",
        description="Одно бесплатное открытие кейса «Супернова». Тратится автоматически.",
        ev_upper_sparks=0,  # never dropped directly by paid cases
    ),
}

CASES: dict[str, CaseDef] = {
    "spark": CaseDef(
        id="spark",
        title="Искра",
        subtitle="Быстрый старт · до 75 ⭐",
        price_sparks=1_500,
        accent="#38bdf8",
        token_item_id=None,
        drops=(
            CaseDrop("spark_5", "5 ⭐", "balance", 500, 2_750, "common"),
            CaseDrop("spark_10", "10 ⭐", "balance", 1_000, 2_900, "common"),
            CaseDrop("spark_15", "15 ⭐", "balance", 1_500, 2_150, "rare"),
            CaseDrop("spark_22", "22 ⭐", "balance", 2_200, 1_400, "rare"),
            CaseDrop("spark_35", "35 ⭐", "balance", 3_500, 600, "epic"),
            CaseDrop("spark_75", "75 ⭐", "balance", 7_500, 150, "legendary"),
            CaseDrop("spark_shard", "Осколок Новы", "item", 0, 50, "item", "nova_shard", 1),
        ),
    ),
    "pulsar": CaseDef(
        id="pulsar",
        title="Пульсар",
        subtitle="Плотный дроп · до 300 ⭐",
        price_sparks=5_000,
        accent="#a78bfa",
        token_item_id=None,
        drops=(
            CaseDrop("pulsar_20", "20 ⭐", "balance", 2_000, 2_950, "common"),
            CaseDrop("pulsar_35", "35 ⭐", "balance", 3_500, 2_850, "common"),
            CaseDrop("pulsar_50", "50 ⭐", "balance", 5_000, 2_300, "rare"),
            CaseDrop("pulsar_80", "80 ⭐", "balance", 8_000, 1_250, "rare"),
            CaseDrop("pulsar_140", "140 ⭐", "balance", 14_000, 480, "epic"),
            CaseDrop("pulsar_300", "300 ⭐", "balance", 30_000, 120, "legendary"),
            CaseDrop("pulsar_shield", "Щит серии", "item", 0, 30, "item", "streak_shield", 1),
            CaseDrop("pulsar_shard", "Осколок Новы", "item", 0, 20, "item", "nova_shard", 1),
        ),
    ),
    "supernova": CaseDef(
        id="supernova",
        title="Супернова",
        subtitle="Тяжёлый люкс · до 900 ⭐",
        price_sparks=15_000,
        accent="#f59e0b",
        token_item_id="supernova_token",
        drops=(
            CaseDrop("nova_60", "60 ⭐", "balance", 6_000, 3_020, "common"),
            CaseDrop("nova_100", "100 ⭐", "balance", 10_000, 2_920, "rare"),
            CaseDrop("nova_150", "150 ⭐", "balance", 15_000, 2_250, "rare"),
            CaseDrop("nova_240", "240 ⭐", "balance", 24_000, 1_250, "epic"),
            CaseDrop("nova_400", "400 ⭐", "balance", 40_000, 450, "epic"),
            CaseDrop("nova_900", "900 ⭐", "balance", 90_000, 90, "legendary"),
            CaseDrop("nova_shield", "Щит серии", "item", 0, 15, "item", "streak_shield", 1),
            CaseDrop("nova_shard", "Осколок Новы", "item", 0, 5, "item", "nova_shard", 1),
        ),
    ),
}


@dataclass(frozen=True, slots=True)
class DailyTier:
    day: int
    min_bonus_sparks: int
    max_bonus_sparks: int
    # Paid in balance only after lifetime wager reaches DAILY_CASH_MIN_WAGER_SPARKS;
    # otherwise converted to bonus so fresh multi-accounts cannot farm withdrawals.
    cash_sparks: int
    item_id: str | None = None
    item_chance_bps: int = 0


DAILY_CASH_MIN_WAGER_SPARKS = 5_000  # 50 Stars lifetime wager unlocks cash part of day-7 reward
DAILY_TIERS: tuple[DailyTier, ...] = (
    DailyTier(1, 100, 250, 0),
    DailyTier(2, 130, 320, 0),
    DailyTier(3, 180, 420, 0),
    DailyTier(4, 220, 550, 0),
    DailyTier(5, 280, 700, 0),
    DailyTier(6, 350, 900, 0, "streak_shield", 2_500),
    DailyTier(7, 500, 1_200, 200, "nova_shard", 10_000),
)


@dataclass(frozen=True, slots=True)
class StarPack:
    id: str
    stars: int
    bonus_bps: int
    title: str

    @property
    def base_sparks(self) -> int:
        return self.stars * SPARKS_PER_STAR

    @property
    def bonus_sparks(self) -> int:
        return self.base_sparks * self.bonus_bps // BPS


STAR_PACKS: dict[str, StarPack] = {
    "pack_25": StarPack("pack_25", 25, 0, "Старт · 25 ⭐"),
    "pack_50": StarPack("pack_50", 50, 300, "Плюс 3% · 50 ⭐"),
    "pack_100": StarPack("pack_100", 100, 500, "Хит · +5% · 100 ⭐"),
    "pack_250": StarPack("pack_250", 250, 600, "Орбита · +6% · 250 ⭐"),
    "pack_500": StarPack("pack_500", 500, 800, "Нова · +8% · 500 ⭐"),
}


@dataclass(frozen=True, slots=True)
class TaskDef:
    id: str
    title: str
    description: str
    reward_sparks: int
    period: Literal["daily", "once"]
    target: int
    needs_channel: bool = False


TASKS: dict[str, TaskDef] = {
    "daily_entry": TaskDef(
        id="daily_entry",
        title="Заглянуть в NOVADROP",
        description="Открой мини-приложение сегодня и забери награду.",
        reward_sparks=50,
        period="daily",
        target=1,
    ),
    "play_3": TaskDef(
        id="play_3",
        title="Три раунда за день",
        description="Сыграй 3 завершённых раунда или открытия платного кейса от 1 ⭐.",
        reward_sparks=150,
        period="daily",
        target=3,
    ),
    "invite_1": TaskDef(
        id="invite_1",
        title="Позвать друга",
        description="Друг переходит по твоей ссылке и набирает 10 ⭐ оборота.",
        reward_sparks=300,
        period="once",
        target=1,
    ),
    "subscribe_channel": TaskDef(
        id="subscribe_channel",
        title="Подписка на канал",
        description="Подпишись на новостной канал и подтверди проверку.",
        reward_sparks=100,
        period="once",
        target=1,
        needs_channel=True,
    ),
}


def dice_multiplier_bps(chance: int) -> int:
    return (100 * (BPS - HOUSE_EDGE_BPS)) // chance


def mines_multiplier_bps(mines_count: int, safe_picks: int) -> int:
    if safe_picks <= 0:
        return 0
    total = comb(MINES_GRID_SIZE, mines_count)
    remaining = comb(MINES_GRID_SIZE - safe_picks, mines_count)
    raw = total * (BPS - HOUSE_EDGE_BPS) // remaining
    return min(raw, MINES_MAX_MULT_BPS)


def apply_multiplier(bet_sparks: int, mult_bps: int) -> int:
    return min(bet_sparks * mult_bps // BPS, MAX_ROUND_PAYOUT_SPARKS)


def payout_quote(amount_sparks: int) -> tuple[int, int]:
    fee = max(PAYOUT_MIN_FEE_SPARKS, amount_sparks * PAYOUT_FEE_BPS // BPS)
    return fee, max(0, amount_sparks - fee)


def case_ev_sparks(case: CaseDef) -> int:
    """Expected value in sparks scaled by total weight (divide by sum(weights))."""
    ev = 0
    for drop in case.drops:
        item_ev = ITEMS[drop.item_id].ev_upper_sparks * drop.item_qty if drop.item_id else 0
        ev += drop.weight * (drop.sparks + item_ev)
    return ev


def validate_catalog() -> None:
    for mode_id, mode in WHEEL_MODES.items():
        segments = mode["segments"]
        assert isinstance(segments, tuple)
        total_weight = sum(seg.weight for seg in segments)
        if total_weight != BPS:
            raise ValueError(f"wheel {mode_id}: weights sum to {total_weight}, expected {BPS}")
        ev_bps = sum(seg.mult_bps * seg.weight for seg in segments) // BPS
        if ev_bps > BPS - 250:
            raise ValueError(f"wheel {mode_id}: RTP {ev_bps / BPS:.4f} exceeds 97.5% cap")
        if ev_bps < BPS - 600:
            raise ValueError(f"wheel {mode_id}: RTP {ev_bps / BPS:.4f} below 94% floor")

    for case in CASES.values():
        total_weight = sum(drop.weight for drop in case.drops)
        if total_weight != BPS:
            raise ValueError(f"case {case.id}: weights sum to {total_weight}, expected {BPS}")
        drop_ids = [drop.id for drop in case.drops]
        if len(drop_ids) != len(set(drop_ids)):
            raise ValueError(f"case {case.id}: duplicate drop ids")
        for drop in case.drops:
            if drop.kind == "item":
                if not drop.item_id or drop.item_id not in ITEMS or drop.item_qty < 1:
                    raise ValueError(f"case {case.id}/{drop.id}: invalid item drop")
                if drop.item_id == case.token_item_id:
                    raise ValueError(f"case {case.id}: self-referential token drop")
            elif drop.sparks < 0:
                raise ValueError(f"case {case.id}/{drop.id}: negative sparks")
        ev_scaled = case_ev_sparks(case)
        # Upper-bound EV (including conservative item values) must leave >= 3% margin.
        if ev_scaled * 100 > case.price_sparks * BPS * 97:
            raise ValueError(
                f"case {case.id}: upper-bound EV {ev_scaled / BPS:.2f} sparks "
                f"exceeds 97% of price {case.price_sparks}"
            )

    for pack in STAR_PACKS.values():
        if pack.stars < 1 or pack.bonus_bps < 0 or pack.bonus_bps > 2_000:
            raise ValueError(f"invalid star pack {pack.id}")

    for chance in range(DICE_MIN_CHANCE, DICE_MAX_CHANCE + 1):
        mult = dice_multiplier_bps(chance)
        if mult <= BPS or mult * chance > 100 * BPS:
            raise ValueError(f"invalid dice multiplier at chance={chance}: {mult}")

    for mines in MINES_ALLOWED_COUNTS:
        if mines_multiplier_bps(mines, 1) <= BPS:
            raise ValueError(f"mines={mines}: first pick must pay more than stake")


validate_catalog()
