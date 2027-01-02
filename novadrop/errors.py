"""Typed domain failures mapped to one JSON error envelope at the HTTP boundary."""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        err: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            err["details"] = self.details
        return {"ok": False, "error": err}


def bad_request(code: str, message: str, **details: Any) -> DomainError:
    return DomainError(code, message, status=400, details=details)


def unauthorized(message: str = "Подпись Telegram initData не прошла проверку.") -> DomainError:
    return DomainError("UNAUTHORIZED", message, status=401)


def forbidden(code: str, message: str, **details: Any) -> DomainError:
    return DomainError(code, message, status=403, details=details)


def not_found(code: str, message: str) -> DomainError:
    return DomainError(code, message, status=404)


def conflict(code: str, message: str, **details: Any) -> DomainError:
    return DomainError(code, message, status=409, details=details)


def rate_limited(retry_after_sec: int) -> DomainError:
    return DomainError(
        "RATE_LIMITED",
        "Слишком частые действия. Подожди пару секунд.",
        status=429,
        details={"retry_after_sec": max(1, retry_after_sec)},
    )


def insufficient_funds(required: int, available: int) -> DomainError:
    return DomainError(
        "INSUFFICIENT_FUNDS",
        "Недостаточно искр на балансе.",
        status=409,
        details={"required_sparks": required, "available_sparks": available},
    )


def bot_unavailable() -> DomainError:
    return DomainError(
        "BOT_UNAVAILABLE",
        "Бот не подключён: задай BOT_TOKEN и перезапусти сервер.",
        status=503,
    )
