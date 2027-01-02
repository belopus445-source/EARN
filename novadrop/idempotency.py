"""Request-level idempotency scoped per user, committed atomically with the handler's writes."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any, TypeVar

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from novadrop.errors import conflict
from novadrop.models import IdempotencyRecord
from novadrop.timeutil import utcnow

T = TypeVar("T", bound=dict[str, Any])
IDEMPOTENCY_RETENTION_DAYS = 7


class _ReplayExisting(Exception):
    pass


def request_fingerprint(scope: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"scope": scope, "payload": payload},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def run_idempotent(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: int,
    key: str | None,
    scope: str,
    payload: dict[str, Any],
    handler: Callable[[AsyncSession], Awaitable[T]],
) -> T:
    if key is None:
        async with session_factory.begin() as session:
            return await handler(session)

    fingerprint = request_fingerprint(scope, payload)
    try:
        async with session_factory.begin() as session:
            existing = await session.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.user_id == user_id,
                    IdempotencyRecord.key == key,
                )
            )
            if existing is not None:
                _assert_same_request(existing, scope, fingerprint)
                return {**json.loads(existing.response_json), "idempotent_replay": True}

            result = await handler(session)
            session.add(
                IdempotencyRecord(
                    user_id=user_id,
                    key=key,
                    scope=scope,
                    request_hash=fingerprint,
                    response_json=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
                    created_at=utcnow(),
                )
            )
            try:
                await session.flush()
            except IntegrityError as exc:
                # Unwinds session_factory.begin(), rolling back every write from handler().
                raise _ReplayExisting from exc
            return result
    except _ReplayExisting:
        async with session_factory() as session:
            winner = await session.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.user_id == user_id,
                    IdempotencyRecord.key == key,
                )
            )
            if winner is None:
                raise conflict("IDEMPOTENCY_RACE", "Повтори запрос с тем же Idempotency-Key.") from None
            _assert_same_request(winner, scope, fingerprint)
            return {**json.loads(winner.response_json), "idempotent_replay": True}


def _assert_same_request(record: IdempotencyRecord, scope: str, fingerprint: str) -> None:
    if record.scope != scope or record.request_hash != fingerprint:
        raise conflict(
            "IDEMPOTENCY_CONFLICT",
            "Этот Idempotency-Key уже использован с другими параметрами.",
        )


async def prune_idempotency_records(session: AsyncSession) -> int:
    cutoff = utcnow() - timedelta(days=IDEMPOTENCY_RETENTION_DAYS)
    result = await session.execute(
        delete(IdempotencyRecord).where(IdempotencyRecord.created_at < cutoff)
    )
    return int(result.rowcount or 0)
