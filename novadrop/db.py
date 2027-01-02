"""Async engine/session lifecycle with SQLite WAL, FK enforcement and immediate write txns."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from novadrop.models import Base


def _ensure_sqlite_parent(database_url: str) -> None:
    prefix = "sqlite+aiosqlite:///"
    if not database_url.startswith(prefix):
        return
    target = database_url[len(prefix) :].split("?", 1)[0]
    if not target or target == ":memory:" or target.startswith("file::memory:"):
        return
    Path(target).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def create_engine_and_session(
    database_url: str,
    *,
    sqlite_busy_timeout_ms: int = 5000,
    echo: bool = False,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    _ensure_sqlite_parent(database_url)
    is_sqlite = database_url.startswith("sqlite")
    # isolation_level=None hands BEGIN control to SQLAlchemy's "begin" hook below so
    # SQLite opens BEGIN IMMEDIATE: wallet read-modify-write cannot race a deferred upgrade.
    connect_args: dict[str, object] = (
        {"timeout": max(1, sqlite_busy_timeout_ms / 1000), "isolation_level": None} if is_sqlite else {}
    )
    engine = create_async_engine(
        database_url,
        echo=echo,
        pool_pre_ping=not is_sqlite,
        connect_args=connect_args,
    )

    if is_sqlite:

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn: object, _record: object) -> None:
            cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute(f"PRAGMA busy_timeout={int(sqlite_busy_timeout_ms)}")
                if ":memory:" not in database_url:
                    cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
            finally:
                cursor.close()

        @event.listens_for(engine.sync_engine, "begin")
        def _begin_immediate(conn: object) -> None:
            conn.exec_driver_sql("BEGIN IMMEDIATE")  # type: ignore[attr-defined]

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, factory


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def check_db(session: AsyncSession) -> None:
    await session.execute(text("SELECT 1"))
