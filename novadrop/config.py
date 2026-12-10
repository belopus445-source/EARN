"""Environment configuration with fail-fast validation and a stdlib .env loader."""

from __future__ import annotations

import logging
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def load_dotenv(path: str | Path = ".env") -> None:
    """Populate os.environ from KEY=VALUE lines without overriding real environment."""
    env_path = Path(path)
    if not env_path.is_file():
        return
    # utf-8-sig also accepts UTF-8 files saved with a BOM by Windows Notepad.
    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, value = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = value.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")
        os.environ[key] = value


def _get_str(env: dict[str, str] | os._Environ[str], key: str, default: str = "") -> str:
    return str(env.get(key, default)).strip()


def _get_int(env: dict[str, str] | os._Environ[str], key: str, default: int, lo: int, hi: int) -> int:
    raw = str(env.get(key, "")).strip()
    if not raw:
        return default
    if not re.fullmatch(r"-?\d+", raw):
        raise ValueError(f"{key} must be an integer, got {raw!r}")
    value = int(raw)
    if not lo <= value <= hi:
        raise ValueError(f"{key} must be in [{lo}, {hi}], got {value}")
    return value


def _get_bool(env: dict[str, str] | os._Environ[str], key: str, default: bool = False) -> bool:
    raw = str(env.get(key, "")).strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{key} must be a boolean, got {raw!r}")


def _parse_admin_ids(raw: str) -> frozenset[int]:
    ids: set[int] = set()
    for part in raw.replace(";", ",").split(","):
        token = part.strip()
        if not token:
            continue
        if not re.fullmatch(r"\d{1,20}", token):
            raise ValueError(f"ADMIN_IDS contains invalid Telegram id: {token!r}")
        ids.add(int(token))
    return frozenset(ids)


@dataclass(frozen=True, slots=True)
class Settings:
    app_name: str = "NOVADROP"
    environment: str = "development"
    bot_token: str = ""
    public_url: str = "http://localhost:8080"
    admin_ids: frozenset[int] = field(default_factory=frozenset)
    required_channel: str = ""
    channel_url: str = ""
    host: str = "0.0.0.0"
    port: int = 8080
    bot_mode: str = "polling"
    webhook_path: str = "/tg/webhook"
    webhook_secret: str = ""
    trust_proxy_headers: bool = False
    log_level: str = "INFO"
    database_url: str = "sqlite+aiosqlite:///./data/novadrop.db"
    init_data_max_age_sec: int = 86400
    payload_secret: str = ""
    allow_dev_auth: bool = False
    daily_tz: str = "Europe/Moscow"
    mines_round_ttl_sec: int = 900
    sqlite_busy_timeout_ms: int = 5000

    @property
    def bot_enabled(self) -> bool:
        return bool(self.bot_token) and self.bot_mode != "disabled"

    @property
    def effective_payload_secret(self) -> str:
        if self.payload_secret:
            return self.payload_secret
        if self.bot_token:
            # Domain-separated from Telegram WebAppData key derivation.
            return f"novadrop-invoice-v1:{self.bot_token}"
        return ""

    @property
    def effective_webhook_secret(self) -> str:
        return self.webhook_secret or self.effective_payload_secret

    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.daily_tz)

    def validate(self) -> None:
        if self.environment not in {"development", "test", "production"}:
            raise ValueError(f"unknown ENVIRONMENT: {self.environment!r}")
        if self.environment == "production" and self.allow_dev_auth:
            raise ValueError("ALLOW_DEV_AUTH=true is forbidden in ENVIRONMENT=production")
        if self.bot_mode not in {"polling", "webhook", "disabled"}:
            raise ValueError("BOT_MODE must be polling, webhook or disabled")
        if self.log_level not in _LOG_LEVELS:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(_LOG_LEVELS)}")
        if not re.fullmatch(r"/[A-Za-z0-9_/-]{1,80}", self.webhook_path):
            raise ValueError("WEBHOOK_PATH must start with '/' and use URL-safe characters")
        if self.webhook_path.startswith("/api/"):
            raise ValueError("WEBHOOK_PATH cannot live under /api/")
        try:
            ZoneInfo(self.daily_tz)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown DAILY_TZ: {self.daily_tz!r}") from exc
        if self.required_channel.startswith("@"):
            default_url = f"https://t.me/{self.required_channel[1:]}"
        else:
            default_url = self.channel_url
        if self.required_channel and not (self.channel_url or default_url):
            raise ValueError("CHANNEL_URL is required when REQUIRED_CHANNEL is a numeric ID")
        if not self.database_url.startswith(("sqlite+aiosqlite://", "postgresql+asyncpg://")):
            raise ValueError("DATABASE_URL must use sqlite+aiosqlite:// or postgresql+asyncpg://")
        if self.bot_enabled and self.bot_mode == "webhook" and not self.public_url.startswith("https://"):
            raise ValueError("PUBLIC_URL must be https:// when BOT_MODE=webhook")

    def channel_link(self) -> str:
        if self.channel_url:
            return self.channel_url
        if self.required_channel.startswith("@"):
            return f"https://t.me/{self.required_channel[1:]}"
        return ""

    def configure_logging(self) -> None:
        logging.basicConfig(
            level=getattr(logging, self.log_level),
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )


