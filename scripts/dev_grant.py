#!/usr/bin/env python3
"""Grant sparks to a user via the real ledger (local testing / operator adjustment).

Usage:
  python scripts/dev_grant.py 900001 500 --note "local preview bankroll"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from novadrop import economy
from novadrop.config import load_dotenv, settings_from_env
from novadrop.db import create_engine_and_session, init_db
from novadrop.models import AuditLog
from novadrop.services.users import upsert_user


async def grant(tg_id: int, stars: str, note: str, clear_wager: bool) -> dict[str, int]:
    try:
        amount = Decimal(stars.replace(",", "."))
    except InvalidOperation as exc:
        raise SystemExit("stars must be a decimal number with at most 2 fraction digits") from exc
    if not amount.is_finite() or amount <= 0 or -amount.as_tuple().exponent > 2:
        raise SystemExit("stars must be > 0 with at most 2 fraction digits")
    sparks = int(amount * 100)
    if sparks > 1_000_000:
        raise SystemExit("single grant ceiling is 10,000 Stars")

    engine, sf = create_engine_and_session(_settings.database_url)
    await init_db(engine)
    try:
        async with sf.begin() as session:
            await upsert_user(
                session,
                tg_id=tg_id,
                first_name=f"Dev {str(tg_id)[-4:]}",
                tz=_settings.timezone(),
            )
            op_id = uuid.uuid4().hex[:16]
            snap = await economy.credit(
                session,
                tg_id,
                amount=sparks,
                kind="admin_grant",
                idem=f"cli-grant:{op_id}",
                wager_req=0,
                ref_type="cli",
                ref_id=op_id,
                meta={"note": note[:200], "clear_wager": clear_wager},
            )
            if clear_wager:
                from novadrop.services.users import lock_user

                user = await lock_user(session, tg_id)
                user.wager_remaining_sparks = 0
                await session.flush()
                snap = await economy.wallet_snapshot(session, tg_id)
            session.add(
                AuditLog(
                    actor_id=0,
                    action="cli_dev_grant",
                    target_type="user",
                    target_id=str(tg_id),
                    details_json=json.dumps({"sparks": sparks, "note": note[:200], "clear_wager": clear_wager}),
                )
            )
            return snap.to_dict()
    finally:
        await engine.dispose()


load_dotenv(Path(__file__).resolve().parent.parent / ".env")
_settings = settings_from_env()


def main() -> None:
    parser = argparse.ArgumentParser(description="Grant test/operator sparks through NOVADROP ledger")
    parser.add_argument("tg_id", type=int)
    parser.add_argument("stars", help="amount in Stars, e.g. 500 or 12.50")
    parser.add_argument("--note", default="cli grant")
    parser.add_argument("--clear-wager", action="store_true", help="also zero wager_remaining_sparks (testing payouts)")
    args = parser.parse_args()
    if not 1 <= args.tg_id <= 2**63 - 1:
        raise SystemExit("tg_id out of range")
    snap = asyncio.run(grant(args.tg_id, args.stars, args.note, args.clear_wager))
    print(json.dumps({"tg_id": args.tg_id, "granted_stars": args.stars, "wallet": snap}, ensure_ascii=False))


if __name__ == "__main__":
    main()
