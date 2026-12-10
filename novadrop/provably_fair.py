"""Deterministic HMAC-SHA256 draws with rejection sampling (no modulo bias).

Commitment published before play: sha256(server_seed_hex ASCII).
Draw message: "{client_seed}:{seed_id}:{nonce}:{cursor}" keyed by ASCII server_seed_hex.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Sequence
from dataclasses import dataclass

from novadrop.catalog import (
    BPS,
    MINES_GRID_SIZE,
    WHEEL_MODES,
    WheelSegment,
    apply_multiplier,
    dice_multiplier_bps,
)

_U64 = 1 << 64
MAX_DRAWS_PER_CALL = 1024


@dataclass(frozen=True, slots=True)
class SeedContext:
    server_seed_hex: str
    seed_id: int
    client_seed: str
    nonce: int


def new_server_seed() -> tuple[str, str]:
    seed_hex = secrets.token_hex(32)
    return seed_hex, seed_commitment(seed_hex)


def seed_commitment(seed_hex: str) -> str:
    return hashlib.sha256(seed_hex.encode("ascii")).hexdigest()


def _draw_bytes(ctx: SeedContext, cursor: int) -> bytes:
    msg = f"{ctx.client_seed}:{ctx.seed_id}:{ctx.nonce}:{cursor}".encode()
    return hmac.new(ctx.server_seed_hex.encode("ascii"), msg, hashlib.sha256).digest()


def uniform_below(ctx: SeedContext, bound: int, cursor: int = 0) -> tuple[int, int]:
    """Unbiased integer in [0, bound). Returns (value, next_cursor)."""
    if not 1 <= bound <= _U64:
        raise ValueError(f"bound out of range: {bound}")
    if bound == 1:
        return 0, cursor
    limit = _U64 - (_U64 % bound)
    attempt = cursor
    for _ in range(MAX_DRAWS_PER_CALL):
        if attempt < 0:
            raise ValueError("negative cursor")
        value = int.from_bytes(_draw_bytes(ctx, attempt)[:8], "big")
        attempt += 1
        if value < limit:
            return value % bound, attempt
    raise RuntimeError("rejection sampler exceeded draw ceiling")


def weighted_index(ctx: SeedContext, weights: Sequence[int], cursor: int = 0) -> tuple[int, int, int]:
    """Returns (index, roll_in_total, next_cursor)."""
    total = sum(weights)
    if total <= 0 or any(w < 0 for w in weights):
        raise ValueError("weights must be non-negative with positive sum")
    roll, next_cursor = uniform_below(ctx, total, cursor)
    acc = 0
    for idx, weight in enumerate(weights):
        acc += weight
        if roll < acc:
            return idx, roll, next_cursor
    raise RuntimeError("weighted walk failed")


def mines_cells(ctx: SeedContext, mines_count: int) -> list[int]:
    """Partial Fisher-Yates over 0..24; first mines_count cells are mines."""
    if not 1 <= mines_count < MINES_GRID_SIZE:
        raise ValueError(f"mines_count out of range: {mines_count}")
    cells = list(range(MINES_GRID_SIZE))
    cursor = 0
    for i in range(mines_count):
        offset, cursor = uniform_below(ctx, MINES_GRID_SIZE - i, cursor)
        j = i + offset
        cells[i], cells[j] = cells[j], cells[i]
    return sorted(cells[:mines_count])


def replay_dice(ctx: SeedContext, *, bet_sparks: int, chance: int, direction: str) -> dict[str, int | str]:
    roll, _ = uniform_below(ctx, 100, 0)
    won = roll < chance if direction == "under" else roll >= 100 - chance
    mult_bps = dice_multiplier_bps(chance)
    payout = apply_multiplier(bet_sparks, mult_bps) if won else 0
    return {
        "roll": roll,
        "chance": chance,
        "direction": direction,
        "won": won,
        "mult_bps": mult_bps if won else 0,
        "quoted_mult_bps": mult_bps,
        "payout_sparks": payout,
    }


def replay_wheel(ctx: SeedContext, *, bet_sparks: int, mode: str) -> dict[str, int | str]:
    segments = WHEEL_MODES[mode]["segments"]
    assert isinstance(segments, tuple)
    idx, roll, _ = weighted_index(ctx, [seg.weight for seg in segments], 0)
    seg: WheelSegment = segments[idx]
    payout = apply_multiplier(bet_sparks, seg.mult_bps)
    return {
        "mode": mode,
        "segment_index": idx,
        "roll": roll,
        "mult_bps": seg.mult_bps,
        "won": payout > bet_sparks,
        "payout_sparks": payout,
    }


ALGORITHM_SPEC = {
    "commitment": "sha256(ascii(server_seed_hex))",
    "hmac": "HMAC_SHA256(key=ascii(server_seed_hex), msg=utf8('{client_seed}:{seed_id}:{nonce}:{cursor}'))",
    "uniform_below": "take first 8 bytes big-endian u64; limit = 2^64 - (2^64 % bound); retry cursor+1 if u64 >= limit; else u64 % bound",
    "dice": "roll = uniform_below(100, cursor=0); under wins iff roll < chance; over wins iff roll >= 100 - chance; mult_bps = floor(100 * 9700 / chance)",
    "wheel": "roll = uniform_below(10000, cursor=0); walk cumulative segment weights",
    "cases": "roll = uniform_below(10000, cursor=0); walk cumulative drop weights; daily bonus amount uses cursor=1 uniform_below(max-min+1)+min, item chance uses cursor=2 uniform_below(10000)",
    "mines": "partial Fisher-Yates i=0..mines-1: j = i + uniform_below(25-i, cursor); swap(cells[i], cells[j]); mines = sorted(cells[:mines])",
    "caps": {"house_edge_bps": 300, "mines_max_mult_bps": 1_000_000, "bps": BPS},
}
