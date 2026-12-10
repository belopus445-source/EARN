"""Case inventory: shards, streak shields and Supernova keys."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from novadrop.catalog import ITEMS, SHARDS_PER_TOKEN
from novadrop.errors import bad_request, conflict
from novadrop.models import AuditLog, InventoryItem
from novadrop.services.users import ensure_playable, lock_user
from novadrop.timeutil import utcnow

MAX_ITEM_QTY = 100_000


async def grant_item(session: AsyncSession, user_id: int, item_id: str, qty: int = 1) -> int:
    if item_id not in ITEMS or qty <= 0:
        raise ValueError(f"invalid item grant: {item_id} x{qty}")
    updated = await session.execute(
        update(InventoryItem)
        .where(
            InventoryItem.user_id == user_id,
            InventoryItem.item_id == item_id,
            InventoryItem.qty + qty <= MAX_ITEM_QTY,
        )
        .values(qty=InventoryItem.qty + qty, updated_at=utcnow())
    )
    if updated.rowcount == 1:
        return int(
            await session.scalar(
                select(InventoryItem.qty).where(
                    InventoryItem.user_id == user_id, InventoryItem.item_id == item_id
                )
            )
            or 0
        )
    existing = await session.scalar(
        select(InventoryItem).where(
            InventoryItem.user_id == user_id, InventoryItem.item_id == item_id
        )
    )
    if existing is not None:
        raise conflict("ITEM_QTY_CEILING", "Достигнут лимит предметов в инвентаре.")
    session.add(InventoryItem(user_id=user_id, item_id=item_id, qty=qty, updated_at=utcnow()))
    await session.flush()
    return qty


async def take_item(session: AsyncSession, user_id: int, item_id: str, qty: int = 1) -> bool:
    if qty <= 0:
        raise ValueError("qty must be positive")
    result = await session.execute(
        update(InventoryItem)
        .where(
            InventoryItem.user_id == user_id,
            InventoryItem.item_id == item_id,
            InventoryItem.qty >= qty,
        )
        .values(qty=InventoryItem.qty - qty, updated_at=utcnow())
    )
    return result.rowcount == 1


async def list_inventory(session: AsyncSession, user_id: int) -> dict[str, int]:
    rows = await session.execute(
        select(InventoryItem.item_id, InventoryItem.qty).where(
            InventoryItem.user_id == user_id,
            InventoryItem.qty > 0,
        )
    )
    return {item_id: int(qty) for item_id, qty in rows.all()}


def inventory_public(counts: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {
            "item_id": item.id,
            "title": item.title,
            "description": item.description,
            "qty": counts.get(item.id, 0),
            "craft_target": SHARDS_PER_TOKEN if item.id == "nova_shard" else None,
        }
        for item in ITEMS.values()
    ]


async def craft_supernova_key(session: AsyncSession, user_id: int) -> dict[str, Any]:
    user = await lock_user(session, user_id)
    ensure_playable(user)
    taken = await take_item(session, user_id, "nova_shard", SHARDS_PER_TOKEN)
    if not taken:
        counts = await list_inventory(session, user_id)
        raise conflict(
            "NOT_ENOUGH_SHARDS",
            f"Нужно {SHARDS_PER_TOKEN} осколков Новы для ключа «Супернова».",
            have=counts.get("nova_shard", 0),
            need=SHARDS_PER_TOKEN,
        )
    await grant_item(session, user_id, "supernova_token", 1)
    now = utcnow()
    session.add(
        AuditLog(
            actor_id=user_id,
            action="craft_supernova_key",
            target_type="user",
            target_id=str(user_id),
            details_json=json.dumps({"spent_shards": SHARDS_PER_TOKEN}),
            created_at=now,
        )
    )
    counts = await list_inventory(session, user_id)
    await session.flush()
    return {"crafted": "supernova_token", "inventory": inventory_public(counts)}


def validate_item_id(raw: Any) -> str:
    if not isinstance(raw, str) or raw not in ITEMS:
        raise bad_request("UNKNOWN_ITEM", "Неизвестный предмет.")
    return raw