def settings_from_env(env: dict[str, str] | os._Environ[str] | None = None) -> Settings:
    source = os.environ if env is None else env
    token = _get_str(source, "BOT_TOKEN")
    payload_secret = _get_str(source, "PAYLOAD_SECRET")
    if not token and not payload_secret and source is os.environ:
        # Local UI-only boot: ephemeral secret; restart invalidates un-sent dev payloads only.
        payload_secret = secrets.token_hex(32)
    settings = Settings(
        app_name=_get_str(source, "APP_NAME", "NOVADROP") or "NOVADROP",
        environment=_get_str(source, "ENVIRONMENT", "development").lower() or "development",
        bot_token=token,
        public_url=(_get_str(source, "PUBLIC_URL", "http://localhost:8080") or "http://localhost:8080").rstrip("/"),
        admin_ids=_parse_admin_ids(_get_str(source, "ADMIN_IDS")),
        required_channel=_get_str(source, "REQUIRED_CHANNEL"),
        channel_url=_get_str(source, "CHANNEL_URL"),
        host=_get_str(source, "HOST", "0.0.0.0") or "0.0.0.0",
        port=_get_int(source, "PORT", 8080, 1, 65535),
        bot_mode=_get_str(source, "BOT_MODE", "polling").lower() or "polling",
        webhook_path=_get_str(source, "WEBHOOK_PATH", "/tg/webhook") or "/tg/webhook",
        webhook_secret=_get_str(source, "WEBHOOK_SECRET"),
        trust_proxy_headers=_get_bool(source, "TRUST_PROXY_HEADERS", False),
        log_level=_get_str(source, "LOG_LEVEL", "INFO").upper() or "INFO",
        database_url=_get_str(source, "DATABASE_URL", "sqlite+aiosqlite:///./data/novadrop.db"),
        init_data_max_age_sec=_get_int(source, "INIT_DATA_MAX_AGE_SEC", 86400, 60, 7 * 86400),
        payload_secret=payload_secret,
        allow_dev_auth=_get_bool(source, "ALLOW_DEV_AUTH", False),
        daily_tz=_get_str(source, "DAILY_TZ", "Europe/Moscow") or "Europe/Moscow",
        mines_round_ttl_sec=_get_int(source, "MINES_ROUND_TTL_SEC", 900, 60, 86400),
        sqlite_busy_timeout_ms=_get_int(source, "SQLITE_BUSY_TIMEOUT_MS", 5000, 250, 60000),
    )
    settings.validate()
    return settings
