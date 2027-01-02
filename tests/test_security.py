from __future__ import annotations

import base64
import json
import time
from urllib.parse import parse_qsl

import pytest
from conftest import TEST_TOKEN, make_settings

from novadrop.config import Settings, settings_from_env
from novadrop.errors import DomainError
from novadrop.security import (
    SlidingWindowRateLimiter,
    build_signed_init_data,
    crc16_xmodem,
    is_valid_ton_address,
    validate_client_seed,
    validate_destination,
    validate_idempotency_key,
    verify_init_data,
)


def friendly_ton(tag: int = 0x51, workchain: int = 0, fill: int = 0x11) -> str:
    body = bytes([tag, workchain & 0xFF]) + bytes([fill]) * 32
    crc = crc16_xmodem(body).to_bytes(2, "big")
    return base64.urlsafe_b64encode(body + crc).decode("ascii").rstrip("=")


def test_valid_init_data_roundtrip() -> None:
    now = int(time.time())
    fields = {
        "auth_date": str(now - 10),
        "query_id": "AAH1",
        "start_param": "ref_777",
        "user": json.dumps({"id": 777, "first_name": "Sam", "is_premium": True}),
    }
    raw = build_signed_init_data(fields, TEST_TOKEN)
    verified = verify_init_data(raw, TEST_TOKEN, now_ts=now, max_age_sec=3600)
    assert verified.tg_id == 777
    assert verified.first_name == "Sam"
    assert verified.is_premium is True
    assert verified.start_param == "ref_777"


@pytest.mark.parametrize(
    "mutate, now_offset",
    [
        (lambda f: f.update(user=json.dumps({"id": 999, "first_name": "Mallory"})), 0),
        (lambda f: f.update(auth_date="100"), 0),
        (lambda f: f.pop("hash"), 0),
        (lambda f: f.update(hash="0" * 64), 0),
        (lambda f: None, -7200),
        (lambda f: None, 300),
    ],
)
def test_tampered_or_stale_init_data_rejected(mutate, now_offset: int) -> None:
    now = int(time.time())
    fields = {
        "auth_date": str(now + now_offset),
        "user": json.dumps({"id": 777, "first_name": "Sam"}),
    }
    raw = build_signed_init_data(fields, TEST_TOKEN)
    pairs = dict(parse_qsl(raw, keep_blank_values=True))
    mutate(pairs)
    from urllib.parse import urlencode

    tampered = urlencode(pairs)
    with pytest.raises(DomainError) as exc:
        verify_init_data(tampered, TEST_TOKEN, now_ts=now, max_age_sec=3600)
    assert exc.value.code == "UNAUTHORIZED"


def test_duplicate_field_and_wrong_bot_token_rejected() -> None:
    now = int(time.time())
    raw = build_signed_init_data(
        {"auth_date": str(now), "user": json.dumps({"id": 1, "first_name": "A"})},
        TEST_TOKEN,
    )
    with pytest.raises(DomainError):
        verify_init_data(raw + "&hash=" + "a" * 64, TEST_TOKEN, now_ts=now)
    with pytest.raises(DomainError):
        verify_init_data(raw, "999999:OTHER_TOKEN", now_ts=now)


def test_ton_address_crc16_and_destinations() -> None:
    bounceable = friendly_ton(0x51)
    non_bounceable = friendly_ton(0x11)
    assert len(bounceable) == 48
    assert is_valid_ton_address(bounceable)
    assert is_valid_ton_address(non_bounceable)
    raw = "0:" + "ab" * 32
    assert is_valid_ton_address(raw)

    # Flip payload nibble without updating CRC16 -> rejected.
    decoded = bytearray(base64.urlsafe_b64decode(bounceable + "=="))
    decoded[5] ^= 0x01
    corrupted = base64.urlsafe_b64encode(bytes(decoded)).decode("ascii").rstrip("=")
    assert not is_valid_ton_address(corrupted)
    assert not is_valid_ton_address("UQ" + "A" * 46)
    assert validate_destination("ton", bounceable) == bounceable
    assert validate_destination("manual", "sam_owner") == "@sam_owner"
    assert validate_destination("manual", "@sam_owner") == "@sam_owner"
    with pytest.raises(DomainError):
        validate_destination("manual", "@x")
    with pytest.raises(DomainError):
        validate_destination("ton", corrupted)


def test_idempotency_and_client_seed_validation() -> None:
    assert validate_idempotency_key("req-1234_ab.cd:ef") == "req-1234_ab.cd:ef"
    assert validate_idempotency_key(None) is None
    for bad in ("short", "has space-key", "x" * 81, "bool\nkey"):
        with pytest.raises(DomainError):
            validate_idempotency_key(bad)
    assert validate_client_seed("my-seed_123") == "my-seed_123"
    with pytest.raises(DomainError):
        validate_client_seed(True)
    with pytest.raises(DomainError):
        validate_client_seed("ab")


def test_rate_limiter_window_and_eviction() -> None:
    limiter = SlidingWindowRateLimiter(max_keys=100)
    for i in range(3):
        assert limiter.check("u1", limit=3, window_sec=10.0, now=100.0 + i * 0.1) == 0
    retry = limiter.check("u1", limit=3, window_sec=10.0, now=100.3)
    assert retry >= 1
    assert limiter.check("u2", limit=3, window_sec=10.0, now=100.3) == 0
    assert limiter.check("u1", limit=3, window_sec=10.0, now=110.2) == 0

    for i in range(250):
        limiter.check(f"k{i}", limit=5, window_sec=60.0, now=200.0 + i * 0.01)
    assert limiter.bucket_count() <= 100


def test_settings_reject_dev_auth_in_production() -> None:
    with pytest.raises(ValueError):
        settings_from_env({"ENVIRONMENT": "production", "ALLOW_DEV_AUTH": "true"})
    with pytest.raises(ValueError):
        settings_from_env({"ENVIRONMENT": "test", "DAILY_TZ": "Not/AZone"})
    settings = make_settings(Settings(environment="test"), bot_mode="polling")
    assert settings.bot_mode == "polling"
