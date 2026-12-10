#!/usr/bin/env python3
"""Offline provably-fair verifier for NOVADROP rounds and case openings.

Examples:
  python scripts/verify_fairness.py --public-hash <sha256> --server-seed <hex> \
      --client-seed <seed> --seed-id 1 --nonce 3 --game dice --bet-sparks 1000 --chance 50 --direction under
  python scripts/verify_fairness.py --server-seed <hex> --client-seed <seed> \
      --seed-id 1 --nonce 4 --game mines --bet-sparks 500 --mines-count 3 --revealed 2,7,19
  python scripts/verify_fairness.py --server-seed <hex> --client-seed <seed> \
      --seed-id 1 --nonce 5 --game case --case-id spark
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
from math import comb

BPS = 10_000
HOUSE_EDGE_BPS = 300
MINES_MAX_MULT_BPS = 1_000_000
MAX_ROUND_PAYOUT_SPARKS = 10_000_000
U64 = 1 << 64

# Standalone tables mirrored from novadrop/catalog.py so this script needs zero installed deps.
WHEELS: dict[str, list[tuple[int, int]]] = {
    "calm": [(0, 3000), (11500, 4800), (15000, 1700), (30000, 500)],
    "balanced": [(0, 5200), (14000, 2700), (23000, 1700), (50000, 400)],
    "degen": [(0, 7550), (20000, 1320), (45000, 860), (110000, 270)],
}
CASES: dict[str, list[tuple[str, int, int]]] = {
    "spark": [
        ("spark_5", 500, 2750),
        ("spark_10", 1000, 2900),
        ("spark_15", 1500, 2150),
        ("spark_22", 2200, 1400),
        ("spark_35", 3500, 600),
        ("spark_75", 7500, 150),
        ("spark_shard", 0, 50),
    ],
    "pulsar": [
        ("pulsar_20", 2000, 2950),
        ("pulsar_35", 3500, 2850),
        ("pulsar_50", 5000, 2300),
        ("pulsar_80", 8000, 1250),
        ("pulsar_140", 14000, 480),
        ("pulsar_300", 30000, 120),
        ("pulsar_shield", 0, 30),
        ("pulsar_shard", 0, 20),
    ],
    "supernova": [
        ("nova_60", 6000, 3020),
        ("nova_100", 10000, 2920),
        ("nova_150", 15000, 2250),
        ("nova_240", 24000, 1250),
        ("nova_400", 40000, 450),
        ("nova_900", 90000, 90),
        ("nova_shield", 0, 15),
        ("nova_shard", 0, 5),
    ],
}


def uniform_below(server_seed: str, client_seed: str, seed_id: int, nonce: int, bound: int, cursor: int = 0) -> tuple[int, int]:
    if not 1 <= bound <= U64:
        raise ValueError("bound out of range")
    if bound == 1:
        return 0, cursor
    limit = U64 - (U64 % bound)
    attempt = cursor
    while attempt - cursor < 1024:
        msg = f"{client_seed}:{seed_id}:{nonce}:{attempt}".encode()
        digest = hmac.new(server_seed.encode("ascii"), msg, hashlib.sha256).digest()
        value = int.from_bytes(digest[:8], "big")
        attempt += 1
        if value < limit:
            return value % bound, attempt
    raise RuntimeError("rejection sampling ceiling hit")


def weighted(weights: list[int], ctx: tuple[str, str, int, int]) -> tuple[int, int]:
    total = sum(weights)
    roll, _ = uniform_below(*ctx, total, 0)
    acc = 0
    for idx, weight in enumerate(weights):
        acc += weight
        if roll < acc:
            return idx, roll
    raise RuntimeError("walk failed")


def mines_board(ctx: tuple[str, str, int, int], count: int) -> list[int]:
    cells = list(range(25))
    cursor = 0
    for i in range(count):
        offset, cursor = uniform_below(*ctx, 25 - i, cursor)
        j = i + offset
        cells[i], cells[j] = cells[j], cells[i]
    return sorted(cells[:count])


def mines_mult(count: int, picks: int) -> int:
    if picks <= 0:
        return 0
    return min(comb(25, count) * (BPS - HOUSE_EDGE_BPS) // comb(25 - picks, count), MINES_MAX_MULT_BPS)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a NOVADROP round against a revealed server seed")
    parser.add_argument("--server-seed", required=True, help="revealed 64-char hex server seed (ASCII hex is keyed as-is)")
    parser.add_argument("--public-hash", default="", help="expected sha256(ascii(server_seed)) commitment")
    parser.add_argument("--client-seed", required=True)
    parser.add_argument("--seed-id", required=True, type=int)
    parser.add_argument("--nonce", required=True, type=int)
    parser.add_argument("--game", required=True, choices=["dice", "wheel", "mines", "case"])
    parser.add_argument("--bet-sparks", type=int, default=100)
    parser.add_argument("--chance", type=int, default=50)
    parser.add_argument("--direction", choices=["under", "over"], default="under")
    parser.add_argument("--mode", default="calm", choices=sorted(WHEELS))
    parser.add_argument("--mines-count", type=int, default=3)
    parser.add_argument("--revealed", default="", help="comma-separated opened safe tiles, e.g. 2,7,19")
    parser.add_argument("--case-id", default="spark", choices=sorted(CASES))
    args = parser.parse_args()

    commitment = hashlib.sha256(args.server_seed.encode("ascii")).hexdigest()
    if args.public_hash and not hmac.compare_digest(commitment, args.public_hash.lower()):
        print(json.dumps({"verified": False, "reason": "commitment mismatch", "computed_sha256": commitment}, indent=2))
        return 2

    ctx = (args.server_seed, args.client_seed, args.seed_id, args.nonce)
    result: dict[str, object] = {"verified": True, "commitment": commitment, "game": args.game}
    if args.game == "dice":
        roll, _ = uniform_below(*ctx, 100, 0)
        mult = (100 * (BPS - HOUSE_EDGE_BPS)) // args.chance
        won = roll < args.chance if args.direction == "under" else roll >= 100 - args.chance
        payout = min(args.bet_sparks * mult // BPS, MAX_ROUND_PAYOUT_SPARKS) if won else 0
        result.update({"roll": roll, "won": won, "mult_bps": mult if won else 0, "payout_sparks": payout})
    elif args.game == "wheel":
        segments = WHEELS[args.mode]
        idx, roll = weighted([w for _, w in segments], ctx)
        mult = segments[idx][0]
        payout = min(args.bet_sparks * mult // BPS, MAX_ROUND_PAYOUT_SPARKS)
        result.update({"roll": roll, "segment_index": idx, "mult_bps": mult, "payout_sparks": payout})
    elif args.game == "case":
        drops = CASES[args.case_id]
        idx, roll = weighted([w for _, _, w in drops], ctx)
        drop_id, sparks, _ = drops[idx]
        result.update({"roll": roll, "drop_id": drop_id, "sparks": sparks})
    else:
        mines = mines_board(ctx, args.mines_count)
        revealed = [int(x) for x in args.revealed.split(",") if x.strip() != ""] if args.revealed else []
        hits = [cell for cell in revealed if cell in mines]
        safe = [cell for cell in revealed if cell not in mines]
        mult = mines_mult(args.mines_count, len(safe)) if not hits else 0
        payout = min(args.bet_sparks * mult // BPS, MAX_ROUND_PAYOUT_SPARKS) if not hits and safe else 0
        result.update(
            {
                "mines": mines,
                "hit_tiles": hits,
                "safe_picks": len(safe),
                "mult_bps": mult,
                "payout_sparks": payout,
            }
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
