#!/usr/bin/env python3
"""Online SQLite backup via sqlite3.Connection.backup() — consistent under WAL without stopping the bot."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from novadrop.config import load_dotenv, settings_from_env


def sqlite_file_from_url(database_url: str) -> Path:
    prefix = "sqlite+aiosqlite:///"
    if not database_url.startswith(prefix):
        raise SystemExit("backup_db.py supports sqlite+aiosqlite:/// URLs (use pg_dump for PostgreSQL)")
    raw = database_url[len(prefix) :].split("?", 1)[0]
    if not raw or raw == ":memory:":
        raise SystemExit("in-memory database cannot be backed up to file")
    return Path(raw).expanduser().resolve()


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    load_dotenv(root / ".env")
    settings = settings_from_env()
    source = sqlite_file_from_url(settings.database_url)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    parser = argparse.ArgumentParser(description="Consistent online SQLite backup for NOVADROP")
    parser.add_argument("--out-dir", default=str(root / "backups"))
    parser.add_argument("--name", default=f"novadrop-{stamp}.db")
    parser.add_argument("--keep", type=int, default=14, help="keep newest N backups (older novadrop-*.db pruned)")
    args = parser.parse_args()

    if not source.is_file():
        raise SystemExit(f"database file not found: {source}")
    if not 1 <= args.keep <= 1000 or not args.name.endswith(".db") or "/" in args.name:
        raise SystemExit("invalid --keep or --name")

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / args.name
    if target == source:
        raise SystemExit("backup target must differ from live DB")

    src_conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=10)
    dst_conn = sqlite3.connect(str(target))
    try:
        src_conn.backup(dst_conn, pages=512, sleep=0.05)
        integrity = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            target.unlink(missing_ok=True)
            raise SystemExit(f"backup failed integrity_check: {integrity}")
    finally:
        dst_conn.close()
        src_conn.close()

    backups = sorted(out_dir.glob("novadrop-*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in backups[args.keep :]:
        stale.unlink(missing_ok=True)
    print(f"backup ok: {target} ({target.stat().st_size} bytes), kept {min(len(backups), args.keep)}")


if __name__ == "__main__":
    main()
