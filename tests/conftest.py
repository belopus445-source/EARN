from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from dataclasses import replace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from novadrop import economy
from novadrop.config import Settings
from novadrop.db import create_engine_and_session, init_db
from novadrop.security import build_signed_init_data
from novadrop.services.users import upsert_user

TEST_TOKEN = "123456:TEST_TOKEN_FOR_NOVADROP_SUITE"
ADMIN_ID = 9001


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        environment="test",
        bot_token=TEST_TOKEN,
        public_url="https://novadrop.example.test",
        admin_ids=frozenset({ADMIN_ID}),
        database_url=f"sqlite+aiosqlite:///{tmp_path}/test.db",
        allow_dev_auth=True,
        payload_secret="test-payload-secret-key",
        mines_round_ttl_sec=120,
    )


@pytest.fixture
async def db(settings: Settings) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine, sf = create_engine_and_session(settings.database_url)
    await init_db(engine)
    try:
        yield sf
    finally:
        await engine.dispose()


def make_settings(settings: Settings, **overrides: object) -> Settings:
    updated = replace(settings, **overrides)
    updated.validate()
    return updated


def signed_init_data(
    tg_id: int,
    *,
    token: str = TEST_TOKEN,
    first_name: str = "Sam",
    username: str = "sam_test",
    auth_date: int | None = None,
    start_param: str = "",
) -> str:
    user = {
        "id": tg_id,
        "first_name": first_name,
        "last_name": "Bench",
        "username": username,
        "language_code": "ru",
    }
    fields = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "AAEtest_query",
        "user": json.dumps(user, separators=(",", ":")),
    }
    if start_param:
        fields["start_param"] = start_param
    return build_signed_init_data(fields, token)


def auth_headers(tg_id: int, **kwargs: object) -> dict[str, str]:
    return {"X-Telegram-Init-Data": signed_init_data(tg_id, **kwargs)}  # type: ignore[arg-type]


async def create_user(
    sf: async_sessionmaker[AsyncSession],
    settings: Settings,
    tg_id: int,
    *,
    balance_sparks: int = 0,
    wager_sparks: int = 0,
    start_param: str = "",
    first_name: str = "Sam",
) -> None:
    async with sf.begin() as session:
        await upsert_user(session, tg_id=tg_id, first_name=first_name, start_param=start_param, tz=settings.timezone())
        if balance_sparks or wager_sparks:
            await economy.credit(
                session,
                tg_id,
                amount=balance_sparks,
                kind="admin_grant",
                idem=f"seed:credit:{tg_id}",
                wager_req=wager_sparks,
            )

