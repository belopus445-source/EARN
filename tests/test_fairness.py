from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path

import pytest

from novadrop.catalog import (
    BPS,
    CASES,
    MINES_ALLOWED_COUNTS,
    WHEEL_MODES,
    case_ev_sparks,
    mines_multiplier_bps,
    validate_catalog,
)
from novadrop.provably_fair import (
    SeedContext,
    mines_cells,
    replay_dice,
    replay_wheel,
    seed_commitment,
    uniform_below,
    weighted_index,
)


def _load_cli_verifier():
    path = Path(__file__).resolve().parent.parent / "scripts" / "verify_fairness.py"
    spec = importlib.util.spec_from_file_location("verify_fairness_cli", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_catalog_rtp_bounds() -> None:
    validate_catalog()
    for case in CASES.values():
        upper_rtp = case_ev_sparks(case) / (BPS * case.price_sparks)
        assert 0.85 <= upper_rtp <= 0.97
    for mode in WHEEL_MODES.values():
        segs = mode["segments"]
        rtp = sum(s.mult_bps * s.weight for s in segs) / (BPS * BPS)
        assert 0.94 <= rtp <= 0.975


def test_uniform_below_large_bound_and_determinism() -> None:
    ctx = SeedContext("ab" * 32, 7, "client-seed-1", 12)
    big_bound = (1 << 63) + 12345
    v1, c1 = uniform_below(ctx, big_bound, 0)
    v2, c2 = uniform_below(ctx, big_bound, 0)
    assert (v1, c1) == (v2, c2)
    assert 0 <= v1 < big_bound
    assert uniform_below(ctx, 1, 5) == (0, 5)
    with pytest.raises(ValueError):
        uniform_below(ctx, 0)


def test_distribution_sanity_and_weighted_walk() -> None:
    ctx = SeedContext("cd" * 32, 3, "dist-seed", 1)
    counts = Counter(uniform_below(ctx, 10, i)[0] for i in range(10_000))
    for bucket in range(10):
        assert 850 <= counts[bucket] <= 1150, counts

    idxs = Counter(weighted_index(ctx, [5000, 3000, 2000], i)[0] for i in range(6_000))
    assert 2_750 <= idxs[0] <= 3_250
    assert 1_570 <= idxs[1] <= 2_030
    assert 990 <= idxs[2] <= 1_410


def test_mines_unique_cells_and_monotonic_multipliers() -> None:
    ctx = SeedContext("ef" * 32, 2, "mines-seed", 9)
    for count in MINES_ALLOWED_COUNTS:
        for nonce in range(30):
            cells = mines_cells(SeedContext(ctx.server_seed_hex, 2, "mines-seed", nonce), count)
            assert len(cells) == count
            assert len(set(cells)) == count
            assert all(0 <= c < 25 for c in cells)
        prev = 10_001
        for picks in range(1, 25 - count):
            mult = mines_multiplier_bps(count, picks)
            assert mult >= prev
            assert mult <= 1_000_000
            prev = mult


def test_standalone_cli_matches_runtime_engine() -> None:
    cli = _load_cli_verifier()
    seed = "0123456789abcdef" * 4
    assert cli.hashlib.sha256(seed.encode("ascii")).hexdigest() == seed_commitment(seed)
    for nonce in (1, 2, 5, 11):
        ctx = SeedContext(seed, 4, "sam-client-seed", nonce)
        cli_ctx = (seed, "sam-client-seed", 4, nonce)
        for chance, direction in ((50, "under"), (90, "over"), (5, "under")):
            roll, _ = uniform_below(ctx, 100, 0)
            cli_roll, _ = cli.uniform_below(*cli_ctx, 100, 0)
            assert roll == cli_roll
            runtime = replay_dice(ctx, bet_sparks=1000, chance=chance, direction=direction)
            won = roll < chance if direction == "under" else roll >= 100 - chance
            mult = (100 * 9700) // chance
            cli_pay = min(1000 * mult // 10000, cli.MAX_ROUND_PAYOUT_SPARKS) if won else 0
            assert runtime["payout_sparks"] == cli_pay

        for mode_name in WHEEL_MODES:
            rt = replay_wheel(ctx, bet_sparks=800, mode=mode_name)
            cli_idx, cli_roll = cli.weighted([w for _, w in cli.WHEELS[mode_name]], cli_ctx)
            assert rt["segment_index"] == cli_idx
            assert rt["roll"] == cli_roll

        assert mines_cells(ctx, 5) == cli.mines_board(cli_ctx, 5)
        for case_id, case in CASES.items():
            idx, roll, _ = weighted_index(ctx, [d.weight for d in case.drops], 0)
            cli_idx, cli_roll = cli.weighted([w for _, _, w in cli.CASES[case_id]], cli_ctx)
            assert (idx, roll) == (cli_idx, cli_roll)
