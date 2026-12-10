"""Request boundary: initData/dev authentication, strict JSON bodies, per-principal rate limits."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from aiohttp import web

from novadrop.errors import bad_request, forbidden, rate_limited, unauthorized
from novadrop.security import (
    VerifiedInitUser,
    validate_idempotency_key,
    verify_init_data,
)
from novadrop.services.users import upsert_user
from novadrop.web.state import AppState, get_state

MAX_JSON_CHARS = 16_384
MAX_JSON_KEYS = 32

RATE_RULES: dict[str, tuple[int, float]] = {
    "read": (60, 10.0),
    "game": (20, 5.0),
    "mines": (30, 5.0),
    "case": (12, 5.0),
    "bonus": (10, 10.0),
    "wallet": (8, 60.0),
    "fairness": (20, 10.0),
    "admin": (40, 10.0),
}


@dataclass(frozen=True, slots=True)
class AuthContext:
    verified: VerifiedInitUser
    user_id: int
    display_name: str
    is_blocked: bool
    is_new: bool

def client_ip(request: web.Request) -> str:
    state = get_state(request.app)
    if state.settings.trust_proxy_headers:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            candidate = forwarded.split(",", 1)[0].strip()
            if re.fullmatch(r"[0-9A-Fa-f:.]{3,64}", candidate):
                return candidate
    return request.remote or "unknown"


async def read_json_object(request: web.Request, *, allow_empty: bool = True) -> dict[str, Any]:
    content_type = request.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if request.can_read_body and content_type and content_type != "application/json":
        raise bad_request("BAD_CONTENT_TYPE", "Ожидается application/json.")
    raw = await request.text()
    if not raw.strip():
        if allow_empty:
            return {}
        raise bad_request("EMPTY_BODY", "Пустое тело запроса.")
    if len(raw) > MAX_JSON_CHARS:
        raise bad_request("BODY_TOO_LARGE", "Тело запроса больше 16 КиБ.")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise bad_request("BAD_JSON", "Некорректный JSON.") from exc
    if not isinstance(data, dict) or len(data) > MAX_JSON_KEYS:
        raise bad_request("BAD_JSON_SHAPE", "JSON должен быть объектом не более чем с 32 полями.")
    return data


def idem_key(request: web.Request) -> str | None:
    return validate_idempotency_key(request.headers.get("Idempotency-Key"))


def enforce_user_limit(state: AppState, user_id: int, bucket: str) -> None:
    limit, window = RATE_RULES.get(bucket, RATE_RULES["read"])
    retry = state.limiter.check(f"u:{user_id}:{bucket}", limit=limit, window_sec=window)
    if retry:
        raise rate_limited(retry)


async def authenticate(request: web.Request, *, bucket: str = "read") -> AuthContext:
    state = get_state(request.app)
    settings = state.settings
    init_data = request.headers.get("X-Telegram-Init-Data", "").strip()
    if init_data:
        verified = verify_init_data(
            init_data,
            settings.bot_token,
            max_age_sec=settings.init_data_max_age_sec,
        )
    elif settings.allow_dev_auth:
        raw_id = request.headers.get("X-Dev-User-Id", "").strip()
        if not re.fullmatch(r"\d{1,19}", raw_id):
            raise unauthorized("Нет X-Telegram-Init-Data (или X-Dev-User-Id в dev-режиме).")
        tg_id = int(raw_id)
        if not 1 <= tg_id <= 2**63 - 1:
            raise unauthorized("X-Dev-User-Id вне диапазона.")
        import time

        start = request.headers.get("X-Dev-Start-Param", "").strip()
        if start and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", start):
            start = ""
        verified = VerifiedInitUser(
            tg_id=tg_id,
            username=request.headers.get("X-Dev-Username", f"dev_{tg_id}")[:64],
            first_name=request.headers.get("X-Dev-Name", f"Dev {str(tg_id)[-4:]}")[:128],
            last_name="",
            language_code="ru",
            is_premium=False,
            allows_write_to_pm=True,
            auth_date=int(time.time()),
            query_id="",
            start_param=start,
        )
    else:
        raise unauthorized("Открой NOVADROP через кнопку в Telegram-боте.")

    enforce_user_limit(state, verified.tg_id, bucket)
    async with state.session_factory.begin() as session:
        user, created = await upsert_user(
            session,
            tg_id=verified.tg_id,
            username=verified.username,
            first_name=verified.first_name,
            last_name=verified.last_name,
            language_code=verified.language_code,
            is_premium=verified.is_premium,
            start_param=verified.start_param,
            tz=settings.timezone(),
        )
        return AuthContext(
            verified=verified,
            user_id=user.tg_id,
            display_name=user.display_name,
            is_blocked=user.is_blocked,
            is_new=created,
        )


def require_playable(auth: AuthContext) -> None:
    if auth.is_blocked:
        raise forbidden("USER_BLOCKED", "Аккаунт ограничен оператором.")


async def authenticate_admin(request: web.Request, *, bucket: str = "admin") -> AuthContext:
    """Server-side gate for every /api/admin/* route; UI visibility alone is never trusted."""
    auth = await authenticate(request, bucket=bucket)
    if auth.user_id not in get_state(request.app).settings.admin_ids:
        raise forbidden("ADMIN_ONLY", "Админ-панель доступна только ID из ADMIN_IDS.")
    return auth
