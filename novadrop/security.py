"""Telegram Mini App initData HMAC verification, TON address checksum, and bounded rate limiting."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode

from novadrop.errors import bad_request, unauthorized

MAX_INIT_DATA_LEN = 8192
MAX_INIT_FIELDS = 64
IDEMPOTENCY_RE = re.compile(r"[A-Za-z0-9._:-]{8,80}")
CLIENT_SEED_RE = re.compile(r"[A-Za-z0-9_-]{6,48}")
PROMO_RE = re.compile(r"[A-Z0-9]{4,24}")
RAW_TON_RE = re.compile(r"0:[0-9a-fA-F]{64}")
TG_USERNAME_RE = re.compile(r"@?[A-Za-z0-9_]{5,32}")


@dataclass(frozen=True, slots=True)
class VerifiedInitUser:
    tg_id: int
    username: str
    first_name: str
    last_name: str
    language_code: str
    is_premium: bool
    allows_write_to_pm: bool
    auth_date: int
    query_id: str
    start_param: str


def webapp_secret_key(bot_token: str) -> bytes:
    # Telegram spec: secret_key = HMAC_SHA256(key="WebAppData", data=bot_token)
    return hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()


def sign_fields(fields: dict[str, str], bot_token: str) -> str:
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()) if k != "hash")
    return hmac.new(webapp_secret_key(bot_token), check_string.encode("utf-8"), hashlib.sha256).hexdigest()


def build_signed_init_data(fields: dict[str, str], bot_token: str) -> str:
    """Used by tests and the local smoke script to produce spec-valid initData."""
    clean = {k: v for k, v in fields.items() if k != "hash"}
    return urlencode({**clean, "hash": sign_fields(clean, bot_token)})


def _clean_str(value: Any, max_len: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.replace("\x00", "")[:max_len]


def verify_init_data(
    init_data: str,
    bot_token: str,
    *,
    now_ts: int | None = None,
    max_age_sec: int = 86400,
    future_skew_sec: int = 60,
) -> VerifiedInitUser:
    if not bot_token:
        raise unauthorized("BOT_TOKEN не настроен на сервере.")
    if not isinstance(init_data, str) or not init_data or len(init_data) > MAX_INIT_DATA_LEN:
        raise unauthorized()

    pairs = parse_qsl(init_data, keep_blank_values=True, max_num_fields=MAX_INIT_FIELDS)
    if not pairs:
        raise unauthorized()
    seen: set[str] = set()
    fields: dict[str, str] = {}
    for key, value in pairs:
        if key in seen:
            raise unauthorized("Дубликат поля в initData.")
        seen.add(key)
        fields[key] = value

    received_hash = fields.get("hash", "")
    if not re.fullmatch(r"[0-9a-f]{64}", received_hash):
        raise unauthorized()
    expected_hash = sign_fields(fields, bot_token)
    if not hmac.compare_digest(received_hash, expected_hash):
        raise unauthorized()

    now = int(time.time()) if now_ts is None else now_ts
    raw_auth_date = fields.get("auth_date", "")
    if not re.fullmatch(r"\d{1,12}", raw_auth_date):
        raise unauthorized("Некорректный auth_date.")
    auth_date = int(raw_auth_date)
    if auth_date > now + future_skew_sec or (max_age_sec > 0 and now - auth_date > max_age_sec):
        raise unauthorized("Сессия Mini App устарела — переоткрой приложение из бота.")

    try:
        user_obj = json.loads(fields.get("user", ""))
    except (json.JSONDecodeError, TypeError) as exc:
        raise unauthorized("Повреждён user в initData.") from exc
    if not isinstance(user_obj, dict):
        raise unauthorized("Повреждён user в initData.")
    tg_id = user_obj.get("id")
    if isinstance(tg_id, bool) or not isinstance(tg_id, int) or not 1 <= tg_id <= 2**63 - 1:
        raise unauthorized("Некорректный Telegram user id.")

    start_param = fields.get("start_param", "")
    if start_param and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", start_param):
        start_param = ""

    return VerifiedInitUser(
        tg_id=tg_id,
        username=_clean_str(user_obj.get("username"), 64),
        first_name=_clean_str(user_obj.get("first_name"), 128),
        last_name=_clean_str(user_obj.get("last_name"), 128),
        language_code=_clean_str(user_obj.get("language_code"), 16) or "ru",
        is_premium=user_obj.get("is_premium") is True,
        allows_write_to_pm=user_obj.get("allows_write_to_pm") is not False,
        auth_date=auth_date,
        query_id=_clean_str(fields.get("query_id"), 64),
        start_param=start_param,
    )


def validate_idempotency_key(raw: str | None) -> str | None:
    if raw is None:
        return None
    key = raw.strip()
    if not key:
        return None
    if not IDEMPOTENCY_RE.fullmatch(key):
        raise bad_request("BAD_IDEMPOTENCY_KEY", "Idempotency-Key: 8–80 символов [A-Za-z0-9._:-].")
    return key


def validate_client_seed(raw: Any) -> str:
    if not isinstance(raw, str) or not CLIENT_SEED_RE.fullmatch(raw):
        raise bad_request("BAD_CLIENT_SEED", "Client seed: 6–48 символов [A-Za-z0-9_-].")
    return raw


def normalize_promo_code(raw: Any) -> str:
    if not isinstance(raw, str):
        raise bad_request("BAD_PROMO", "Промокод: 4–24 латинских символа или цифры.")
    code = raw.strip().upper()
    if not PROMO_RE.fullmatch(code):
        raise bad_request("BAD_PROMO", "Промокод: 4–24 латинских символа или цифры.")
    return code


def crc16_xmodem(payload: bytes) -> int:
    crc = 0
    for byte in payload:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def is_valid_ton_address(address: str) -> bool:
    if RAW_TON_RE.fullmatch(address):
        return True
    if len(address) != 48 or not re.fullmatch(r"[A-Za-z0-9_-]{48}", address):
        return False
    try:
        decoded = base64.urlsafe_b64decode(address + "==")
    except (binascii.Error, ValueError):
        return False
    if len(decoded) != 36 or decoded[0] not in {0x11, 0x51, 0x80}:
        return False
    return crc16_xmodem(decoded[:34]) == int.from_bytes(decoded[34:], "big")


def validate_destination(method: str, raw: Any) -> str:
    if not isinstance(raw, str):
        raise bad_request("BAD_DESTINATION", "Укажи адрес получателя.")
    value = raw.strip()
    if method == "ton":
        if not is_valid_ton_address(value):
            raise bad_request("BAD_TON_ADDRESS", "TON-адрес не прошёл проверку формата/CRC16.")
        return value
    if method == "manual":
        if not TG_USERNAME_RE.fullmatch(value):
            raise bad_request("BAD_DESTINATION", "Укажи Telegram username вида @nickname (5–32 символа).")
        return value if value.startswith("@") else f"@{value}"
    raise bad_request("BAD_PAYOUT_METHOD", "Неизвестный способ выплаты.")


class SlidingWindowRateLimiter:
    """In-memory per-key sliding window with hard key ceiling to bound RAM (~50k keys < 12 MB)."""

    def __init__(self, *, max_keys: int = 50_000) -> None:
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()
        self._max_keys = max_keys

    def check(self, key: str, *, limit: int, window_sec: float, now: float | None = None) -> int:
        ts = time.monotonic() if now is None else now
        cutoff = ts - window_sec
        hits = self._buckets.get(key)
        if hits is None:
            if len(self._buckets) >= self._max_keys:
                evict_count = max(1, self._max_keys // 10)
                for _ in range(evict_count):
                    self._buckets.popitem(last=False)
            hits = deque()
            self._buckets[key] = hits
        else:
            self._buckets.move_to_end(key)

        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= limit:
            retry_after = int(hits[0] + window_sec - ts) + 1
            return max(1, retry_after)
        hits.append(ts)
        return 0

    def bucket_count(self) -> int:
        return len(self._buckets)
