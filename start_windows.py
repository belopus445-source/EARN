#!/usr/bin/env python3
"""One-command local test launcher (Windows-first, works on Linux/macOS too).

Uses ONLY the Python standard library so it can create .venv, install dependencies,
prepare a safe local .env, seed a test bankroll and then hand off to run.py:

  py -3 start_windows.py                        # browser test, admin 900001 + 500 Stars
  py -3 start_windows.py --uid 123456789        # your TG ID -> ADMIN_IDS + test bankroll
  py -3 start_windows.py --grant 100            # top up test user by 100 Stars
  py -3 start_windows.py --bot-token 123:abc --public-url https://xxxx.trycloudflare.com
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import webbrowser
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_KEY_RE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
_STAMP_NAME = ".novadrop-deps.json"
_CORE_IMPORTS = "import aiohttp, aiogram, aiosqlite, pydantic, sqlalchemy; from zoneinfo import ZoneInfo; ZoneInfo('Europe/Moscow')"


@dataclass(frozen=True)
class EnvPlan:
    path: Path
    created: bool
    updated: bool
    values: dict[str, str]

    @property
    def has_bot_token(self) -> bool:
        return bool(self.values.get("BOT_TOKEN"))

    @property
    def dev_auth(self) -> bool:
        return self.values.get("ALLOW_DEV_AUTH", "").lower() in {"1", "true", "yes", "on"}

    @property
    def port(self) -> int:
        raw = self.values.get("PORT", "8080")
        return int(raw) if raw.isdigit() else 8080


def venv_python(root: Path, *, windows: bool | None = None) -> Path:
    is_win = (os.name == "nt") if windows is None else windows
    if is_win:
        return root / ".venv" / "Scripts" / "python.exe"
    return root / ".venv" / "bin" / "python"


def sqlite_file_from_url(database_url: str, root: Path) -> Path | None:
    prefix = "sqlite+aiosqlite:///"
    if not database_url.startswith(prefix):
        return None
    target = database_url[len(prefix) :].split("?", 1)[0]
    if not target or target.startswith(":memory:") or target.startswith("file:"):
        return None
    path = Path(target).expanduser()
    return path if path.is_absolute() else (root / path).resolve()


def parse_env_text(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.lstrip("\ufeff").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        match = _KEY_RE.match(line)
        if not match:
            continue
        value = line.split("=", 1)[1].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[match.group(1)] = value
    return values


def upsert_env_text(text: str, updates: dict[str, str]) -> str:
    """Replace KEY= lines in place (keeping template comments) and append missing keys."""
    seen: set[str] = set()
    out: list[str] = []
    for index, line in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n")):
        clean = line.lstrip("\ufeff") if index == 0 else line
        match = _KEY_RE.match(clean.strip())
        key = match.group(1) if match else ""
        if key in updates:
            if key not in seen:
                seen.add(key)
                out.append(f"{key}={updates[key]}")
        else:
            out.append(clean)
    while out and not out[-1].strip():
        out.pop()
    for key, value in updates.items():
        if key not in seen:
            out.append(f"{key}={value}")
    return "\n".join(out) + "\n"


def _merge_admin_ids(existing: str, admin_id: str) -> str:
    ids: list[str] = []
    for token in re.split(r"[,;]", existing):
        item = token.strip()
        if item and item not in ids:
            ids.append(item)
    if admin_id and admin_id not in ids:
        ids.append(admin_id)
    return ",".join(ids)


def prepare_env(
    root: Path,
    *,
    admin_id: str = "900001",
    bot_token: str | None = None,
    public_url: str | None = None,
    port: int | None = None,
) -> EnvPlan:
    env_path = root / ".env"
    template_path = root / ".env.example"
    created = not env_path.exists()
    if not created:
        base = env_path.read_text(encoding="utf-8-sig")
    elif template_path.is_file():
        base = template_path.read_text(encoding="utf-8-sig")
    else:
        base = ""
    current = parse_env_text(base)
    updates: dict[str, str] = {}

    if created:
        updates.update(
            {
                "ENVIRONMENT": "development",
                "HOST": "127.0.0.1",
                "ALLOW_DEV_AUTH": "true",
                "DATABASE_URL": current.get("DATABASE_URL") or "sqlite+aiosqlite:///./data/novadrop.db",
                "PUBLIC_URL": f"http://localhost:{port or 8080}",
            }
        )
    if not current.get("PAYLOAD_SECRET"):
        updates["PAYLOAD_SECRET"] = secrets.token_hex(32)
    if bot_token is not None:
        updates["BOT_TOKEN"] = bot_token.strip()
    if public_url:
        updates["PUBLIC_URL"] = public_url.strip().rstrip("/")
    if port is not None:
        updates["PORT"] = str(port)
    if admin_id:
        updates["ADMIN_IDS"] = _merge_admin_ids(current.get("ADMIN_IDS", ""), admin_id)

    effective_token = updates.get("BOT_TOKEN", current.get("BOT_TOKEN", ""))
    if not effective_token:
        # Browser test without Telegram requires dev auth, which production config forbids.
        if current.get("ENVIRONMENT", "development").lower() == "production":
            updates["ENVIRONMENT"] = "development"
        updates["ALLOW_DEV_AUTH"] = "true"

    merged = {**current, **updates}
    changed_keys = {k: v for k, v in updates.items() if current.get(k) != v}
    updated = created or bool(changed_keys)
    if updated:
        env_path.write_text(upsert_env_text(base, updates), encoding="utf-8", newline="\n")
    return EnvPlan(path=env_path, created=created, updated=updated, values=merged)


def requirements_fingerprint(requirements: Path) -> str:
    return hashlib.sha256(requirements.read_bytes()).hexdigest()


def dependencies_ready(root: Path, py: Path, fingerprint: str) -> bool:
    if not py.is_file():
        return False
    stamp = root / ".venv" / _STAMP_NAME
    try:
        saved = json.loads(stamp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    expected = {"fingerprint": fingerprint, "python": [sys.version_info.major, sys.version_info.minor]}
    if saved != expected:
        return False
    probe = subprocess.run(
        [str(py), "-c", _CORE_IMPORTS],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return probe.returncode == 0


def mark_dependencies_ready(root: Path, fingerprint: str) -> None:
    stamp = root / ".venv" / _STAMP_NAME
    payload = {"fingerprint": fingerprint, "python": [sys.version_info.major, sys.version_info.minor]}
    stamp.write_text(json.dumps(payload), encoding="utf-8")


def ensure_venv_and_deps(root: Path, *, no_install: bool = False) -> Path:
    py = venv_python(root)
    if not py.is_file():
        print("[1/4] Создаю виртуальное окружение .venv …", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(root / ".venv")], cwd=root, check=True)
    if not py.is_file():
        raise SystemExit(f"Не найден интерпретатор окружения: {py}")

    req = root / "requirements.txt"
    fp = requirements_fingerprint(req)
    if no_install:
        print("[2/4] Установка зависимостей пропущена (--no-install).", flush=True)
        return py
    if dependencies_ready(root, py, fp):
        print("[2/4] Зависимости уже установлены.", flush=True)
        return py

    print("[2/4] Устанавливаю зависимости из requirements.txt (первый запуск занимает 1–3 минуты)…", flush=True)
    try:
        subprocess.run(
            [str(py), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(req)],
            cwd=root,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            "pip не смог поставить зависимости. Проверь интернет и что установлен 64-bit Python 3.11–3.13 "
            "с сайта python.org (галочка 'Add python.exe to PATH' / py launcher)."
        ) from exc
    mark_dependencies_ready(root, fp)
    return py


def seed_bankroll(py: Path, root: Path, uid: str, stars: str, *, clear_wager: bool = True) -> None:
    cmd = [str(py), str(root / "scripts" / "dev_grant.py"), uid, stars, "--note", "windows test bankroll"]
    if clear_wager:
        cmd.append("--clear-wager")
    subprocess.run(cmd, cwd=root, check=True)


def reset_sqlite(db_path: Path) -> None:
    for candidate in (db_path, Path(f"{db_path}-wal"), Path(f"{db_path}-shm")):
        if candidate.exists():
            candidate.unlink()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="NOVADROP: локальный тест на Windows в одну команду")
    parser.add_argument("--uid", default="900001", help="тестовый Telegram ID (по умолчанию 900001)")
    parser.add_argument("--admin-id", default="", help="ID для ADMIN_IDS (по умолчанию совпадает с --uid)")
    parser.add_argument("--stars", default="500", help="стартовый банкролл при первом создании БД (0 — не выдавать)")
    parser.add_argument("--grant", default="", help="доначислить N ⭐ пользователю --uid при каждом таком запуске")
    parser.add_argument("--bot-token", default=None, help="записать BOT_TOKEN в .env (токен от @BotFather)")
    parser.add_argument("--public-url", default=None, help="записать PUBLIC_URL в .env (https-адрес туннеля/домена)")
    parser.add_argument("--port", type=int, default=None, help="порт сервера (новый .env: 8080; существующий .env: не менять)")
    parser.add_argument("--no-install", action="store_true", help="не проверять/не ставить pip-зависимости")
    parser.add_argument("--no-browser", action="store_true", help="не открывать браузер автоматически")
    parser.add_argument("--reset-db", action="store_true", help="удалить локальную SQLite БД перед стартом")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if sys.version_info < (3, 11):  # noqa: UP036
        raise SystemExit(f"Нужен Python 3.11+ (сейчас {sys.version.split()[0]}). Скачай с https://www.python.org/downloads/")

    args = build_parser().parse_args(argv)
    if not args.uid.isdigit() or not (1 <= int(args.uid) <= 2**63 - 1):
        raise SystemExit("--uid должен быть положительным числовым Telegram ID (например 900001 или твой ID)")
    admin_id = (args.admin_id or args.uid).strip()
    if not admin_id.isdigit():
        raise SystemExit("--admin-id должен быть числовым Telegram ID")
    if args.port is not None and not (1 <= args.port <= 65535):
        raise SystemExit("--port должен быть в диапазоне 1..65535")

    root = ROOT
    py = ensure_venv_and_deps(root, no_install=args.no_install)

    plan = prepare_env(
        root,
        admin_id=admin_id,
        bot_token=args.bot_token,
        public_url=args.public_url,
        port=args.port,
    )
    state = "создан" if plan.created else ("обновлён" if plan.updated else "без изменений")
    print(f"[3/4] Конфиг .env: {state} · ADMIN_IDS={plan.values.get('ADMIN_IDS', '')}", flush=True)

    db_url = plan.values.get("DATABASE_URL", "sqlite+aiosqlite:///./data/novadrop.db")
    db_path = sqlite_file_from_url(db_url, root)
    if args.reset_db:
        if db_path is None:
            raise SystemExit("--reset-db поддерживается только для sqlite+aiosqlite:///...")
        reset_sqlite(db_path)
        print(f"      Локальная БД очищена: {db_path}", flush=True)

    first_db = bool(db_path is not None and not db_path.exists())
    try:
        if args.grant:
            seed_bankroll(py, root, args.uid, args.grant)
            print(f"      Начислено {args.grant} ⭐ пользователю {args.uid}.", flush=True)
        elif first_db and args.stars not in {"", "0"}:
            seed_bankroll(py, root, args.uid, args.stars)
            print(f"      Первый запуск: выдан тестовый банкролл {args.stars} ⭐ пользователю {args.uid}.", flush=True)
    except subprocess.CalledProcessError as exc:
        raise SystemExit("Не удалось выдать тестовый банкролл через scripts/dev_grant.py") from exc

    browser_url = f"http://localhost:{plan.port}/"
    player_uid = "900002" if args.uid != "900002" else "900003"
    if plan.dev_auth:
        browser_url = f"{browser_url}?dev_user={args.uid}"

    print("\n[4/4] Запускаю NOVADROP (Ctrl+C — остановить):", flush=True)
    if plan.dev_auth:
        print(f"  • Админ в браузере (вкладка «⚙ Админ»): {browser_url}", flush=True)
        print(f"  • Обычный игрок (без админки):           http://localhost:{plan.port}/?dev_user={player_uid}", flush=True)
        print(
            f"  • Доначислить искры: {py} {root / 'scripts' / 'dev_grant.py'} {args.uid} 100 --clear-wager",
            flush=True,
        )
    else:
        print(f"  • Сервер: {browser_url}", flush=True)
    if plan.has_bot_token:
        public = plan.values.get("PUBLIC_URL", "")
        if public.startswith("https://"):
            print(f"  • Telegram: открой /start в своём боте — кнопка Mini App ведёт на {public}", flush=True)
        else:
            print(
                f"  • Для кнопки в Telegram нужен HTTPS: в отдельном окне запусти\n"
                f"      cloudflared tunnel --url http://localhost:{plan.port}\n"
                f"    затем перезапусти: {Path(sys.argv[0]).name} --public-url https://<выданный-адрес>",
                flush=True,
            )
    else:
        print("  • BOT_TOKEN не задан: режим браузерного теста, счета Stars/DM/возвраты через Bot API выключены.", flush=True)
    print("", flush=True)

    if plan.dev_auth and not args.no_browser and os.name == "nt":
        # Delay slightly so the browser hits an already-listening server.
        timer = threading.Timer(1.5, webbrowser.open, args=[browser_url])
        timer.daemon = True
        timer.start()

    try:
        return subprocess.call([str(py), str(root / "run.py")], cwd=root)
    except KeyboardInterrupt:
        print("\nСервер остановлен.", flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
